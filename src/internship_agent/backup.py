"""One file with everything in `private/` that cannot be made again, and the way back.

The keys in `.env` are left out, because whoever finds a lost backup could use them. Restoring only
fills an empty place, so it can never replace newer data.
"""

import json
import sqlite3
import tempfile
import zipfile
import zlib
from contextlib import closing, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from . import __version__
from .private_files import owner_only
from .settings import Settings
from .store import SCHEMA_VERSION, Store

_FORMAT = 1
_MANIFEST = "internos-backup.json"
_FOLDER = "private"
_BACKUPS = "backups"
# The timetable is downloaded again, and a backup does not hold the ones before it.
_LEFT_OUT = {"transit", _BACKUPS}
_UNREADABLE = (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, OSError)


class BackupError(Exception):
    """Nothing was written or changed. The message is safe to show."""


@dataclass(frozen=True)
class Backup:
    path: Path
    made_at: datetime
    files: int


def write_backup(settings: Settings, target: Path | None, now: datetime) -> Backup:
    """`target` is a folder or a new .zip file. Without one: `private/backups`."""
    private, database = settings.private, settings.database
    files = [
        path for path in sorted(private.rglob("*")) if path.is_file() and _is_kept(path, settings)
    ]
    if not files and not database.exists():
        raise BackupError(f"{private}: yedeklenecek bir şey yok / there is nothing to back up")
    path = _new_file(target or private / _BACKUPS, now)
    # Under another name until it is complete, so that half a backup never looks like one.
    partial = path.with_name(f"{path.name}.part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial.touch()
        owner_only(partial)
        with zipfile.ZipFile(
            partial, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False
        ) as archive:
            manifest = {"format": _FORMAT, "made_at": now.isoformat(), "program": __version__}
            archive.writestr(_MANIFEST, json.dumps(manifest))
            if database.exists():
                archive.writestr(f"{_FOLDER}/{database.name}", _copy_database(database))
            for file in files:
                archive.write(file, f"{_FOLDER}/{file.relative_to(private).as_posix()}")
        partial.rename(path)
    finally:
        with suppress(OSError):
            partial.unlink()
    return Backup(path, now, len(files) + database.exists())


def restore_backup(settings: Settings, path: Path, now: datetime) -> Backup:
    """Checks the whole file first. A backup from an older version is brought up to date."""
    private = settings.private
    if not path.is_file():
        raise BackupError(f"{path} yok / not found")
    if private.is_dir() and any(entry.name not in _LEFT_OUT for entry in private.iterdir()):
        raise BackupError(
            f"{private} boş değil. Klasörün adını private-old yapıp yeniden dene. "
            "Hiçbir şey değişmedi.\n"
            f"{private} is not empty. Rename the folder to private-old and try again. "
            "Nothing was changed."
        )
    settings.home.mkdir(parents=True, exist_ok=True)
    # Next to its place, because only then moving it there cannot stop halfway through a file. Git
    # ignores the name, as it does `private-old`.
    with tempfile.TemporaryDirectory(
        dir=settings.home, prefix="private.restoring-", ignore_cleanup_errors=True
    ) as name:
        folder = Path(name)
        try:
            with zipfile.ZipFile(path) as archive:
                made_at, files = _contents(archive)
                for file, inside in files:
                    place = folder / inside
                    place.parent.mkdir(parents=True, exist_ok=True)
                    place.write_bytes(archive.read(file))  # fails when the content is damaged
        except _UNREADABLE as error:
            raise _not_usable(path, error) from error
        if (database := folder / settings.database.name).exists():
            try:
                _prepare_database(database, now)
            except sqlite3.Error as error:
                raise _not_usable(path, error) from error
        private.mkdir(exist_ok=True)
        owner_only(private)
        for entry in folder.iterdir():
            entry.rename(private / entry.name)
    return Backup(path, made_at, len(files))


def _is_kept(path: Path, settings: Settings) -> bool:
    """The database is copied in its own way. Next to it are its journal and older versions."""
    inside = path.relative_to(settings.private)
    return inside.parts[0] not in _LEFT_OUT and not inside.name.startswith(settings.database.name)


def _new_file(target: Path, now: datetime) -> Path:
    is_file = target.suffix.lower() == ".zip" and not target.is_dir()
    path = target if is_file else target / f"internos-{now.astimezone():%Y-%m-%d-%H%M%S}.zip"
    if path.exists():
        raise BackupError(f"{path} zaten var / already exists")
    return path


def _copy_database(path: Path) -> bytes:
    """As it is at one moment, also while `start` writes to it."""
    try:
        # Not read-only: after a crash, SQLite first has to put the file in order.
        uri = f"{path.resolve().as_uri()}?mode=rw"
        with (
            closing(sqlite3.connect(uri, uri=True)) as source,
            closing(sqlite3.connect(":memory:")) as copy,
        ):
            source.backup(copy)
            _check(copy)
            return copy.serialize()
    except sqlite3.Error as error:
        raise BackupError(f"{path}: hasarlı / is damaged ({error})") from error


def _check(database: sqlite3.Connection) -> None:
    result = database.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise sqlite3.DatabaseError("integrity check failed")


def _contents(archive: zipfile.ZipFile) -> tuple[datetime, list[tuple[zipfile.ZipInfo, str]]]:
    """When it was made, and each file with its place in `private/`."""
    try:
        manifest = json.loads(archive.read(_MANIFEST))
        made_at = datetime.fromisoformat(manifest["made_at"]).astimezone(UTC)
        is_known = manifest["format"] == _FORMAT
    except (KeyError, TypeError, ValueError) as error:
        raise zipfile.BadZipFile("not made by this program") from error
    if not is_known:
        raise zipfile.BadZipFile("made by a newer version")
    files = [file for file in archive.infolist() if not file.is_dir()]
    return made_at, [(file, _place(file.filename)) for file in files if file.filename != _MANIFEST]


def _place(name: str) -> str:
    """Only inside `private/`, whatever the file says."""
    folder, *inside = PurePosixPath(name).parts or ("",)
    is_inside = folder == _FOLDER and inside and ".." not in inside and inside[0] not in _LEFT_OUT
    if not is_inside or any(sign in name for sign in "\\:"):
        raise zipfile.BadZipFile("a file in it belongs to another place")
    return "/".join(inside)


def _not_usable(path: Path, reason: Exception) -> BackupError:
    return BackupError(f"{path}: bu yedek kullanılamıyor / this backup cannot be used ({reason})")


def _prepare_database(path: Path, now: datetime) -> None:
    with closing(sqlite3.connect(path)) as database:
        _check(database)
        if database.execute("PRAGMA user_version").fetchone()[0] > SCHEMA_VERSION:
            raise sqlite3.DatabaseError("made by a newer version")
    with closing(Store(path)) as store:
        store.continue_from_backup(now)
