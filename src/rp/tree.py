import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from rp.models import Character, Message, Session, Summary
from rp.tokens import TokenCounter

ACTIVE_PATH_SQL = text("""WITH RECURSIVE path AS (SELECT id, parent_id, 1 AS n
                                                  FROM messages
                                                  WHERE id = :leaf_id
                                                  UNION ALL
                                                  SELECT m.id, m.parent_id, p.n + 1
                                                  FROM messages m
                                                           JOIN path p ON m.id = p.parent_id
                                                  WHERE p.n < :max_messages
                                                    AND NOT EXISTS (SELECT 1
                                                                    FROM summaries s
                                                                    WHERE s.end_message_id = m.id
                                                                      AND s.status = 'done'))
                          SELECT messages.*
                          FROM messages
                                   JOIN path ON messages.id = path.id
                          ORDER BY messages.depth""")

NEWEST_IN_SUBTREE_SQL = text("""WITH RECURSIVE subtree AS (SELECT id
                                                    FROM messages
                                                    WHERE id = :start_id
                                                      AND session_id = :session_id
                                                    UNION ALL
                                                    SELECT m.id
                                                    FROM messages m
                                                             JOIN subtree s ON m.parent_id = s.id)
                         SELECT id
                         FROM subtree
                         ORDER BY id DESC
                         LIMIT 1""")

COLLECT_SUMMARY_SQL = text("""WITH RECURSIVE subtree AS (SELECT id, content
                                                    FROM summaries
                                                    WHERE end_message_id = :boundary_id
                                                      AND level = 1
                                                      AND status = 'done'
                                                    UNION ALL
                                                    SELECT s.id, s.content
                                                    FROM summaries s
                                                             JOIN subtree s ON s.id = s.parent_summary_id)
                         SELECT summaries.*
                          FROM summaries
                                   JOIN subtree ON summaries.id = subtree.id
                          ORDER BY summaries.id""")


async def get_active_path(db: AsyncSession, session: Session, *, max_messages: int = 60) -> list[Message]:
    """Return the active conversation path, stopping at a completed summary or limit."""
    if session.active_leaf_id is None:
        return []
    result = await db.execute(
        select(Message).from_statement(ACTIVE_PATH_SQL),
        {"leaf_id": session.active_leaf_id, "max_messages": max_messages},
    )
    return list(result.scalars().all())


async def create_session(db: AsyncSession, character_id: uuid.UUID, *, user_persona: str = "", counter: TokenCounter) -> Session:
    """Create a session for a character and seed it with the character's opening message."""
    character = await db.get(Character, character_id)
    if character is None:
        raise ValueError(f"Character {character_id} not found")

    session = Session(character_id=character_id, user_persona=user_persona)
    db.add(session)
    await db.flush()                 # INSERT ... RETURNING id → session.id is now set

    if character.first_message:
        tokens = await counter.count(character.first_message)
        root = Message(
            session_id=session.id,
            parent_id=None,
            role="assistant",
            content=character.first_message,
            depth=0,
            token_count=tokens,
        )
        db.add(root)
        await db.flush()             # root.id is now set
        session.active_leaf_id = root.id   # UPDATE goes out at the next flush/commit

    return session


async def append_message(db:AsyncSession, session:Session, role:str, content:str, *, model_name: str | None = None,
                         token_count: int = 0, token_count_model: str | None = None,) -> Message:
    """Append a message to the active branch and make it the session's active leaf."""
    depth = 0
    if session.active_leaf_id is not None:
        parent = await db.get(Message, session.active_leaf_id)
        depth = parent.depth + 1

    message = Message(
        session_id=session.id,
        parent_id=session.active_leaf_id,
        role=role,
        content=content,
        depth=depth,
        model_name=model_name,
    )
    db.add(message)
    await db.flush()
    session.active_leaf_id = message.id
    return message


async def add_sibling(db:AsyncSession, session:Session, message_id: uuid.UUID, content:str, *,
                      model_name: str | None = None, token_count: int = 0,
                      token_count_model: str | None = None,) -> Message:
    """Create a same-role alternative to a message and activate that alternative."""
    original = await db.get(Message, message_id)
    if original is None or original.session_id != session.id:
        raise ValueError(f"Message {message_id} not found in session {session.id}")

    sibling = Message(
        session_id=session.id,
        parent_id=original.parent_id,  # None for a root → another root, which is fine
        role=original.role,
        content=content,
        depth=original.depth,
    )
    db.add(sibling)
    await db.flush()
    session.active_leaf_id = sibling.id
    return sibling


async def get_siblings(db:AsyncSession, message:Message) -> list[Message]:
    """Return messages in the same session that share the given message's parent."""
    if message.parent_id is None:
        # roots: siblings share the session, and parent must be IS NULL
        parent_clause = Message.parent_id.is_(None)
    else:
        parent_clause = Message.parent_id == message.parent_id

    result = await db.execute(
        select(Message).where(Message.session_id == message.session_id,  # never forget this
                              parent_clause,
        )
        .order_by(Message.id)
    )
    return list(result.scalars().all())


async def switch_branch(db:AsyncSession, session:Session, message_id:uuid.UUID) -> uuid.UUID:
    """Point the active leaf at the newest message in message_id's subtree."""
    leaf_id = await db.scalar(
        NEWEST_IN_SUBTREE_SQL, {"start_id": message_id, "session_id": session.id}
    )
    if leaf_id is None:
        raise ValueError(f"Message {message_id} not found in session {session.id}")
    session.active_leaf_id = leaf_id
    return leaf_id


async def get_summary_chain(db:AsyncSession, boundary_id:uuid.UUID | None) -> list[Summary]:
    """Return a list of all finished summaries in the active branch."""
    if boundary_id is None:
        return []


