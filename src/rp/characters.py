from sqlalchemy.ext.asyncio import AsyncSession

from rp.models import Character


async def create_character(
    db: AsyncSession,
    name: str,
    *,
    description: str = "",
    system_prompt: str = "",
    scenario: str = "",
    first_message: str = "",
    example_dialogue: str = "",
    settings: dict | None = None,
) -> Character:
    """Create and flush a character with the supplied profile and generation settings."""
    character = Character(
        name=name,
        description=description,
        system_prompt=system_prompt,
        scenario=scenario,
        first_message=first_message,
        example_dialogue=example_dialogue,
        settings=settings or {},
    )
    db.add(character)
    await db.flush()          # character.id is now set
    return character
