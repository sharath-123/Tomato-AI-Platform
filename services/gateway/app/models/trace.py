
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from services.gateway.app.core.database import Base


class Trace(Base):
    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id"), index=True
    )

    provider: Mapped[str] = mapped_column(String(50))
    model: Mapped[str] = mapped_column(String(150))
    status: Mapped[str] = mapped_column(String(30), default="success")

    latency_ms: Mapped[float] = mapped_column(Float, default=0)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_inr: Mapped[float] = mapped_column(Float, default=0)

    cache_hit: Mapped[bool] = mapped_column(default=False)
    error_type: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
