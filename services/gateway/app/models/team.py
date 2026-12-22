import uuid

from datetime import datetime, timezone
from sqlalchemy import (
    String,
    Integer,
    Float,
    DateTime,
    ForeignKey,
    JSON,
    Boolean,
)

from sqlalchemy.orm import Mapped, mapped_column

from services.gateway.app.core.database import Base

class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(
        String(36),
        primary_key = True,
        default = lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(
        String(100),
        nullable = False,
        unique = True,
    )

    rpm_limit : Mapped[float] = mapped_column(
        Integer,
        default = 60,
        nullable = False,
    )

    budget_inr : Mapped[float] = mapped_column(
        Float,
        default = 1000.0,
        nullable = False,
    )

    blocked_topics : Mapped[list] = mapped_column(
        JSON,
        default = list,
        nullable = False,
    )

    created_at : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default = lambda: datetime.now(timezone.utc),
    )
    routing_policy = mapped_column(
        String(20),
        nullable=False,
        default="quality",
        server_default="quality",
    )

class APIKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key = True,
        default = lambda: str(uuid.uuid4()),
    )

    team_id : Mapped[str] = mapped_column(
        ForeignKey("teams.id"),
        nullable = False,
        index = True,
    )

    key_hash: Mapped[str] = mapped_column(
        String(64),
        unique = True,
        nullable = False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default = True,
        nullable = False,
    )

    created_at : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default = lambda: datetime.now(timezone.utc),
    )