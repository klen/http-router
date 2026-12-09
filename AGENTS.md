# AGENTS.md

Guidance for coding agents working in `http-router`.

## Repository overview

`http-router` is a small, dependency-free HTTP path router for Python 3.11+:
you register callables against path templates and resolve `(path, method, host)`
to a `RouteMatch` with the target and captured params. No framework, no request
object. Version lives in `pyproject.toml` (currently 10.1.0) and is bumped with
`bump-my-version`.

The package ships **two implementations of the same API**:

- pure Python in `http_router/*.py`;
- optional Cython acceleration built from `http_router/*.pxd` + the same `.py`
  files (`setup.py` skips extensions on non-CPython, when Cython is missing, or
  when `HTTP_ROUTER_NO_EXTENSIONS=1`).

Layout:

| Path | What it is |
|---|---|
| `http_router/router.py` | `Router`: registration, matching, mounting, hosts, method shortcuts |
| `http_router/routes.py` | `Route`, `RouteMatch`, `DynamicRoute`, `PrefixedRoute`, `Mount` |
| `http_router/utils.py` | `parse_path` — template parsing, `VAR_TYPES` (`str`, `int`, `float`, `path`, `uuid`, raw regex) |
| `http_router/exceptions.py` | `RouterError`, `NotFoundError`, `InvalidMethodError` |
| `http_router/types.py` | typing aliases |
| `http_router/*.pxd` | Cython declarations: the compiled ABI, must match the `.py` signatures |
| `tests/` | pytest suite: router, routes, mount, hosts, parse_path, features, parity, benchmark |
| `setup.py`, `MANIFEST.in` | build config for sdist/wheels (Cython extension) |
| `Makefile` | dev shortcuts and the release pipeline |
| `.github/workflows/` | `tests.yml` (3.11–3.15 + PyPy), `release.yml` (cibuildwheel → PyPI) |

Learning workspace, **local only**, excluded via `.git/info/exclude`:
`MISSION.md`, `NOTES.md`, `RESOURCES.md`, `lessons/`, `reference/`,
`learning-records/`, `assets/`. They describe a Python→Rust/PyO3 port and
teaching state; never commit them. Release/CI changes for that port are out of
scope until the core is tested.

## High-risk commands

Ask before running any of these:

- `make release`, `make minor`, `make patch`, `make major` — checks out `main`,
  merges `develop`, commits, tags, and **pushes to origin**. CI then builds
  wheels and publishes to PyPI. Also bumps the version in `pyproject.toml` and
  runs `uv lock`.
- `git push`, `git tag`, force-push, or committing on `main` — branches are
  `develop` for work and `main` for releases; never commit or push unless the
  user explicitly asks.
- `make clean` — deletes `build/`, `dist/`, `*.egg-info`, generated `.c`/`.so`/
  `.html`, and all `__pycache__`.
- `make compile` / `make cyt` — runs Cython and `build_ext --inplace`, leaving
  `.c`/`.html`/`.so` next to the sources; needs a working C toolchain.
- `make all` — `uv sync --all-extras` plus installing a pre-push pre-commit hook.
- `uv build`, `uv publish`, `bump-my-version` — produce/publish artifacts or
  rewrite the version.

## Safe validation

Fast, read-only:

```bash
git -C ~/projects/http-router status --short
git -C ~/projects/http-router diff
uv run python -c "import http_router; print(http_router.__file__)"
```

Lint / types / tests (what CI runs):

```bash
uv run ruff check http_router          # only the package is linted in CI
uv run mypy http_router                # config: packages = ["http_router"]
uv run pytest tests -q                 # 78 tests, ~1s, includes benchmark
```

Focused: `uv run pytest tests/test_router.py::test_name -xsv`.

Notes:

- `pytest` needs the `tests` extra (`pytest-benchmark`); do **not** pass
  `-p no:benchmark` — the `benchmark` fixture in `test_benchmark.py` errors.
- `make test` adds `--benchmark-autosave --benchmark-compare=<latest>` and
  requires a previous `.benchmarks/` run; plain `uv run pytest tests` is safer.
- `pre-commit run --all-files` runs ruff, mypy, uv-lock, tests and whitespace
  fixers — it **rewrites** files (trailing whitespace/EOF).
