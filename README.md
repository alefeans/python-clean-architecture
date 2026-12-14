# Python Clean Architecture

## Overview

<p align="left">
  <a href="https://skillicons.dev">
    <img src="https://skillicons.dev/icons?i=py,fastapi,postgres,redis,kafka,docker,kubernetes&theme=dark" />
  </a>
</p>

Production-ready modern Python template featuring **Clean Architecture**, **Domain-Driven Design (DDD)**, and **FastAPI**. It demonstrates how to structure applications with proper separation of concerns, comprehensive testing, and type safety.

![Architecture overview: the API, outbox relay, and welcome consumer share one core; adapters implement its ports](docs/architecture.svg)

## Technology Stack

This template provides a solid foundation that can be easily extended for any domain. It features:

- Language: [Python 3.15](https://www.python.org/)
- Container: [Docker](https://www.docker.com/), and [Docker Compose](https://docs.docker.com/compose/)
- Deployment: [Kubernetes](https://kubernetes.io/) manifests with [Kustomize](https://kustomize.io/)
- Package management: [uv](https://docs.astral.sh/uv/)
- Web framework: [FastAPI](https://fastapi.tiangolo.com/)
- Web server: [Uvicorn](http://www.uvicorn.org/) via the [FastAPI CLI](https://fastapi.tiangolo.com/fastapi-cli/) (`fastapi dev` / `fastapi run`)
- Database: [Postgres](https://www.postgresql.org/)
- Cache: [Redis](https://redis.io/) with [redis-py](https://redis.readthedocs.io/) (login throttling counters)
- Database migrations: [Alembic](https://alembic.sqlalchemy.org/en/latest/)
- ORM: [SQLModel](https://sqlmodel.tiangolo.com/)
- Messaging: [Apache Kafka](https://kafka.apache.org/) with [aiokafka](https://aiokafka.readthedocs.io/en/stable/)
- Password hashing: [pwdlib](https://frankie567.github.io/pwdlib/) (Argon2)
- Authentication: [OAuth2 + JWT (PyJWT)](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- Testing: [Pytest](https://docs.pytest.org/en/latest/) + [Testcontainers](https://testcontainers.com/) (real Postgres, Kafka, and Redis, with the schema built from migrations)
- Logging: [structlog](https://www.structlog.org/) (pretty console in dev, JSON in prod, with trace ids)
- Tracing: [OpenTelemetry](https://opentelemetry.io/) (FastAPI + SQLAlchemy spans, OTLP export, [Jaeger](https://www.jaegertracing.io/) locally)
- CI: [GitHub Actions](.github/workflows/ci.yml) + [Dependabot](.github/dependabot.yml)
- Linter and code formatter: [Ruff](https://github.com/astral-sh/ruff)
- Type checker: [ty](https://docs.astral.sh/ty/)
- Pre-commit hooks: [prek](https://prek.j178.dev/) (drop-in, faster `pre-commit`)
- Local [development hot reload](#hot-reload), [watch](#watch-mode-for-tests) mode for tests, full [Asyncio](https://docs.python.org/3/library/asyncio.html) support, etc...

## What's Included

- **User Management**: Complete user CRUD operations with proper DTOs and use cases
- **Authentication System**: JWT-based authentication with OAuth2 support
- **Login Throttling**: Repeated failed logins for the same email and IP get `429` with `Retry-After`. The counters live in Redis
- **Transactional Outbox**: Registration saves the user and a `user.created` event in one transaction. A relay publishes the event to Kafka, and a consumer sends a (simulated) welcome notification
- **Clean Architecture Structure**: Well-organized layers with clear boundaries
- **Value Objects**: Email, Password, and ID (UUID-validated) value objects with validation
- **Repository Pattern**: Abstract interfaces with concrete implementations
- **Unit of Work Pattern**: Transaction management across repositories
- **Centralized Exception Handling**: Domain-specific exceptions for better error management
- **Health Checks**: Separate liveness and readiness endpoints
- **Kubernetes Manifests**: Kustomize base for the API and workers, plus a local overlay with PostgreSQL and Kafka
- **Comprehensive Tests**: Unit tests using mocks and integration tests against real services
- **Development Tools**: Hot reload, test watch mode, and pre-commit hooks

Check the [FAQ](docs/FAQ.md) for the architecture and how each piece works.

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

CORS is disabled by default. To allow browser frontends, set `CORS_ALLOW_ORIGINS` to a JSON array of origins. A leading `*.` matches exactly one subdomain level, and invalid entries prevent startup:

```dotenv
CORS_ALLOW_ORIGINS='["http://localhost:3000","https://*.preview.example.com"]'
```

See the [FAQ](docs/FAQ.md#q-how-is-cors-configured) for the full policy.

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

The template uses [prek](https://prek.j178.dev/) hooks to check files, lint, format, and type check before each commit, and to validate commit messages ([Conventional Commits](https://www.conventionalcommits.org/)):

```sh
# Install the hooks (run once after cloning)
make pre-commit-install

# Run all hooks manually
make pre-commit-run

# Hooks run automatically on git commit
# To bypass them temporarily: git commit --no-verify
```

### Starting the Application

With Docker, one command starts the API, the outbox relay, the welcome consumer, Postgres, Kafka, Redis and Jaeger. The API applies the migrations on startup:

```sh
# Production image
make docker-up

# Development image with hot reload
make docker-up-dev
```

Then try the whole flow. Once `/health-check/ready` reports `healthy`, register a user and check that the relay published the event and the consumer handled it:

```sh
curl -s localhost:8080/health-check/ready
curl -s localhost:8080/api/v1/users -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada@example.com","password":"sample-pass"}'
docker compose logs outbox-relay welcome-consumer | grep -E "outbox_published|welcome_notification_sent"
```

Open [http://localhost:8080/docs](http://localhost:8080/docs) to see the OpenAPI docs, and [http://localhost:16686](http://localhost:16686) for the traces in Jaeger (set `OTEL_EXPORTER_OTLP_ENDPOINT` to export them elsewhere):

![](docs/openapi.png)

Stop everything with `make docker-down`.

Without Docker, run the [init.sql](scripts/pg/init.sql) in your local Postgres, set `DB_URL`, and start the API:

```sh
uv run alembic upgrade head && uv run fastapi dev --port 8080
```

Login throttling uses Redis at `REDIS_URL` (default `redis://localhost:6379/0`). Without it, logins still work, unthrottled.

The relay and the consumer also need a Kafka broker in `KAFKA_BOOTSTRAP_SERVERS`:

```sh
uv run python -m app.infra.workers.outbox_relay
uv run python -m app.infra.workers.welcome_consumer
```

### Kubernetes

[k8s/base](k8s/base) deploys the API and both workers. It expects your own PostgreSQL, Kafka, Redis, and an `app-secrets` Secret with `DB_URL` and `JWT_SECRET_KEY`. [k8s/local](k8s/local) adds throwaway PostgreSQL, Kafka, and Redis for a local cluster such as [kind](https://kind.sigs.k8s.io):

```sh
make docker-build
kind load docker-image python-template:production
kubectl apply -k k8s/local
kubectl -n python-clean-architecture wait --for=condition=Available deploy --all --timeout=5m
kubectl -n python-clean-architecture port-forward svc/api 8080:80
```

Then run the same `curl` commands, and read the worker logs with `kubectl -n python-clean-architecture logs deploy/outbox-relay`. For production, add an overlay that sets your image and gets the secret from your secret manager. If the API sits behind an ingress or load balancer, also set `FORWARDED_ALLOW_IPS` to its IPs or CIDR, so [login throttling](docs/FAQ.md#q-how-is-login-rate-limited) sees each client's real IP.

### Tests

Integration tests start throwaway Postgres and Kafka containers with Testcontainers (only Docker is needed), build the schema with the Alembic migrations, and fail if the migrations drift from the models. Set `TEST_DB_URL` to use an existing database instead. Its data is wiped, so never point it at a database you care about. `DB_URL` is ignored by the tests.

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

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
