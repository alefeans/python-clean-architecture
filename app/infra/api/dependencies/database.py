from typing import Annotated

from fastapi import Depends, Request

from app.infra.db import SessionMaker


def get_sessionmaker(request: Request) -> SessionMaker:
    return request.app.state.sessionmaker


Sessions = Annotated[SessionMaker, Depends(get_sessionmaker)]
