from sqlalchemy.ext.asyncio import AsyncSession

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

    # 3. Call the model (streaming comes later)
    reply = await llm.complete(ctx.messages)

    # 4. Count and store the reply
    n = await counter.count(reply.content)
    # Debug counters
    print(f"estimate={n}  actual={reply.prompt_tokens}  cached={reply.cached_tokens}  reasoning={reply.reasoning_tokens}")

    msg = await append_message(db, session, "assistant", reply.content,
                               model_name=reply.model,
                               token_count=n, token_count_model=counter.name)

    # 5. Queue a summary if needed (step 7)
    if ctx.needs_summary:
        ...
    return msg