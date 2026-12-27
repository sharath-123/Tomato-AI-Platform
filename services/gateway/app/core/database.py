
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)
from sqlalchemy.orm import DeclarativeBase

from services.gateway.app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
)


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session



async def init_db():
    from services.gateway.app.models.team import (
        Team,
        APIKey,
        BudgetReservation,
    )

    from services.gateway.app.models.prompt import (
        Prompt,
        PromptVersion,
    )
    from services.gateway.app.models.trace import Trace

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    print("Tomato AI: Database tables initialized")


async def close_db():
    await engine.dispose()
