from dataclasses import dataclass
from pathlib import Path
import sqlite3

from app.domain.storage import workspace_database


class SettingsConflict(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    appearance: str
    open_browser: bool
    revision: int

    @property
    def etag(self):
        return f'"settings-{self.revision}"'


def read(db: sqlite3.Connection):
    row = db.execute("SELECT appearance, open_browser, revision FROM application_settings WHERE id = 1").fetchone()
    if row is None:
        raise sqlite3.DatabaseError("Settings record missing")
    return Settings(row["appearance"], bool(row["open_browser"]), row["revision"])


def get_settings(directory: Path):
    with workspace_database(directory) as db:
        return read(db)


def save_settings(directory: Path, appearance: str, open_browser: bool, expected_etag: str):
    with workspace_database(directory, write=True) as db:
        current = read(db)
        if current.etag != expected_etag:
            raise SettingsConflict
        db.execute("""
            UPDATE application_settings SET appearance = ?, open_browser = ?, revision = revision + 1 WHERE id = 1
        """, (appearance, open_browser))
        return read(db)
