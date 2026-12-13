# Python Clean Architecture

## Overview

<p align="left">
  <a href="https://skillicons.dev">
    <img src="https://skillicons.dev/icons?i=py,fastapi,postgres,docker&theme=dark" />
  </a>
</p>

Production-ready modern Python template featuring **Clean Architecture**, **Domain-Driven Design (DDD)**, and **FastAPI**. It demonstrates how to structure applications with proper separation of concerns, comprehensive testing, and type safety.

## Technology Stack

This template provides a solid foundation that can be easily extended for any domain. It features:

- Language: [Python 3.15](https://www.python.org/)
- Container: [Docker](https://www.docker.com/), and [Docker Compose](https://docs.docker.com/compose/)
- Package management: [uv](https://docs.astral.sh/uv/)
- Web framework: [FastAPI](https://fastapi.tiangolo.com/)
- Web server: [Uvicorn](http://www.uvicorn.org/) via the [FastAPI CLI](https://fastapi.tiangolo.com/fastapi-cli/) (`fastapi dev` / `fastapi run`)
- Database: [Postgres](https://www.postgresql.org/)
- Database migrations: [Alembic](https://alembic.sqlalchemy.org/en/latest/)
- ORM: [SQLModel](https://sqlmodel.tiangolo.com/)
- Password hashing: [pwdlib](https://frankie567.github.io/pwdlib/) (Argon2)
- Authentication: [OAuth2 + JWT (PyJWT)](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- Testing: [Pytest](https://docs.pytest.org/en/latest/) + [Testcontainers](https://testcontainers.com/) (real Postgres, schema built from migrations)
- Logging: [structlog](https://www.structlog.org/) (pretty console in dev, JSON in prod, with trace ids)
- Tracing: [OpenTelemetry](https://opentelemetry.io/) (FastAPI + SQLAlchemy spans, OTLP export, [Jaeger](https://www.jaegertracing.io/) locally)
- CI: [GitHub Actions](.github/workflows/ci.yml) + [Dependabot](.github/dependabot.yml)
- Linter: [Ruff](https://github.com/astral-sh/ruff)
- Type checker: [ty](https://docs.astral.sh/ty/)
- Code formatter: [Ruff](https://github.com/astral-sh/ruff)
- Pre-commit hooks: [prek](https://prek.j178.dev/) (drop-in, faster `pre-commit`)
- Local [development hot reload](#hot-reload), [watch](#watch-mode-for-tests) mode for tests, full [Asyncio](https://docs.python.org/3/library/asyncio.html) support, etc...

## What's Included

- **User Management**: Complete user CRUD operations with proper DTOs and use cases
- **Authentication System**: JWT-based authentication with OAuth2 support
- **Clean Architecture Structure**: Well-organized layers with clear boundaries
- **Value Objects**: Email, Password, and ID (UUID-validated) value objects with validation
- **Repository Pattern**: Abstract interfaces with concrete implementations
- **Unit of Work Pattern**: Transaction management across repositories
- **Centralized Exception Handling**: Domain-specific exceptions for better error management
- **Comprehensive Tests**: Unit tests using mocks and integration tests
- **Development Tools**: Hot reload, test watch mode, and pre-commit hooks

📚 **Documentation:**
- [FAQ & Architecture Guide](docs/FAQ.md) - Architecture overview and common questions

## Usage

While it's possible to run the application locally just using Python, it's highly recommended to install [Docker](https://www.docker.com/) to keep your local environment clean and facilitate the use of all the features.

### Configuration

The application uses environment variables for configuration. You can check all the available options [here](app/config.py). You can create and fill a `.env` file using the [.env.example](.env.example) file as a reference, or set them manually like this:

```sh
export DB_URL="<database_url>"
export JWT_SECRET_KEY="<my_super_secret_key>"
...
```

If using Docker, just edit the environment variables on [docker-compose.yml](./docker-compose.yml).

#### Cross-origin requests (CORS)

Set `CORS_ALLOW_ORIGINS` in your environment or `.env` to a JSON array of frontend origins.
Docker Compose reads the same setting. Restart the app or recreate its container after changes.
Leaving the setting unset or using `[]` disables CORS in every environment.

```dotenv
CORS_ALLOW_ORIGINS='["http://localhost:3000","https://app.example.com","https://*.preview.example.com"]'
```

Use HTTP or HTTPS origins without paths or trailing slashes. The scheme and port must match.
The wildcard above matches `https://a.preview.example.com` but excludes both
`https://preview.example.com` and `https://a.b.preview.example.com`.
Invalid entries, including a bare `*`, prevent startup.

The policy covers all routes. Preflights allow GET, POST, PUT, PATCH, DELETE and OPTIONS,
with `Authorization`, `Content-Type` and standard CORS-safelisted headers. Browsers can cache
preflight results for 600 seconds. The API allows bearer tokens, disables credentialed CORS
and exposes no additional response headers.

### Installing

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run (it installs the right Python and creates `.venv` for you):

```sh
uv sync
```
### Type Checking

```sh
uv run ty check
```

### Linting

```sh
uv run ruff check .
```

### Code Formatting

```sh
uv run ruff format app tests/
```

### Pre-commit Hooks

The template uses pre-commit hooks to automatically run linting, formatting, and type checking before commits:

```sh
# Install pre-commit hooks (run once after cloning)
make pre-commit-install

# Run all pre-commit hooks manually
make pre-commit-run

# Hooks will run automatically on git commit
# To bypass hooks temporarily: git commit --no-verify
```

### Starting the Application

⚠️ If not using Docker, remember to run the [init.sql](scripts/pg/init.sql) in your local database before running the application.

```sh
# Local development (requires local PostgreSQL)
uv run alembic upgrade head && uv run fastapi dev --port 8080

# with Docker - Production build (optimized image)
docker compose up app pg-db -d

# with Docker - Development build (with hot reload and dev dependencies)
docker compose up app-dev pg-db -d

# Using Make commands
make docker-up          # Production Docker setup
make docker-up-dev      # Development Docker setup with hot reload
```

Then, open the browser on [http://localhost:8080/docs](http://localhost:8080/docs) to see the OpenAPI docs. With Docker, traces are available in Jaeger at [http://localhost:16686](http://localhost:16686) (set `OTEL_EXPORTER_OTLP_ENDPOINT` to export them elsewhere):

![](docs/openapi.png)

### Tests

Integration tests start a throwaway Postgres with Testcontainers (only Docker is needed), build the schema with the Alembic migrations, and fail if the migrations drift from the models. Set `TEST_DB_URL` to use an existing database instead. Its data is wiped, so never point it at a database you care about. `DB_URL` is ignored by the tests.

```sh
# to run all the tests
uv run pytest

# to run only the unit tests
uv run pytest tests/unit/

# to run only the integration tests
uv run pytest tests/integration/

# with Docker
docker compose up tests
```

## Development Workflow

### Hot Reload

`fastapi dev` (used by `make start` and the `app-dev` Docker service) reloads on code changes, so you can have faster development feedback like this:

![](docs/dev-hot-reload.gif)

### Watch Mode for Tests

Tests can also be triggered automatically whenever a test file is modified due to the use of [pytest-watcher](https://pypi.org/project/pytest-watcher/), which leads to a nice and efficient TDD workflow:

![](docs/test-hot-reload.gif)

For other options, you can use:

```sh
# to watch all project tests (using dev image with dependencies)
docker compose up watch

# to watch only unit tests
docker compose up watch-unit

# to watch only integration tests
docker compose up watch-integration

# without Docker
uv run ptw --now --clear "$PWD" tests/
uv run ptw --now --clear "$PWD" tests/unit/
uv run ptw --now --clear "$PWD" tests/integration/

# Using Make commands for local development
make watch-tests           # Watch all tests
make watch-unit-tests      # Watch unit tests only
make watch-integration-tests # Watch integration tests only
```

## Kafka sample

Start the single-node broker, API and independent logging worker with Docker Compose.
Wait for the API health check and the worker's partition assignment. The following
example uses curl and jq. On subsequent runs, skip registration for an existing user.

```sh
docker compose up -d --build app worker
docker compose ps
docker compose logs worker
url=http://localhost:8080
curl -fsS "$url/api/v1/users" -H 'Content-Type: application/json' \
  -d '{"name":"Sample","email":"sample@example.com","password":"sample-pass"}'
token=$(curl -fsS "$url/api/v1/auth/token" \
  -d 'username=sample@example.com&password=sample-pass' | jq -er .access_token)
id=$(curl -fsS "$url/v1/messages" -H "Authorization: Bearer $token" \
  -H 'Content-Type: application/json' -d '{"text":"hello"}' | jq -er .id)
echo "$id"
docker compose logs -f worker | grep -F "$id"
```

Use Ctrl-C to stop following the logs and `docker compose down` to stop the stack.
**Never send secrets.** The worker writes the full text and ID as JSON fields at
INFO level. The broker is intended for local development and uses plaintext
on the Compose network.

The authenticated `POST /v1/messages` endpoint returns 202 after Kafka acknowledges
the record. A 503 means the producer is starting or delivery could not be confirmed
within five seconds. A timed-out request might still be delivered. Retrying can
create another ID. The worker reads retained history for a fresh group and commits
after logging. A crash before commit can duplicate a log. Invalid records produce
a metadata-only warning and are skipped.

Both processes create the topic independently and retry setup during outages.
Compose defaults to `KAFKA_BOOTSTRAP_SERVERS=kafka:9092`,
`KAFKA_TOPIC=sample-messages` and `KAFKA_GROUP_ID=sample-logger`. Keep the topic
shared and the group stable across replicas. The sample creates one partition
with one replica, so only one group member processes it at a time.
Outside Compose, set the same variables for the API and `uv run python -m app.infra.worker`
using a reachable broker (default `localhost:9092`) and configure `DB_URL` as above.
Run `uv run pytest tests/integration/test_kafka.py` with Docker available.
See the [event contract and acceptance scenarios](docs/kafka-pubsub.md).

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
