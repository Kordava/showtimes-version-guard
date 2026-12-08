# Showtimes Version Guard

A cinema administrator can import availability for one screening and keep the latest accepted snapshot. The synthetic version 3 sets 90 seats. A delayed version 2 with 70 seats leaves the saved version and seats intact.

[Run and verify the demo](#run-and-verify-the-demo)

## Run and verify the demo

Verified on Linux with CPython 3.12.3, pip 24.0, and setuptools 80.9.0. The build interpreter needs setuptools 68 or newer. The installed command uses only the Python standard library.

Open Bash in the checkout root and install a wheel into a temporary environment. The commands below run the installed CLI from outside the checkout.

```bash
PROJECT="$(pwd)"
RUN_DIR="$(mktemp -d)"
python3.12 -m pip wheel --no-build-isolation --no-deps --wheel-dir "$RUN_DIR" .
python3.12 -m venv "$RUN_DIR/venv"
. "$RUN_DIR/venv/bin/activate"
python -m pip install --no-index --no-deps "$RUN_DIR"/*.whl
cd "$RUN_DIR"
```

```bash
showtimes-version-guard seats.sqlite3 import "$PROJECT/examples/v1.json"
showtimes-version-guard seats.sqlite3 import "$PROJECT/examples/v3.json"
if showtimes-version-guard seats.sqlite3 import "$PROJECT/examples/v2.json"; then exit 1; else test "$?" -eq 2; fi
showtimes-version-guard seats.sqlite3 import "$PROJECT/examples/v3.json" > repeat.json
if showtimes-version-guard seats.sqlite3 import "$PROJECT/examples/v3-conflict.json"; then exit 1; else test "$?" -eq 2; fi
showtimes-version-guard seats.sqlite3 show > state.json
python -c 'import json; assert json.load(open("repeat.json"))["status"] == "unchanged"; state=json.load(open("state.json")); assert state == {"version":3,"seats":90}; print(state)'
```

Use one SQLite database per screening. Input JSON contains a positive integer version and nonnegative integer seats. Both v1 and v3 have 90 seats; the v3 import still advances the version. An exact repeated snapshot returns `unchanged`. A stale version or a repeated version with different seats exits with status 2.

## Engineering decision

A delay between reading the accepted version and acquiring a write lock can let concurrent imports overwrite a newer snapshot. Begin the SQLite write transaction before comparing versions. Update both values together, including a newer import that leaves the seat count unchanged.

See the [implementation](src/showtimes_version_guard.py) and the [regression tests](tests/test_cli.py).

## Run the tests

Run the full suite from the same temporary directory with its environment active.

```bash
python -m unittest discover -s "$PROJECT/tests" -v
```
