# FAQ & Architecture Guide

## Architecture Overview

### Q: What architectural pattern does this template follow?

**Clean Architecture** with **Domain-Driven Design (DDD)** principles. The codebase is organized in concentric layers where dependencies flow inward:

```
app/
├── core/                    # Domain Layer - Business Logic
│   ├── value_objects/       # Immutable domain primitives (Email, PlainPassword, PasswordHash, ID)
│   ├── entities/            # Domain entities with business rules
│   ├── ports/               # Domain interfaces (Dependency Inversion)
│   ├── exceptions.py        # Centralized domain exceptions
│   ├── dtos/                # Data Transfer Objects and event payloads
│   └── usecases/            # Business use cases, grouped by domain entity (user/)
├── infra/                   # Infrastructure Layer - External Concerns
│   ├── api/                 # FastAPI web framework (HTTP entrypoint)
│   ├── workers/             # Background entrypoints (outbox relay, welcome consumer, inbox pruning)
│   ├── db/                  # Database (models, repositories, unit of work, migrations)
│   ├── messaging/           # Kafka publisher and topic setup
│   ├── notifications/       # Notification adapters
│   ├── auth/                # JWT authentication
│   └── security/            # Password hashing
├── config.py                # Application configuration
├── logger.py                # Structured logging (structlog)
├── telemetry.py             # OpenTelemetry tracing
└── main.py                  # ASGI entrypoint (`fastapi dev` / `fastapi run`)
```

### Q: What may `app/core` import?

Only the standard library and other `app/core` modules. Frameworks, drivers and
`app/infra` stay outside, so the core runs and tests without any of them.
[test_framework_independence.py](../tests/unit/core/test_framework_independence.py)
enforces this on every core file, relative imports included. A pure-Python
package you vet as part of the domain, such as a money library, needs an
exception in that test's `is_allowed`. Anything that does I/O belongs behind a
port in `app/core/ports`, implemented in `app/infra`.

### Q: What are Value Objects and why use them?

Value objects are immutable, self-validating domain primitives that make invalid states unrepresentable:

```python
@dataclass(frozen=True)
class Email:
    value: str
    _EMAIL_PATTERN: ClassVar = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"

    def __post_init__(self):
        if not re.match(self._EMAIL_PATTERN, self.value):
            raise InvalidEmailError(f"Invalid email address {self.value}")
```

Benefits:
- **Early validation**: Invalid data is rejected when the object is created, not deep inside business logic
- **Type safety**: Can't pass invalid data where valid data is expected
- **Self-documenting**: Types communicate valid states

### Q: When should I create a new value object?

When you have:
- Domain concepts with validation rules
- Data that should be immutable
- Primitives that appear together frequently (e.g., Money with amount and currency)

### Q: How do Entities differ from Value Objects?

- **Entities**: Have unique identity (ID). Two users with the same `id` are the same user, even if their name or email differs
- **Value Objects**: No identity, defined entirely by their values, immutable

```python
@dataclass(frozen=True, kw_only=True)
class User:  # Entity
    id: ID  # Unique identity
    name: str
    email: Email  # Value object
    password: PasswordHash  # Value object

    def __post_init__(self):
        if not self.name or not self.name.strip():
            raise InvalidUserError("Name cannot be empty")

    @staticmethod
    def ensure_owned_by(user_id: ID, actor_id: ID) -> None:
        if user_id != actor_id:
            raise PermissionDeniedError("Users can only access their own account")

    def rename(self, name: str) -> Self:
        return replace(self, name=name)

    def change_email(self, email: Email) -> Self:
        return replace(self, email=email)
```

`User` is frozen, so it is never changed in place. `rename` and `change_email` return a new instance with the same `id`, and `__post_init__` checks the business rule again. The entity owns two rules: a name cannot be blank, and only the owner may act on an account.

### Q: What are Ports and how do they work?

Ports are interfaces that define what the domain needs from infrastructure, enabling dependency inversion:

```python
class UserRepo(Protocol):
    async def save(self, user: User) -> None: ...
    async def get_by_email(self, email: Email) -> User | None: ...


class UserUnitOfWork(UnitOfWork, Protocol):
    user_repo: UserRepo
    outbox: OutboxWriter
```

The domain defines the interface, infrastructure implements it.

### Q: When should I use Unit of Work pattern?

