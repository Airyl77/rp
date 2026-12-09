import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from rp.models import Summary


SUMMARY_CHAIN_SQL = text(
    """WITH RECURSIVE chain AS (SELECT id, parent_summary_id
                                FROM summaries
                                WHERE end_message_id = :boundary_id
                                  AND level = 1
                                  AND status = 'done'
                                UNION ALL
                                SELECT s.id, s.parent_summary_id
                                FROM summaries s
                                         JOIN chain c ON s.id = c.parent_summary_id)
       SELECT summaries.*
       FROM summaries
                JOIN chain ON summaries.id = chain.id
       ORDER BY summaries.start_depth""")


async def get_summary_chain(db: AsyncSession, boundary_id: uuid.UUID | None) -> list[Summary]:
    """Return the level-1 summary chain ending at boundary_id, oldest first."""
    if boundary_id is None:
        return []
    result = await db.execute(
        select(Summary).from_statement(SUMMARY_CHAIN_SQL),
        {"boundary_id": boundary_id},
    )
    return list(result.scalars().all())
