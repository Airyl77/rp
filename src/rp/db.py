from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from rp.config import settings

engine = create_async_engine(settings.database_url, echo=settings.db_echo)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)