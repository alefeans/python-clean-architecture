# Project guidance

This is an educational Clean Architecture template. Write examples that readers
can understand, run, and safely adapt to a production service.

## Design examples

- Keep simple use cases simple. Add complexity when it teaches a concrete
  production concern, such as atomic writes or recovery after a failed publish.
- Keep business rules and use cases in `app/core` free of framework dependencies.
  Define narrow ports there. Implement them and wire dependencies in `app/infra`.
  Apply the same boundaries to HTTP handlers, consumers, and background jobs.
- Simplify deployment and scale where useful. Preserve correctness, security,
  and failure handling. Document important trade-offs and guarantees in
  [the architecture FAQ](docs/FAQ.md).
- Keep [README examples](README.md) runnable. When changing a public contract,
  update the example and its tests together.

## Verify changes

- Reproduce bugs through the affected entry point first. Add a regression test.
- Unit-test use cases without external services. Test database and messaging
  behavior against real services using the existing integration fixtures.
  Only set `TEST_DB_URL` to a disposable database. Tests erase its data.
- Follow [CI](.github/workflows/ci.yml) for checks. Investigate failures and
  flaky tests. Do not weaken checks to make them pass.

## Commands

- `make deps` installs dependencies. `make help` lists every target.
- `make pre-commit-run` runs the lint, format, and type checks that CI runs.
- `make unit-tests` needs no services. `make all-tests` also needs Docker for
  the integration tests. CI also requires 95% coverage (`make coverage`).
- `make docker-up` runs the API, outbox relay, and welcome consumer.
- `uv run alembic revision --autogenerate -m "<change>"` creates a migration.
  Review it before committing.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org).

## Working conventions

- Lead with the outcome. Be concise and precise. Use plain hyphens instead of
  em dashes.
- Don't write comments that explain business logic. Make the code clear
  enough through names and structure that it needs none.
- Prefer maintainable solutions over shortcuts. For one-off tasks, start with
  the simplest direct path.
- Never add an agent as a commit co-author or hand-edit generated files or changelogs.
- Keep this file useful across tasks. Link to authoritative sources and prune
  stale guidance instead of accumulating task-specific instructions.
