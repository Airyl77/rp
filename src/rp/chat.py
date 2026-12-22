from sqlalchemy.ext.asyncio import AsyncSession

from rp.config import settings
from rp.context import build_context
from rp.models import Session, Message
from rp.tokens import TokenCounter
from rp.tree import append_message
from rp.llm import LLMClient

async def handle_user_turn(
    db: AsyncSession, session: Session, text: str, counter: TokenCounter, llm: LLMClient
) -> Message:
    # 1. Count and store the user's message
    n = await counter.count(text)
    await append_message(db, session, "user", text,
                         token_count=n, token_count_model=counter.name)

    # 2. Build the prompt
    ctx = await build_context(db, session, counter)
    # real = sum([await counter.count(m["content"]) for m in ctx.messages])
    # print(f"estimate={ctx.prompt_tokens} recount={real} messages={len(ctx.messages)}")
    # for m in ctx.messages:
    #     print(m["role"], len(m["content"]), repr(m["content"][:60]))

    # 3. Call the model (streaming comes later)
    reply = await llm.complete(ctx.messages, prompt_cache_key=str(session.id))

    # 4. Count and store the reply
    n = await counter.count(reply.content)
    # Debug counters - remove later
    if settings.debug:
        print(f"estimate={n} actual={reply.prompt_tokens} cached={reply.cached_tokens}"
              f" reasoning={reply.reasoning_tokens} completion={reply.completion_tokens}")

    msg = await append_message(db, session, "assistant", reply.content,
                               model_name=reply.model,
                               token_count=n, token_count_model=counter.name)

    # 5. Queue a summary if needed (step 7)
    if ctx.needs_summary:
        ...
    return msg