- Both implementations should stay green. `tests/test_parity.py` copies the
  `.py` files into a temp package and compares it with the imported build.
  To exercise the pure-Python fallback locally, build/install with
  `HTTP_ROUTER_NO_EXTENSIONS=1` or remove the in-place `.so`.

## Editing guidelines

- Keep the pure-Python and Cython builds in sync. `.pxd` files declare
  attributes/signatures used by the extension; change `.py` and `.pxd` together,
  then `make compile` and rerun tests. Changes to `router.py`/`routes.py` are
  **shadowed by the existing `.so`** until recompiled — a stale `.so` makes a
  correct edit look broken.
- Match the code style: line length 100, `from __future__ import annotations` in
  every module (ruff `isort.required-imports`), ruff `select = ["ALL"]` with
  `D`, `UP`, `ANN`, `CPY001`, `DJ`, `EM`, `RSE`, `SLF`, `S101`, `PLR2004`
  ignored. Black config exists but formatting is not enforced by CI.
- Preserve the public API exported from `http_router/__init__.py` (`Router`,
  `Route`, `DynamicRoute`, `Mount`, `PrefixedRoute`, exceptions) and error
  semantics (`NotFoundError` vs `InvalidMethodError`, `path_matched`).
- New behavior needs a test in `tests/`; bug fixes get a focused regression test.
  Fixtures (`router`, `trimmed_router`) live in `tests/conftest.py`.
- `CHANGELOG.md` is stale (last entry 9.0.0, package is 10.1.0); don't treat it
  as the source of truth. Update it only when the task is a release.
- Regenerate `uv.lock` with `uv lock` / `uv sync` / `uv add`; never hand-edit it.

## Files and directories to avoid

- Generated or local state: `.venv/`, `build/`, `dist/`, `.eggs/`, `.tox/`,
  `.mypy_cache/`, `.ruff_cache/`, `.pytest_cache/`, `.benchmarks/`,
  `__pycache__/`, `*.egg-info/`.
- Generated Cython output: `http_router/*.c`, `http_router/*.so`,
  `http_router/*.html` (gitignored).
- `uv.lock` — tool-managed.
- `.ignore/` (`corpus.txt`, `zoo.py`) — personal scratch; leave alone.
- Learning workspace files listed above — local only, never stage or commit.
- `.git/info/exclude` — why the teaching artifacts stay untracked; edit only if
  the user asks.
- Do not run `make clean` just to "tidy up": it removes the compiled extension
  the local test loop depends on.

## Repo-specific notes

- Branches: `develop` is the working branch; `main` receives releases. The
  release Makefile target expects a clean, in-sync `main`/`develop` pair.
- Commits are conventional (`feat:`, `fix:`, `refactor:`, `build(release):`) and
  pre-commit runs ruff, mypy, tests and `uv-lock`. Don't use `--no-verify`.
- CI matrix: CPython 3.11–3.15 and PyPy 3.12; mypy is skipped on PyPy. Local
  `.python-version` is 3.13.
- Wheels are built by `cibuildwheel`; the sdist sets `HTTP_ROUTER_NO_EXTENSIONS=1`.
- Routing semantics worth knowing before changing matcher code: exact paths
  shadow dynamic ones; trailing slashes are significant unless
  `trim_last_slash=True` (then stripped before matching); `hosts` are compared
  verbatim; mounted routers carry prefixes and propagate hosts; params are
  unquoted unless `unquote_params=False`; `Router.match` is LRU-cached (1024
  entries), so tests and benchmarks call `match.cache_clear()`.
- The Rust port (`rust/`, PyO3 + maturin) described in the local notes is not in
  the tree right now; do not add it unless the task explicitly asks.

## Good defaults for agents

1. Work on `develop`; check `git status` first and keep the diff inside this
   project.
2. Read `router.py` and the relevant test before changing matching behavior.
3. Make the smallest complete change; no new dependencies, options, or
   abstractions nobody asked for.
4. If you touched `router.py`/`routes.py`/`.pxd`, rebuild the extension and run
   both lint and tests; otherwise `uv run pytest tests -q` is enough.
5. Report the exact commands run and anything skipped (e.g. compiled build not
   rebuilt).
6. Never commit, push, tag, bump the version, or run release targets without
   explicit approval.
