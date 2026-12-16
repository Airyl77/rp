from rp.models import Character, Session


def render(text: str, character: Character, session: Session) -> str:
    return text.replace("{{char}}", character.name).replace(
        "{{user}}",
        session.user_name,
    )