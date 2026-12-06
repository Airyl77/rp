import uuid
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from rp.models import Character, Session, Message

ACTIVE_PATH_SQL = text("""WITH RECURSIVE path AS (
    SELECT id, parent_id, 1 AS n
    FROM messages
    WHERE id = :leaf_id
  UNION ALL
    SELECT m.id, m.parent_id, p.n + 1
    FROM messages m
    JOIN path p ON m.id = p.parent_id
    WHERE p.n < :max_messages
      AND NOT EXISTS (
          SELECT 1 FROM summaries s
          WHERE s.end_message_id = m.id AND s.status = 'done'
      )
)
SELECT messages.*
FROM messages JOIN path ON messages.id = path.id
ORDER BY messages.depth""")

async def create_session(db: AsyncSession, character_id: uuid.UUID, user_persona: str = "") -> Session:
    character = await db.get(Character, character_id)
    if character is None:
        raise ValueError(f"Character {character_id} not found")

    session = Session(character_id=character_id, user_persona=user_persona)
    db.add(session)
    await db.flush()                 # INSERT ... RETURNING id → session.id is now set

    if character.first_message:
        root = Message(
            session_id=session.id,
            parent_id=None,
            role="assistant",
            content=character.first_message,
            depth=0,
            # token_count: TODO, wired in once TokenCounter exists
        )
        db.add(root)
        await db.flush()             # root.id is now set
        session.active_leaf_id = root.id   # UPDATE goes out at the next flush/commit

    return session


async def append_message(db:AsyncSession, session:Session, role:str, content:str, *, model_name: str | None = None) -> Message:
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


async def add_sibling(db:AsyncSession, session:Session, message_id: uuid.UUID, content:str) -> Message:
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
