import asyncio
from rp.db import SessionLocal, engine
from rp.tree import create_session, append_message, add_sibling
from rp.characters import create_character


async def main() -> None:
    async with SessionLocal() as db, db.begin():
        char = await create_character(
            db, "Aria",
            first_message="*looks up from the map* Oh, a traveller. Lost?",
        )
        session = await create_session(db, char.id)
        await append_message(db, session, "user", "A bit. Where am I?")
        reply = await append_message(db, session, "assistant", "The Crossroads Inn.")
        await add_sibling(db, session, reply.id, "Somewhere you shouldn't be.")
        print("session:", session.id, "leaf:", session.active_leaf_id)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())