Use a unit of work when writes need to succeed or fail together.
[CreateUserUsecase](../app/core/usecases/user/create_user.py) stages both
writes inside `async with self.uow`. The context manager commits on success
and rolls back on failure. A single read, like fetching one user, only needs a repository.

### Q: Why does GetUserUsecase use the repository directly while writes use a Unit of Work?

A unit of work exists to make several writes succeed or fail together. A read
has nothing to commit or roll back, so
[GetUserUsecase](../app/core/usecases/user/get_user.py) depends only on the
narrow `UserRepo` port instead of the whole unit of work, so it has no outbox and no transaction to commit.
The write use cases need the transaction boundary, and
[CreateUserUsecase](../app/core/usecases/user/create_user.py) also needs the
outbox in that same transaction. If a read later has to be consistent with a
write, move it into a unit of work.

### Q: How does the transactional outbox work?

It solves the **dual write** problem. If registration saved the user and then published to Kafka, a crash or a broker outage between the two would leave a user without its event. Writing both to Postgres in one transaction makes them succeed or fail together. The flow has three independent steps, each in its own process:

#### 1. Register

[CreateUserUsecase](../app/core/usecases/user/create_user.py) saves the user and enqueues a `user.created` event in one unit of work. The API returns 201 once both rows are committed. It never talks to Kafka, so registration keeps working during a broker outage.

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as API router
    participant UC as CreateUserUsecase
    participant UoW as UserUnitOfWork
    participant DB as Postgres

    Client->>API: POST /api/v1/users
    API->>UC: execute(dto)
    UC->>UoW: user_repo.get_by_email(email)
    UoW->>DB: SELECT user by email
    DB-->>UoW: row or nothing
    UoW-->>UC: User or None
    alt email already registered
        UC-->>API: UserAlreadyExistsError
        API-->>Client: 409 Conflict
    else new email
        UC->>UoW: user_repo.save(user)
        UC->>UoW: outbox.enqueue(user.created)
        UC->>UoW: commit (leaving async with)
        UoW->>DB: INSERT user + outbox row, COMMIT
        DB-->>UoW: committed
        UoW-->>UC: done
        UC-->>API: UserResponse
        API-->>Client: 201 Created
    end
```

#### 2. Relay

The [outbox relay](../app/infra/workers/outbox_relay.py) calls `dispatch_next` in a loop. It is an infrastructure worker, not a use case, because it enforces no business rule. The [repository](../app/infra/db/repositories/outbox.py) locks the oldest row with `FOR UPDATE SKIP LOCKED`, so several relays can run without sending the same row. The row is deleted only after Kafka acknowledges the send.

```mermaid
sequenceDiagram
    autonumber
    participant Relay as outbox relay
    participant UC as dispatch_next
    participant DB as Postgres
    participant Kafka

    loop every poll
        Relay->>UC: dispatch_next(uow, publisher)
        UC->>DB: SELECT oldest row FOR UPDATE SKIP LOCKED
        DB-->>UC: locked row or nothing
        alt no pending row
            UC-->>Relay: None (sleep, poll again)
        else row claimed
            UC->>Kafka: publish(event) to user-events
            alt acknowledged
                Kafka-->>UC: ack
                UC->>DB: DELETE row, COMMIT
                DB-->>UC: committed
                UC-->>Relay: event (log outbox_published)
            else send fails or times out
                Kafka-->>UC: error or timeout
                UC->>DB: ROLLBACK (row stays pending)
                DB-->>UC: rolled back
                UC-->>Relay: PublicationError (wait, retry)
            end
        end
    end
