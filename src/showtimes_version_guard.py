"""Protect one screening's accepted availability against stale imports."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def load_snapshot(path):
    """Validate a versioned availability update before opening the database."""
    data = json.loads(path.read_text(encoding="utf-8"))
    version, seats = data["version"], data["seats"]
    if type(version) is not int or not 1 <= version <= 2**63 - 1:
        raise ValueError("version must be a positive SQLite integer")
    if type(seats) is not int or not 0 <= seats <= 2**63 - 1:
        raise ValueError("seats must be a nonnegative SQLite integer")
    return version, seats


def apply_snapshot(database, version, seats):
    """Compare and replace the singleton snapshot under one write lock."""
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS snapshot (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                version INTEGER NOT NULL CHECK (version >= 1),
                seats INTEGER NOT NULL CHECK (seats >= 0)
            )
        """)
        current = connection.execute("SELECT version, seats FROM snapshot WHERE id = 1").fetchone()
        if current is not None:
            current_version, current_seats = current
            if version < current_version:
                raise ValueError(f"stale version {version}; accepted version is {current_version}")
            if version == current_version:
                if seats != current_seats:
                    raise ValueError(f"conflicting data for version {version}")
                return "unchanged"

        connection.execute("""
            INSERT INTO snapshot (id, version, seats) VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET version = excluded.version, seats = excluded.seats
        """, (version, seats))
        return "accepted"


def read_snapshot(database):
    """Read the persisted version and availability without creating a database."""
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        row = connection.execute("SELECT version, seats FROM snapshot WHERE id = 1").fetchone()
    if row is None:
        raise ValueError("database has no accepted snapshot")
    return dict(version=row[0], seats=row[1])


def main():
    """Import a snapshot or print the accepted state from an existing database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import", help="apply one JSON snapshot")
    importer.add_argument("snapshot", type=Path)
    commands.add_parser("show", help="read the current snapshot")
    args = parser.parse_args()
    try:
        if args.command == "import":
            version, seats = load_snapshot(args.snapshot)
            status = apply_snapshot(args.database, version, seats)
            result = dict(status=status, version=version, seats=seats)
        else:
            result = read_snapshot(args.database)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(result))
