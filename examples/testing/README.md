# Testing

A cookbook of testing techniques on one small app: signups are registered by a handler and by a
worker, and a job reminds the users who have not confirmed their email. Every technique is one
test function with a one-line docstring.

| File                       | What it holds                                                          |
|----------------------------|------------------------------------------------------------------------|
| `clients.py`               | `Database`, `Mailer`, `Queue` and `Signups` that depends on the first two |
| `main.py`                  | The handler `register` and `main()`, which uses the global `DI`        |
| `jobs/reminders.py`        | The `reminders` job, with defaults for its ordinary arguments           |
| `workers/signups.py`       | The `signups` worker registers the next signup                          |
| `tests/test_clients.py`    | Mocks and fakes on fresh `Dependencies()` and the `di` / `global_di` fixtures |
| `tests/test_entrypoints.py`| The job and the worker, called directly and through a container        |
| `tests/test_wiring.py`     | Each job and worker function resolves its dependencies                 |

## The techniques

| Technique | Test | When to use |
|-----------|------|-------------|
| `di.mock(client_class)`: an autospec mock, `return_value`, `await_args_list` | `test_mock_autospec` | The default: replace a client in a fresh container and check how it was called |
| The autospec follows the real class | `test_mock_follows_the_real_signatures` | A typo in a method name or a wrong call fails the test instead of passing silently |
| `deps.mock(client_class, Fake())` with a hand-written subclass | `test_mock_with_fake` | A fake with behavior (records, stores) is clearer than a configured mock; the other clients stay real |
| Fresh `Dependencies()` per startup reusing a fake | `test_fresh_containers_reuse_fake` | The test runs multiple container lifecycles and keeps one shared fake |
| The `global_di` fixture | `test_code_that_calls_global_di` | The code under test calls `DI.inject()` / `async with DI` itself |
| An async function called directly with `AsyncMock`s and parameters | `test_job_directly` | Unit-test the logic of a job; parameters are keyword arguments |
| A job through a container: `di.inject(reminders)` | `test_job_through_container` | Check the job with the clients wired as in production |
| A worker with a fake queue | `test_signup_registers_the_queued_email` | Test one delivery with no broker |
| `Dependencies().inject(handler)`, parametrized | `test_entrypoint_resolves` | One test in CI checks the wiring of every entrypoint, no infrastructure needed |
| The same `inject()` on a broken `__init__` | `test_wiring_catches_a_broken_init` | Shows what the wiring test catches: the error a real run would print |

## Run

```console
$ cd examples
$ uv run python -m testing.main
database: connected
mailer: connected
mailer: 'Welcome' to dave@example.com
database: disconnected
mailer: disconnected
registered user 4
$ uv run python -m testing.jobs.reminders
database: connected
mailer: connected
mailer: 'Please confirm your email' to bob@example.com
mailer: 'Please confirm your email' to carol@example.com
reminders: 2 users
database: disconnected
mailer: disconnected
$ uv run python -m testing.workers.signups
queue: connected
database: connected
mailer: connected
mailer: 'Welcome' to user1@example.com
signups: registered user1@example.com as user 4
queue: disconnected
database: disconnected
mailer: disconnected
```

## Test

```console
$ uv run pytest -q testing
```

## What to look at

- A Replacement is never connected: the tests that mock `Database` print no `database: connected`,
  and `test_mock_with_fake` connects the real `Database` next to the fake `Mailer`.
- Mocks are registered before `inject()` / `resolve()`; afterwards they would reach
  only part of the tree, so `mock()` raises instead.
- Importing `jobs/reminders.py` or `workers/signups.py` runs nothing: the functions are
  plain coroutines in a test, and `inject()` builds their trees without connecting them.
- Tests that touch the global `DI` go through `global_di`, so no resolved client leaks into the next test.
