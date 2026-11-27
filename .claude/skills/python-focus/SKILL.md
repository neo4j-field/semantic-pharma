---
name: python-focus
description: Python coding guidelines covering style, idioms, stdlib usage, exception handling, and type hints. Use when writing or modifying Python code.
---

# Python Focus

For general coding discipline (simplicity, surgical changes, root causes), use the `focus` skill.

## 1. PEP 8 Style
Naming: `snake_case` functions/vars/modules, `PascalCase` classes, `UPPER_SNAKE_CASE` constants, `_name` for internal.

Formatting: 4-space indent, 88-char max line, two blank lines between top-level defs, imports ordered stdlib → third-party → local.

Expressions: `is`/`is not` for `None`, `not x` not `x == False`, no mutable default args.

Type hints: Add to all public signatures. Use `X | None`, `list[X]`, `dict[K, V]` (Python 3.9+).

## 2. Stdlib First, Pydantic Only When Needed

| Need | Use |
|---|---|
| Group related values | `@dataclass` |
| Named tuple of scalars | `typing.NamedTuple` |
| Parse/emit JSON | `json` |
| Parse TOML config | `tomllib` (3.11+) |
| Read env vars | `os.environ` + `@dataclass` |
| CLI arguments | `argparse` |
| Filesystem paths | `pathlib.Path` |
| Enumerations | `enum.Enum` / `enum.StrEnum` |
| Iterator utilities | `itertools` |
| Higher-order functions | `functools` |
| Context manager helpers | `contextlib` |

Use Pydantic only when untrusted data crosses a trust boundary and you need runtime validation, coercion, or schema generation (HTTP request bodies, webhook payloads, OpenAPI generation, FastAPI handlers).

## 3. Exception Handling
- Catch the narrowest exception type (`ValueError`, `KeyError`), not `Exception` or bare `except:`.
- Never `pass` silently — log it or document why.
- Use `raise NewError("msg") from original` to preserve the chain.
- Use `finally` only for cleanup; prefer a context manager when one exists.

## 4. Python Idioms
- List/dict/set comprehensions for simple transforms; `for` loop when logic is complex.
- Generator expressions when result is consumed once.
- `any()`/`all()` over building a list just to check a condition.
- f-strings for formatting. `enumerate` over manual index tracking. `zip` for parallel iteration.
- Walrus operator `:=` to assign and test in one expression (e.g., `while chunk := f.read(8192)`).
- `match/case` (3.10+) for structural pattern matching over `isinstance` chains.

## 5. Context Managers
Always use `with` for files, locks, DB connections, HTTP sessions — never call `.close()` manually.

Use `contextlib.suppress(ExcType)` instead of a bare `try/except/pass`.
Use `@contextlib.contextmanager` to build lightweight context managers without a full class.

## 6. Async (asyncio)
- Use `async def` / `await` for I/O-bound work. Never call blocking I/O inside a coroutine without `asyncio.to_thread`.
- Prefer `asyncio.TaskGroup` (3.11+) over `asyncio.gather` for structured concurrency.
- Use `asyncio.run()` as the single entry point — don't call `loop.run_until_complete()` directly.
- Use `async with` for async context managers, `async for` for async iterables.