```

#### 3. Consume

The [welcome consumer](../app/infra/workers/welcome_consumer.py) passes each decoded record to [WelcomeNewUserUsecase](../app/core/usecases/user/welcome_new_user.py). Kafka can deliver a record more than once, so in one transaction the use case records the event ID in `processed_events`, then sends the welcome. A redelivered event finds its ID already recorded and is skipped. If the send fails, the transaction rolls back and the offset isn't committed, so Kafka redelivers the event and it is retried.

```mermaid
sequenceDiagram
    autonumber
    participant Kafka
    participant Consumer as welcome consumer
    participant UC as WelcomeNewUserUsecase
    participant DB as Postgres
    participant Notifier as WelcomeNotifier

    Kafka->>Consumer: record from user-events
    Note over Consumer: decode Event[UserCreated]
    alt record does not decode
        Note over Consumer: log invalid_event
        Consumer->>Kafka: commit offset + 1 (skip record)
    else decoded
        Consumer->>UC: execute(event)
        alt unsupported type or version
            UC-->>Consumer: UNSUPPORTED
            Note over Consumer: log invalid_event
            Consumer->>Kafka: commit offset + 1 (skip record)
        else user.created v1
            UC->>DB: INSERT event ID ON CONFLICT DO NOTHING
            alt ID already recorded
                DB-->>UC: no row inserted
                UC-->>Consumer: DUPLICATE
                Note over Consumer: log duplicate_event_skipped
                Consumer->>Kafka: commit offset + 1
            else new ID
                DB-->>UC: row inserted
                UC->>Notifier: send(user_id, idempotency_key=event ID)
                alt notification sent
                    Notifier-->>UC: done
                    UC->>DB: COMMIT
                    DB-->>UC: committed
                    UC-->>Consumer: SENT
                    Consumer->>Kafka: commit offset + 1
                else notification fails
                    Notifier-->>UC: error
                    UC->>DB: ROLLBACK (ID not recorded)
                    DB-->>UC: rolled back
                    UC-->>Consumer: error
                    Consumer->>Kafka: rejoin without committing (event redelivered)
                end
            end
        end
    end
```

Guarantees and trade-offs:
- **At least once, handled once.** A crash before the relay deletes its row, or before the consumer commits its offset, delivers the event again. The consumer skips any event ID it already recorded. One gap remains: if the welcome is sent but the commit fails, it is sent again. A transaction can't include an external call, so the event ID goes to the notifier as an idempotency key. In this example the notifier only logs the key. A real email provider would use it to drop the repeat.
- **The transaction stays open during the send.** The ID is kept only if the send succeeds. A second consumer with the same event waits on the ID's lock until the first one finishes. A real notifier needs a short timeout.
- **The inbox stays small.** The topic keeps events for 7 days, and the consumer process deletes older `processed_events` rows hourly with `prune_processed_events` in the [welcome consumer](../app/infra/workers/welcome_consumer.py). Both use `TOPIC_RETENTION` in [kafka.py](../app/infra/messaging/kafka.py).
- **Ordering.** One relay publishes in creation order. Several relays can reorder events.
- **Stuck events.** An event that always fails to publish blocks the ones behind it. In production, park it after a few attempts.
- **Operations.** Monitor the outbox row count and the oldest `created_at`.

### Q: Why are the outbox relay and inbox pruning not use cases?

A use case enforces a business rule about a domain entity. The relay claims a row, publishes it and deletes it. Pruning deletes rows older than a Kafka retention setting. Neither enforces a rule about a user, so they live in the infra workers ([`dispatch_next`](../app/infra/workers/outbox_relay.py) and [`prune_processed_events`](../app/infra/workers/welcome_consumer.py)) and `app/core/usecases` holds only business use cases. The core keeps just the `OutboxWriter` port that `CreateUserUsecase` needs. A change-data-capture tool such as Debezium can replace the relay without touching the core.

### Q: How do I add another event type?

1. Define a payload dataclass in `app/core/dtos/` with `EVENT_TYPE` and `VERSION`, like `UserCreated`.
2. Enqueue an `Event[YourPayload]` from the use case through its unit of work, and widen the `OutboxWriter` port to accept it. The relay needs no change: `dispatch_next` publishes whatever the outbox holds.
3. Handle it in a consumer that checks the type and version and records the event ID, like `WelcomeNewUserUsecase`. Give each independent consumer its own stable `KAFKA_GROUP_ID`.

Every event shares the same envelope:

```json
{"id":"7a85e39e-7af5-4ed7-97c1-1d3b53af8f64","event_type":"user.created","version":1,"payload":{"user_id":"..."}}
```

## Implementation Details

### Q: Which health check should I use?

- `GET /health-check/live` returns 200 whenever the API can respond, without contacting other services. Docker uses it, so a database outage does not mark the container unhealthy and trigger a restart.
- `GET /health-check/ready` runs `SELECT 1` on Postgres with a three-second limit. It returns `healthy` (200) or `unhealthy` (503). Use it to route traffic.

The API does not depend on Kafka, so Kafka is not part of its readiness. The relay and the consumer retry Kafka connections on their own.

### Q: How is it deployed to Kubernetes?

[k8s/base](../k8s/base) runs three Deployments from the same image: the API behind a Service, the outbox relay, and the welcome consumer. Each API pod:

- Runs `alembic upgrade head` in an init container. A PostgreSQL advisory lock in the [Alembic env](../app/infra/db/migrations/env.py) makes concurrent runs wait, so the first pod migrates and the rest find the schema at head. Keep migrations backward compatible, since old pods keep serving during a rollout.
- Gets traffic only once `/health-check/ready` passes, and is restarted if `/health-check/live` fails.
- Sleeps 5 seconds in `preStop`, so the Service stops routing to it before it receives SIGTERM.

The workers have no probes. They retry PostgreSQL and Kafka failures themselves, and Kubernetes restarts them if they exit. Run one relay replica to publish events in order, and at most one consumer replica per topic partition.

### Q: How does the production image get security fixes?

CI scans the locked dependencies and the production image with [Grype](https://github.com/anchore/grype), and fails on High or Critical vulnerabilities that have a fix.

The `python` base image picks up Debian security fixes only when it is rebuilt, which can happen days after Debian publishes them. The production stage runs `apt-get upgrade`, so every build includes the fixes Debian has published so far.

The trade-off is reproducibility: two builds of the same commit can contain different Debian package versions. Rebuild and redeploy to pick up new fixes. If you need identical rebuilds instead, pin the base image by digest, remove the upgrade, and update the digest when the base image is rebuilt.

### Q: How is CORS configured?

`CORS_ALLOW_ORIGINS` takes a JSON array of origins. Unset or `[]` disables CORS.

- Use HTTP or HTTPS origins without paths or trailing slashes. The scheme and port must match.
- `https://*.preview.example.com` matches `https://a.preview.example.com`, but not `https://preview.example.com` or `https://a.b.preview.example.com`.
- Invalid entries, including a bare `*`, prevent startup.
- The policy covers all routes. Preflights allow GET, POST, PUT, PATCH, DELETE and OPTIONS with the `Authorization` and `Content-Type` headers. Credentialed CORS is disabled because the API uses bearer tokens.

