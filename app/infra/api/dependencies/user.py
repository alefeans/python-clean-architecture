from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends, Request

from app.core.ports import user
from app.infra.db import SessionMaker
from app.infra.db.repositories.user import UserRepo
from app.infra.db.unit_of_work.user import user_uow_factory


def get_sessionmaker(request: Request) -> SessionMaker:
    return request.app.state.sessionmaker


Sessions = Annotated[SessionMaker, Depends(get_sessionmaker)]


async def get_user_repo(sessions: Sessions) -> AsyncGenerator[user.UserRepo]:
    async with sessions() as session:
        yield UserRepo(session)


async def get_user_uow(sessions: Sessions) -> AsyncGenerator[user.UserUnitOfWork]:
    async with sessions() as session:
        yield user_uow_factory(session)


Repo = Annotated[user.UserRepo, Depends(get_user_repo)]
UnitOfWork = Annotated[user.UserUnitOfWork, Depends(get_user_uow)]
