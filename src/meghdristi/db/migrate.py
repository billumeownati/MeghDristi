"""Connect to Postgres (Neon) and apply the SQL migrations in order.

The connection string is a secret. It is read from the DATABASE_URL environment variable or a git-ignored `.env`
file in the repository root, and is never printed or logged. Use Neon's *direct* (non-pooled) connection string
for migrations and seeding.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from meghdristi.config import project_root

if TYPE_CHECKING:
    import psycopg

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
GRANTS_FILE = Path(__file__).parent / "grants.sql"
_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
_LOCK_KEY = 74_210_001  # arbitrary, only has to be the same for every migrate run


class MissingDatabaseUrl(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: str
    path: Path

    @property
    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8")

    @property
    def checksum(self) -> str:
        # Line endings are normalised: git may check files out with CRLF on Windows and LF elsewhere.
        return hashlib.sha256(self.sql.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def database_url() -> str:
    """DATABASE_URL from the environment, else from the repo's `.env`. Raises MissingDatabaseUrl if neither."""
    url = os.environ.get("DATABASE_URL")
    env_file = project_root() / ".env"
    if not url and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "DATABASE_URL":
                url = value.strip().strip("'\"")
                break
    if not url:
        raise MissingDatabaseUrl("DATABASE_URL is not set (environment variable or .env in the repository root)")
    return url


def connect() -> psycopg.Connection:
    import psycopg

    # prepare_threshold=None: no server-side prepared statements, so a pooled (pgbouncer) URL works as well.
    return psycopg.connect(database_url(), autocommit=False, prepare_threshold=None)


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Migrations sorted by version. Raises on a badly named file or a duplicate version."""
    found: list[Migration] = []
    for path in sorted(directory.glob("*.sql")):
        match = _NAME.match(path.name)
        if not match:
            raise ValueError(f"migration file name must look like 0001_name.sql: {path.name}")
        found.append(Migration(version=match.group(1), path=path))
    versions = [m.version for m in found]
    if len(set(versions)) != len(versions):
        raise ValueError(f"duplicate migration version in {directory}")
    return found


def applied(conn: psycopg.Connection) -> dict[str, str]:
    """version -> checksum for what is already in the database."""
    conn.execute(
        "create table if not exists schema_migrations ("
        " version text primary key, checksum text not null, applied_at timestamptz not null default now())"
    )
    conn.commit()
    return {v: c for v, c in conn.execute("select version, checksum from schema_migrations").fetchall()}


def migrate(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply every migration that has not run yet; each one in its own transaction. Returns the versions applied."""
    done = applied(conn)
    ran: list[str] = []
    for mig in migration_files(directory):
        if mig.version in done:
            if done[mig.version] != mig.checksum:
                raise RuntimeError(f"migration {mig.version} was changed after it was applied; add a new migration")
            continue
        conn.execute("select pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
        conn.execute(mig.sql)  # type: ignore[arg-type]
        conn.execute("insert into schema_migrations (version, checksum) values (%s, %s)", (mig.version, mig.checksum))
        conn.commit()
        ran.append(mig.version)
    return ran


def apply_grants(conn: psycopg.Connection) -> None:
    conn.execute(GRANTS_FILE.read_text(encoding="utf-8"))  # type: ignore[arg-type]
    conn.commit()


def status(conn: psycopg.Connection) -> dict[str, object]:
    """Migrations applied or pending, and the row count of every table (no values, nothing secret)."""
    done = applied(conn)
    files = migration_files()
    tables = [
        r[0]
        for r in conn.execute(
            "select table_name from information_schema.tables where table_schema = 'public' "
            "and table_type = 'BASE TABLE' and table_name not in ('spatial_ref_sys') order by 1"
        ).fetchall()
    ]
    counts = {t: conn.execute(f'select count(*) from "{t}"').fetchone()[0] for t in tables}  # type: ignore[index]
    return {
        "applied": sorted(done),
        "pending": [m.version for m in files if m.version not in done],
        "rows": counts,
    }
