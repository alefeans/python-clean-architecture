from typing import Annotated

from fastapi import Depends, Request

from app.core.usecases.publish_message import PublishMessageUsecase


def get_publish_message(request: Request) -> PublishMessageUsecase:
    return PublishMessageUsecase(request.app.state.publisher)


PublishMessage = Annotated[PublishMessageUsecase, Depends(get_publish_message)]
