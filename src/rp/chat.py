from sqlalchemy.ext.asyncio import AsyncSession

from rp.context import ContextResult, build_context
from rp.models import Session, Message
from rp.tokens import TokenCounter
from rp.tree import append_message
from rp.llm import LLMClient, Reply


def build_reply_meta(reply: Reply, ctx: ContextResult) -> dict:
    """Build Message.meta for an assistant message, with the same keys for every provider."""
    meta = {
        "reasoning_text": reply.reasoning,
        "reasoning_tokens": reply.reasoning_tokens,
        "finish_reason": reply.finish_reason,
        "usage": {
            "prompt": reply.prompt_tokens,
            "cached": reply.cached_tokens,
            "completion": reply.completion_tokens,
        },
        "prompt_estimate": ctx.prompt_tokens,
        "cost": reply.cost,
        "response_id": reply.response_id,
    }
    # Only encrypted items can be sent back to the provider; the rest are useless later
    items = [item for item in reply.reasoning_items if item.get("encrypted_content")]
    if items:
        meta["reasoning_items"] = items
    return meta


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
    # Debug counters. Healthy: prompt actual - estimate stays roughly constant.
    print(f"prompt estimate={ctx.prompt_tokens} actual={reply.prompt_tokens} "
          f"cached={reply.cached_tokens} | reply estimate={n} "
          f"actual={reply.completion_tokens} | reasoning={reply.reasoning_tokens}")

    msg = await append_message(db, session, "assistant", reply.content,
                               model_name=reply.model,
                               token_count=n, token_count_model=counter.name,
                               meta=build_reply_meta(reply, ctx))

    # 5. Queue a summary if needed (step 7)
    if ctx.needs_summary:
        ...
    return msg