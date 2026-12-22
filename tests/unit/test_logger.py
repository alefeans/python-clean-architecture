import io
import json
import logging

import pytest
import structlog

from app.core.entities.user import User
from app.core.usecases.user import DeleteUserUsecase
from app.core.value_objects.email import Email
from app.core.value_objects.id import ID
from app.core.value_objects.password import PasswordHash
from app.logger import configure_logging
from tests.unit.fakes import InMemoryUserUnitOfWork


@pytest.fixture
def json_log():
    root = logging.getLogger()
    handlers, level = root.handlers, root.level
    # The migration tests run alembic's fileConfig, which disables every logger that already exists.
    for existing in logging.root.manager.loggerDict.values():
        if isinstance(existing, logging.Logger):
            existing.disabled = False
    stream = io.StringIO()
    configure_logging("INFO", json_logs=True, handler=logging.StreamHandler(stream))
    yield stream
    root.handlers, root.level = handlers, level
    structlog.reset_defaults()


def test_stdlib_log_extra_becomes_json_fields(json_log):
    logging.getLogger("app.core.usecases.user.delete_user").info(
        "user_deleted", extra={"user_id": "42"}
    )

    record = json.loads(json_log.getvalue())
    assert (record["event"], record["user_id"]) == ("user_deleted", "42")


def test_uvicorn_color_message_is_not_logged(json_log):
    logging.getLogger("uvicorn.error").info(
        "Started", extra={"color_message": "\x1b[32mStarted\x1b[0m"}
    )

    assert "color_message" not in json.loads(json_log.getvalue())


async def test_core_use_case_log_line_keeps_event_name_and_user_id(json_log):
    user = User(
        id=ID.generate(),
        name="Test",
        email=Email("test@test.com"),
        password=PasswordHash("hash"),
    )

    await DeleteUserUsecase(uow=InMemoryUserUnitOfWork([user])).execute(
        str(user.id), str(user.id)
    )

    record = json.loads(json_log.getvalue())
    assert (record["event"], record["user_id"]) == ("user_deleted", str(user.id))
    assert record["logger"] == "app.core.usecases.user.delete_user"
