from functools import lru_cache
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from database.models import Base
from config import DATABASE_URL


@lru_cache(maxsize=1)
def _get_engine_url():
    return DATABASE_URL


def _create_engine():
    return create_async_engine(
        DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


def get_engine():
    if not hasattr(get_engine, "_engine"):
        get_engine._engine = _create_engine()
    return get_engine._engine


def get_async_sessionmaker():
    if not hasattr(get_async_sessionmaker, "_maker"):
        get_async_sessionmaker._maker = async_sessionmaker(
            get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return get_async_sessionmaker._maker


class _LazySessionFactory:
    """Lazy async_sessionmaker — defers engine creation until first use."""

    def __call__(self):
        return get_async_sessionmaker()()


AsyncSessionFactory = _LazySessionFactory()


async def init_db():
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
