import asyncio

from rp.characters import create_character
from rp.db import SessionLocal, engine
from rp.tree import add_sibling, append_message, create_session, switch_branch, get_active_path, get_siblings


async def main() -> None:
    """Run a small example that creates a character and branches a conversation."""
    async with SessionLocal() as db, db.begin():
        char = await create_character(
            db, "Aria",
            first_message="*looks up from the map* Oh, a traveller. Lost?",
        )
        session = await create_session(db, char.id)
        greeting_id = session.active_leaf_id
        question = await append_message(db, session, "user", "A bit. Where am I?")
        reply = await append_message(db, session, "assistant", "The Crossroads Inn.")
        swipe = await add_sibling(db, session, reply.id, "Somewhere you shouldn't be.")
        assert session.active_leaf_id == swipe.id

        # 1. Switch to a reply with no children: the leaf is the reply itself
        leaf = await switch_branch(db, session, reply.id)
        assert leaf == reply.id

        # 2. Continue the conversation on that branch
        followup = await append_message(db, session, "user", "Where should I be headed?")
        assert session.active_leaf_id == followup.id

        # 3. Switch to the other sibling and check the visible path
        await switch_branch(db, session, swipe.id)
        path = await get_active_path(db, session)
        assert [m.id for m in path] == [greeting_id, question.id, swipe.id]

        # 4. Switch back: the leaf returns to where we left off, not to the reply
        leaf = await switch_branch(db, session, reply.id)
        assert leaf == followup.id
        path = await get_active_path(db, session)
        assert [m.content for m in path][-2:] == ["The Crossroads Inn.", "Where should I be headed?"]

        # 5. Siblings and the swipe indicator
        siblings = await get_siblings(db, reply)
        assert [s.id for s in siblings] == [reply.id, swipe.id]

        print("all checks passed")

    await engine.dispose()

# The index for the swipe indicator is one line wherever you need it:
#
# siblings = await get_siblings(db, message)
# position = [s.id for s in siblings].index(message.id) + 1   # "2 / 2"

if __name__ == "__main__":
    asyncio.run(main())