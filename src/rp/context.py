import logging
from dataclasses import dataclass
from rp.tokens import TokenCounter, EstimateCounter
from rp.models import Session, Character, Message, Summary
from rp.summaries import get_summary_chain
from rp.tree import get_active_path
from rp.config import settings
from rp.render import render
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


@dataclass
class ContextResult:
    messages: list[dict]  # [{"role": "system", "content": ...}, ...]: OpenAI-compatible
    prompt_tokens: int  # our estimate, to compare with the API's usage.prompt_tokens
    needs_summary: bool  # True → the caller queues a summary job (step 7)


async def build_context(
    db: AsyncSession, session: Session, counter: TokenCounter
) -> ContextResult:
    """Assemble the prompt for the session's active branch, within the token budget."""

    # [system]  system_prompt + description + scenario + user_persona + example_dialogue
    #       ## Story so far
    #       Summary A
    #       Summary B
    # [assistant] greeting      ┐
    # [user]      ...           │ the raw path from get_active_path
    # [assistant] ...           ┘

    character = await db.get(Character, session.character_id)
    if character is None:
        raise ValueError(f"Character {session.character_id} not found")

    # 1. Static system text: render, drop empty parts, join
    parts = [
        character.system_prompt,
        character.description and f"Description:\n{character.description}",
        character.scenario and f"Scenario:\n{character.scenario}",
        session.user_persona and f"About {{{{user}}}}:\n{session.user_persona}",
        character.example_dialogue and f"Example dialogue:\n{character.example_dialogue}",
    ]
    system_text = "\n\n".join(render(p, character, session) for p in parts if p)

    # 2. Active path, boundary, summaries
    path = await get_active_path(db, session)
    boundary_id = path[0].parent_id if path else None
    chain = await get_summary_chain(db, boundary_id)

    # 3. Path cut by max_messages rather than by a summary
    if boundary_id is not None and not chain:
        logger.warning(
            "Session %s: active path cut at %s by max_messages, not by a summary; "
            "older messages are missing from the context.",
            session.id, boundary_id,
        )

    if chain:
        system_text += "\n\n## Story so far\n" + "\n\n".join(s.content for s in chain)

    # 4. Budget: drop the oldest raw messages, always keep the newest
    #    prompt_overhead is per request, so it lowers the budget once; it is never part of
    #    the stored token_count of a message or of prompt_tokens.
    available = settings.context_limit - settings.reply_reserve - settings.prompt_overhead
    budget = available * (1 - settings.safety_margin)
    system_tokens = await counter.count(system_text)
    used = system_tokens + sum(m.token_count for m in path)

    needs_summary = len(path) >= settings.window_max      # 5. before trimming
    while used > budget and len(path) > 1:
        used -= path[0].token_count
        path = path[1:]
        needs_summary = True
    if used > budget:
        raise ValueError(
            f"Session {session.id}: system prompt and newest message alone "
            f"({used} tokens) exceed the budget ({int(budget)})"
        )

    # 6. Assemble
    messages = [{"role": "system", "content": system_text}]
    messages += [{"role": m.role, "content": m.content} for m in path]
    return ContextResult(messages=messages, prompt_tokens=used, needs_summary=needs_summary)
