import asyncio
import sys
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from rp.characters import create_character
from rp.db import SessionLocal, engine
from rp.tree import (
    add_sibling,
    append_message,
    create_session,
    switch_branch,
    get_active_path,
    get_siblings,
)
from rp.tokens import EstimateCounter, XaiCounter
from rp.context import build_context
from rp.models import Session, Character
from rp.config import settings
from rp.llm import LLMClient
from rp.chat import handle_user_turn


# async def main() -> None:
#     """Run a small example that creates a character and branches a conversation."""
#     async with SessionLocal() as db, db.begin():
#         # char = await create_character(
#         #     db, "Aria",
#         #     first_message="*looks up from the map* Oh, a traveller. Lost?",
#         # )
#         # session = await create_session(db, char.id, counter=EstimateCounter())
#         session = await db.get(Session, "01a2576a-b12d-78ab-a5ec-18c157e5f7b4")
#         # greeting_id = session.active_leaf_id
#         # question = await append_message(db, session, "user", "A bit. Where am I?")
#         # reply = await append_message(db, session, "assistant", "The Crossroads Inn.")
#         # await append_message(db, session, "user", "May I come in?")
#         # await append_message(db, session, "assistant", "please come in, stranger")
#         # await append_message(db, session, "user", "Shall I go?")
#         # await append_message(db, session, "assistant", "Leaving so early?")
#
#         # swipe = await add_sibling(db, session, reply.id, "Somewhere you shouldn't
#         # be.")
#         # assert session.active_leaf_id == swipe.id
#
#         # # 1. Switch to a reply with no children: the leaf is the reply itself
#         # leaf = await switch_branch(db, session, reply.id)
#         # assert leaf == reply.id
#         #
#         # # 2. Continue the conversation on that branch
#         # followup = await append_message(db, session, "user", "Where should I be
#         # headed?")
#         # assert session.active_leaf_id == followup.id
#         #
#         # # 3. Switch to the other sibling and check the visible path
#         # await switch_branch(db, session, swipe.id)
#         # path = await get_active_path(db, session)
#         # assert [m.id for m in path] == [greeting_id, question.id, swipe.id]
#         #
#         # # 4. Switch back: the leaf returns to where we left off, not to the reply
#         # leaf = await switch_branch(db, session, reply.id)
#         # assert leaf == followup.id
#         # path = await get_active_path(db, session)
#         # assert [m.content for m in path][-2:] == ["The Crossroads Inn.",
#         # "Where should I be headed?"]
#         #
#         # # 5. Siblings and the swipe indicator
#         # siblings = await get_siblings(db, reply)
#         # assert [s.id for s in siblings] == [reply.id, swipe.id]
#         #
#         # print("all checks passed")
#
#         counter = XaiCounter(settings.llm_api_key, settings.llm_model)
#         #
#         # context = await build_context(db, session, counter)
#         # print(context)
#
#         # # Test 3: needs_summary triggers on the window size
#         # settings.window_max = 3
#         # ctx = await build_context(db, session, counter)
#         # assert ctx.needs_summary  # 5 raw messages >= 3
#         #
#         # # Test 4: trimming drops the oldest, keeps the newest
#         # settings.window_max = 40
#         # settings.reply_reserve = 0
#         # settings.safety_margin = 0
#         # settings.context_limit = 35  # the system text (~20) + room for a few short messages
#         # ctx = await build_context(db, session, counter)
#         # contents = [m["content"] for m in ctx.messages[1:]]
#         # assert contents[-1] == "Leaving so early?"  # newest always kept
#         # assert "The Crossroads Inn." not in contents  # oldest dropped first
#         # assert ctx.needs_summary  # trimming forces a summary
#         # assert ctx.prompt_tokens <= 35
#         # print(contents, ctx.prompt_tokens)
#
#         # Test 5: impossible budget raises a clear error
#         # settings.context_limit = 10  # less than the system text alone
#         # try:
#         #     await build_context(db, session, counter)
#         #     raise AssertionError("expected ValueError")
#         # except ValueError as e:
#         #     print("ok:", e)
#
#     llm = LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
#     #
#     # try:
#     #     reply = await llm.complete(
#     #         [
#     #             {"role": "system", "content": "You are a pirate."},
#     #             {"role": "user", "content": "Hello!"}
#     #         ],
#     #         max_tokens=200,
#     #     )
#     #     print(reply)
#     # finally:
#     #     await llm.close()
#
#     ctx = await build_context(db, session, counter)
#     reply = await llm.complete(ctx.messages, max_tokens=settings.reply_reserve)
#     print(reply.content)
#     print("estimate:", ctx.prompt_tokens, "actual:", reply.prompt_tokens)
#
#     await engine.dispose()
#
#
# # The index for the swipe indicator is one line wherever you need it:
# #
# # siblings = await get_siblings(db, message)
# # position = [s.id for s in siblings].index(message.id) + 1   # "2 / 2"

async def main() -> None:
    counter = EstimateCounter()
    async with SessionLocal() as db, db.begin():
        char_id = "01a2576a-b12b-75f3-954c-d522ebfdec38"
        if len(sys.argv) > 1:                        # uv run python -m rp.main <session_id>
            print(f"Resuming session {sys.argv[1]}, looking for : {uuid.UUID(sys.argv[1])}")
            session = await db.get(Session, uuid.UUID(sys.argv[1]))
            if session is None:
                sys.exit(f"Session {sys.argv[1]} not found")
        else:
            character = await db.get(Character, char_id)                          # load or create Aria
            session = await create_session(db, character.id, counter=counter)
        session_id = session.id
        character = await db.get(Character, session.character_id)
        names = (character.name, session.user_name)

        print(f"Session {session_id}\n")                 # copy this to resume later
    await show_history(session_id, *names)

    llm = LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model)

    while True:
        text = input("> ").strip()
        if text in ("/quit", ""):
            break
        async with SessionLocal() as db, db.begin():
            session = await db.get(Session, session_id)
            reply = await handle_user_turn(db, session, text, counter, llm)
        print(f"\n{character.name}: {reply.content}\n")


async def show_history(session_id: uuid.UUID, character_name: str, user_name: str) -> None:
    async with SessionLocal() as db, db.begin():
        session = await db.get(Session, session_id)
        if session is None:
            sys.exit(f"Session {sys.argv[1]} not found")
        for m in await get_active_path(db, session, max_messages=20):
            speaker = character_name if m.role == "assistant" else user_name
            print(f"{speaker}: {m.content}\n")

if __name__ == "__main__":
    asyncio.run(main())
