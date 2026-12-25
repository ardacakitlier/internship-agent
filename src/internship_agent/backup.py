"""One file with everything in `private/` that cannot be made again, and the way back.

The keys in `.env` and the sign-in to Gmail are left out, because whoever finds a lost backup could
use them. Restoring only
fills an empty place, so it can never replace newer data. The database names versions of the CV, and
both ways only succeed when the file of each one is there.
"""

import json
import sqlite3
import tempfile
import zipfile
import zlib
from collections.abc import Sequence
from contextlib import closing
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
# The timetable is downloaded again, a backup does not hold the ones before it, and `run` belongs to
# the programs that run now. `gmail` holds a key.
_LEFT_OUT = {"transit", _BACKUPS, "run", "gmail"}
_UNREADABLE = (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, OSError)
_TRIES = 3


class BackupError(Exception):
    """Nothing was written or changed. The message is safe to show."""


class _Incomplete(Exception):
    """These files are named, but they are gone or empty."""

    def __init__(self, files: Sequence[str]) -> None:
        super().__init__(", ".join(files))


@dataclass(frozen=True)
class Backup:
    path: Path
    made_at: datetime
    files: int
    missing: tuple[str, ...] = ()  # versions of the CV without their file, when that is allowed


def write_backup(
    settings: Settings, target: Path | None, now: datetime, allow_missing: bool = False
) -> Backup:
    """`target` is a folder or a new .zip file. Without one: `private/backups`."""
    path = _new_file(target or settings.private / _BACKUPS, now)
    # A version of the CV can be deleted after the database was copied, and before its file is. Then
    # a new copy of the database no longer names it. What is still missing at the end is lost.
    for tries_left in reversed(range(_TRIES)):
        try:
            return _save(settings, path, now, allow_missing and not tries_left)
        except _Incomplete as error:
            problem = error
    raise BackupError(_missing_text(problem))


def _save(settings: Settings, path: Path, now: datetime, allow_missing: bool) -> Backup:
    private, database = settings.private, settings.database
    # The database first, because it names files. What is added in between is then one too many.
    copy = _copy_database(database) if database.exists() else None
    files = [
        file for file in sorted(private.rglob("*")) if file.is_file() and _is_kept(file, settings)
    ]
    count = len(files) + (copy is not None)
    if not count:
        raise BackupError(f"{private}: yedeklenecek bir şey yok / there is nothing to back up")
    path.parent.mkdir(parents=True, exist_ok=True)
    # In a folder of its own until it is complete, so that half a backup never looks like one.
    with tempfile.TemporaryDirectory(dir=path.parent, prefix="private.saving-") as folder:
        partial, named = Path(folder) / path.name, Path(folder) / database.name
        partial.touch(mode=0o600)
        with zipfile.ZipFile(
            partial, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False
        ) as archive:
            about = {"format": _FORMAT, "made_at": now.isoformat(), "files": count}
            archive.writestr(_MANIFEST, json.dumps(about | {"program": __version__}))
            if copy is not None:
                archive.writestr(f"{_FOLDER}/{database.name}", copy)
            for file in files:
                try:
                    archive.write(file, f"{_FOLDER}/{file.relative_to(private).as_posix()}")
                except FileNotFoundError as error:
                    raise _Incomplete([file.name]) from error
            saved = {entry.filename for entry in archive.infolist() if entry.file_size}
        missing: list[str] = []
        if copy is not None:
            named.write_bytes(copy)
            cvs = f"{_FOLDER}/{settings.cvs.relative_to(private).as_posix()}"
            missing = [name for name in _cv_files(named) if f"{cvs}/{name}" not in saved]
        if missing and not allow_missing:
            raise _Incomplete(missing)
        partial.rename(path)
    return Backup(path, now, count, tuple(missing))


def restore_backup(settings: Settings, path: Path, allow_missing: bool = False) -> Backup:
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
        missing: list[str] = []
        if (database := folder / settings.database.name).exists():
            try:
                _prepare_database(database)
                names = _cv_files(database)
            except sqlite3.Error as error:
                raise _not_usable(path, error) from error
            cvs = folder / settings.cvs.relative_to(private)
            missing = [name for name in names if not _has_content(cvs / name)]
        if missing and not allow_missing:
            raise BackupError(f"{path}\n{_missing_text(_Incomplete(missing))}")
        private.mkdir(exist_ok=True)
        owner_only(private)
        # The profile last. The agent does not start without it, so half a restore is never used.
        for entry in sorted(folder.iterdir(), key=lambda entry: entry.name == "profile.yaml"):
            entry.rename(private / entry.name)
    return Backup(path, made_at, len(files), tuple(missing))


def _missing_text(problem: _Incomplete) -> str:
    return (
        f"{problem}: kaydı var ama dosyası yok ya da boş. Hiçbir şey yazılmadı. "
        "Bunlar olmadan devam etmek için komuta --allow-missing ekle.\n"
        f"{problem}: in the records, but the file is missing or empty. Nothing was written. "
        "Add --allow-missing to the command to go on without."
    )


def _has_content(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _cv_files(database: Path) -> list[str]:
    with closing(sqlite3.connect(database)) as copy:
        if not copy.execute("SELECT 1 FROM sqlite_master WHERE name = 'cvs'").fetchone():
            return []  # from before version 7
        return [name for (name,) in copy.execute("SELECT file FROM cvs ORDER BY id")]


def _is_kept(path: Path, settings: Settings) -> bool:
    """The database is copied in its own way. Next to it are its journal and older versions.

    A copy of `.env`, or a link to it, would bring the keys in after all.
    """
    inside = path.relative_to(settings.private)
    is_database = inside.name.startswith(settings.database.name)
    has_keys = path.resolve().name.startswith(".env")
    return not (inside.parts[0] in _LEFT_OUT or is_database or has_keys)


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
        count = manifest["files"] if is_known else 0
    except (KeyError, TypeError, ValueError) as error:
        raise zipfile.BadZipFile("not made by this program") from error
    if not is_known:
        raise zipfile.BadZipFile("made by a newer version")
    entries = [entry for entry in archive.infolist() if not entry.is_dir()]
    files = [(file, _place(file.filename)) for file in entries if file.filename != _MANIFEST]
    if len(files) != count:
        raise zipfile.BadZipFile("a file is missing in it")
    return made_at, files


def _place(name: str) -> str:
    """Only inside `private/`, whatever the file says."""
    folder, *inside = PurePosixPath(name).parts or ("",)
    is_inside = folder == _FOLDER and inside and ".." not in inside and inside[0] not in _LEFT_OUT
    if not is_inside or any(sign in name for sign in "\\:"):
        raise zipfile.BadZipFile("a file in it belongs to another place")
    return "/".join(inside)


def _not_usable(path: Path, reason: Exception) -> BackupError:
    return BackupError(f"{path}: bu yedek kullanılamıyor / this backup cannot be used ({reason})")


def _prepare_database(path: Path) -> None:
    with closing(sqlite3.connect(path)) as database:
        _check(database)
        if database.execute("PRAGMA user_version").fetchone()[0] > SCHEMA_VERSION:
            raise sqlite3.DatabaseError("made by a newer version")
    with closing(Store(path)) as store:
        store.continue_from_backup()
