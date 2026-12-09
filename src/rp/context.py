from dataclasses import dataclass
from rp.tokens import TokenCounter, EstimateCounter
from rp.models import Session, Character, Message, Summary
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class ContextResult:
    messages: list[dict]      # [{"role": "system", "content": ...}, ...]: OpenAI-compatible
    prompt_tokens: int        # our estimate, to compare with the API's usage.prompt_tokens
    needs_summary: bool       # True → the caller queues a summary job (step 7)


def render(text: str, character: Character, session: Session) -> str:
    return text.replace("{{char}}", character.name).replace("{{user}}", session.user_name)


async def build_context(
    db: AsyncSession, session: Session, counter: TokenCounter,
) -> ContextResult:
    # 1. Load the character (db.get) and build the static system text.
    #    Count it with counter.count(): it isn't stored anywhere.

    # 2. path = await get_active_path(db, session)
    #    boundary_id = path[0].parent_id if path else None
    #    chain = await get_summary_chain(db, boundary_id)

    # 3. Detect the cap case: boundary_id is not None but chain is empty
    #    → the path was cut by max_messages, not by a summary.
    #    Log a warning (logging.getLogger(__name__).warning(...)).

    # 4. Budget = (context_limit - reply_reserve) * (1 - safety_margin)
    #    Used  = system tokens + sum(s.token_count for s in chain)
    #          + sum(m.token_count for m in path)
    #    If Used > Budget: drop the OLDEST raw messages until it fits,
    #    but always keep the newest message (the user's turn).

    # 5. needs_summary = len(path) >= settings.window_max

    # 6. Build the messages list and return ContextResult.
    pass