from asyncpg import InterfaceError, PostgresError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

DBSession = AsyncSession
SessionMaker = async_sessionmaker[DBSession]


def create_sessionmaker(engine: AsyncEngine) -> SessionMaker:
    return async_sessionmaker(engine, class_=DBSession, expire_on_commit=False)


async def database_ready(sessions: SessionMaker) -> bool:
    try:
        async with sessions() as session:
            result = await session.exec(select(1))
            return result.one() == 1
    except SQLAlchemyError, PostgresError, InterfaceError, OSError:
        return False