### Q: How does authentication work?

OAuth2 + JWT implementation:

1. User submits credentials to `/api/v1/auth/token` (form data, not JSON - OAuth2 spec requirement)
2. System validates and returns JWT access token
3. Protected endpoints require `Authorization: Bearer <token>` header
4. `GET`, `PATCH` and `DELETE /api/v1/users/{user_id}` only work on the caller's own account. Registration (`POST /api/v1/users`) stays public

Logging in:

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as API router
    participant Login as AuthenticateUserUsecase
    participant Tokens as JWTProvider
    participant DB as Postgres

    Client->>Router: POST /api/v1/auth/token
    Router->>Login: execute(email, password)
    Login->>DB: get_by_email(email)
    DB-->>Login: user or nothing
    Note over Login: verify password hash
    alt invalid credentials
        Login-->>Router: AuthenticationFailedError
        Router-->>Client: 401 Unauthorized
    else valid credentials
        Login-->>Router: UserResponse
        Router->>Tokens: create access token for user_id
        Tokens-->>Router: access_token
        Router-->>Client: 200 access_token
    end
```

Calling a protected endpoint:

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as API router
    participant Tokens as JWTProvider
    participant Lookup as GetUserUsecase
    participant DB as Postgres

    Client->>Router: GET /api/v1/auth/me with bearer token
    Router->>Tokens: get_sub(token)
    alt invalid or expired token
        Tokens-->>Router: InvalidToken
        Router-->>Client: 401 Unauthorized
    else valid token
        Tokens-->>Router: user_id
        Router->>Lookup: execute(user_id, actor_id=user_id)
        Lookup->>DB: get_by_id(user_id)
        DB-->>Lookup: user or nothing
        alt unknown user
            Lookup-->>Router: UserNotFoundError
            Router-->>Client: 401 Unauthorized
        else user found
            Lookup-->>Router: UserResponse
            Router-->>Client: 200 user
        end
    end
```

Acting on a user account:

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as API router
    participant Update as UpdateUserUsecase
    participant DB as Postgres

    Client->>Router: PATCH /api/v1/users/{user_id} with bearer token
    Note over Router: resolve the caller as above (401 if the token is invalid)
    Router->>Update: execute(user_id, actor_id, changes)
    alt user_id is not the caller
        Update-->>Router: PermissionDeniedError
        Router-->>Client: 403 Forbidden
    else own account
        Update->>DB: get_by_id(user_id), update(user)
        DB-->>Update: updated user
        Update-->>Router: UserResponse
        Router-->>Client: 200 user
    end
