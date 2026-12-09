import uuid
from datetime import datetime
from typing import Any, ClassVar

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    FetchedValue,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        datetime: DateTime(timezone=True),
        dict: JSONB,
    }


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text("uuidv7()"))
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default="")
    system_prompt: Mapped[str] = mapped_column(Text, server_default="")
    scenario: Mapped[str] = mapped_column(Text, server_default="")
    first_message: Mapped[str] = mapped_column(Text, server_default="")
    example_dialogue: Mapped[str] = mapped_column(Text, server_default="")
    settings: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), server_onupdate=FetchedValue())

    sessions: Mapped[list[Session]] = relationship(back_populates="character", passive_deletes="all")


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text("uuidv7()"))
    character_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("characters.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(Text, server_default="New Chat")
    user_name: Mapped[str] = mapped_column(Text, server_default="User")
    user_persona: Mapped[str] = mapped_column(Text, server_default="")
    settings: Mapped[dict] = mapped_column(server_default=text("'{}'::jsonb"))
    active_leaf_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), server_onupdate=FetchedValue()
    )

    character: Mapped[Character] = relationship(back_populates="sessions")

    __table_args__ = (
        ForeignKeyConstraint(
            ["active_leaf_id", "id"],
            ["messages.id", "messages.session_id"],
            name="fk_sessions_active_leaf",
            ondelete="SET NULL (active_leaf_id)",
            use_alter=True,          # circular FK → added via ALTER TABLE
        ),
        Index("idx_sessions_character_id", "character_id"),
        Index("idx_sessions_updated_at", text("updated_at DESC")),
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text("uuidv7()"))
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="CASCADE")
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    depth: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    token_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    token_count_model: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column("metadata", server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        UniqueConstraint("id", "session_id", name="uq_messages_id_session"),
        ForeignKeyConstraint(
            ["parent_id", "session_id"],
            ["messages.id", "messages.session_id"],
            name="fk_messages_parent",
            ondelete="CASCADE",
        ),
        CheckConstraint("role IN ('system', 'user', 'assistant')", name="chk_messages_role"),
        CheckConstraint("depth >= 0", name="chk_messages_depth"),
        CheckConstraint("token_count >= 0", name="chk_messages_token_count"),
        CheckConstraint("parent_id IS DISTINCT FROM id", name="chk_messages_no_self_parent"),
        Index("idx_messages_parent", "parent_id", "created_at"),
        Index(
            "idx_messages_session_roots", "session_id", "created_at",
            postgresql_where=text("parent_id IS NULL"),
        ),
        Index("idx_messages_session", "session_id"),
    )


class Summary(Base):
    __tablename__ = 'summaries'

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text("uuidv7()"))
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sessions.id", ondelete="CASCADE")
    )
    parent_summary_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    start_message_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    end_message_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    start_depth: Mapped[int] = mapped_column()
    end_depth: Mapped[int] = mapped_column()
    level: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    content: Mapped[str] = mapped_column(Text, server_default="")
    token_count: Mapped[int] = mapped_column(server_default=text("0"))
    token_count_model: Mapped[str | None] = mapped_column(Text)
    embedding: Mapped[Any | None] = mapped_column(Vector(1536))  # nullable by default
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), server_onupdate=FetchedValue())

    __table_args__ = (
        UniqueConstraint("id", "session_id", name="uq_summaries_id_session"),
        UniqueConstraint("end_message_id", "level", name="uq_summaries_end_level"),
        ForeignKeyConstraint(
            ["parent_summary_id", "session_id"],
            ["summaries.id", "summaries.session_id"],
            name="fk_summaries_parent",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["start_message_id", "session_id"],
            ["messages.id", "messages.session_id"],
            name="fk_summaries_start_msg",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["end_message_id", "session_id"],
            ["messages.id", "messages.session_id"],
            name="fk_summaries_end_msg",
            ondelete="CASCADE",
        ),

        CheckConstraint("end_depth >= start_depth", name="chk_summaries_depth_range"),
        CheckConstraint("parent_summary_id IS DISTINCT FROM id", name="chk_summaries_no_self_parent"),
        CheckConstraint("status <> 'done' OR content <> ''", name="chk_summaries_done_has_content"),
        CheckConstraint("start_depth >= 0", name="chk_summaries_start_depth"),
        CheckConstraint("level >= 1", name="chk_summaries_level"),
        CheckConstraint("status IN ('pending', 'done', 'failed')", name="chk_summaries_status"),
        CheckConstraint("token_count >= 0", name="chk_summaries_token_count"),

        Index("idx_summaries_start_msg", "start_message_id"),
        Index("idx_summaries_session", "session_id"),
        Index(
            "idx_summaries_parent", "parent_summary_id",
            postgresql_where=text("parent_summary_id IS NOT NULL"),
        ),
        Index(
            "idx_summaries_unfinished", "created_at",
            postgresql_where=text("status <> 'done'"),
        ),
        Index(
            "idx_summaries_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_where=text("embedding IS NOT NULL"),  # <-- WHERE clause
        ),
    )