```

The ownership rule lives in `User.ensure_owned_by`, which the use cases call, not in the router, so every entrypoint gets it. The check runs before any lookup, so a 403 never reveals whether another user's ID exists. Real services usually add roles or permissions on top, for example letting an admin manage any account.

**Important**: OAuth2 requires `username` field even when using email:

```javascript
const formData = new URLSearchParams();
formData.append('username', email);  // Email goes in 'username' field
formData.append('password', password);
```

### Q: How is error handling structured?

Every domain error inherits from `DomainException`, and value validation
errors share `InvalidValueError`. Missing resources derive from
`NotFoundError` and state conflicts from `ConflictError`, so a new
`OrderNotFoundError` needs no new mapping. The bases are named for the domain
idea, not the status code. Use cases raise them and never mention HTTP.
One exception handler in
[extensions.py](../app/infra/api/extensions.py) maps each error to its status
code, so routers need no `try`/`except`:

```python
@router.post("", status_code=201)
async def create(dto: CreateUserRequest, usecase: CreateUserUsecase) -> UserResponse:
    return await usecase.execute(dto)
```

| Domain error | HTTP status |
|---|---|
| `InvalidValueError` (invalid email, ID, password or user) | 400 |
| `AuthenticationFailedError` | 401 |
| `PermissionDeniedError` | 403 |
| `NotFoundError` (`UserNotFoundError`) | 404 |
| `ConflictError` (`UserAlreadyExistsError`) | 409 |

### Q: What's the testing strategy?

- **Unit Tests**: Test use cases against in-memory fakes of the ports ([tests/unit/fakes.py](../tests/unit/fakes.py)), which check behavior rather than calls
- **Integration Tests**: Test the full stack against real Postgres and Kafka containers
- **Coverage**: CI fails below 95%

```python
async def test_create_user_stores_the_hash_not_the_password(use_case, valid_dto, uow):
    await use_case.execute(valid_dto)

    saved = await uow.user_repo.get_by_email(Email("john@example.com"))
    assert saved.password == PasswordHash("hashed:validpassword123")
```

### Q: Why use SQLModel with Alembic?

- **SQLModel**: Type-safe ORM that integrates with Pydantic and FastAPI
- **Alembic**: Robust migration system for schema evolution
- **PostgreSQL**: Production-ready database with ACID compliance

## Development Workflow

### Q: How do I add a new feature?

1. **Define value objects** for new domain concepts
2. **Create/update entities** with business rules
3. **Add ports** for external dependencies
4. **Implement use cases** for business operations
5. **Add infrastructure** (repositories, API endpoints, workers)
6. **Write tests** at appropriate layers

### Q: How does dependency injection work?

FastAPI's `Depends` system builds each use case from its dependencies:

```python
def get_create_user_usecase(uow: UnitOfWork, hasher: Hasher) -> CreateUserUsecase:
    return CreateUserUsecase(uow, hasher)


CreateUser = Annotated[CreateUserUsecase, Depends(get_create_user_usecase)]
```

Workers have no `Depends`, so they build their use cases directly, as in the [welcome consumer](../app/infra/workers/welcome_consumer.py). The relay and the pruning job are not use cases, so the workers call their functions directly.

### Q: What are pre-commit hooks?

Automated checks that run before each commit:
- File validation (YAML, JSON, TOML, merge conflicts, large files)
- Linting and formatting with Ruff
- Type checking with ty
- Commit message validation with commitlint ([Conventional Commits](https://www.conventionalcommits.org/))

Install with `make pre-commit-install`, bypass with `git commit --no-verify` when needed.

### Q: How is configuration managed?

Pydantic Settings provides type-safe configuration with validation:

```python
class Settings(BaseSettings):
    ENV: Env = Env.DEV  # test, dev or prod
    DB_URL: PostgresDsn  # Required, validated
    JWT_SECRET_KEY: SecretStr = SecretStr(DEFAULT_JWT_SECRET_KEY)  # dev-only default
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @model_validator(mode="after")
    def check_prod_secrets(self) -> Self:
        if (
            self.ENV == Env.PROD
            and self.JWT_SECRET_KEY.get_secret_value() == DEFAULT_JWT_SECRET_KEY
        ):
            raise ValueError("JWT_SECRET_KEY must be set in prod")
        return self
```

`JWT_SECRET_KEY` has an unsafe default so local development works without setup. The app refuses to start when `ENV=prod` and the default is still in use.
