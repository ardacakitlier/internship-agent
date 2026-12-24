"""A backup holds everything, says nothing about the keys, and never replaces newer data."""

import io
import json
import os
import sqlite3
import stat
import subprocess
import sys
import zipfile
from contextlib import closing, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from internship_agent import backup, cli
from internship_agent.backup import BackupError, restore_backup, write_backup
from internship_agent.dashboard.demo import build_demo
from internship_agent.models import Letter
from internship_agent.settings import Settings, demo_settings
from internship_agent.store import SCHEMA_VERSION, Store
from tests_support import NOW, WITHOUT_VERSION_7, content

MANIFEST = "internos-backup.json"


@pytest.fixture
def new_home(tmp_path: Path) -> Settings:
    """Another computer, where nothing was set up yet."""
    return demo_settings(tmp_path / "new")


@pytest.fixture
def old_home(tmp_path: Path, make_job) -> Settings:
    settings = demo_settings(tmp_path / "old")
    settings.private.mkdir(parents=True)
    (settings.home / ".env").write_text("TELEGRAM_BOT_TOKEN=SECRET", encoding="utf-8")
    (settings.private / "profile.yaml").write_text("name: Ada", encoding="utf-8")
    with closing(Store(settings.database)) as store:
        store.add_job(make_job())
        store.set_status(1, "offered")
    return settings


def rows(path: Path) -> dict[str, list[dict]]:
    with closing(sqlite3.connect(path)) as db:
        return content(db)


def zip_with(path: Path, files: dict[str, bytes], **manifest: object) -> Path:
    about = {
        "format": 1,
        "made_at": NOW.isoformat(),
        "program": "0",
        "files": len(files),
    } | manifest
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(MANIFEST, json.dumps(about))
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def test_everything_comes_back(tmp_path: Path, new_home: Settings) -> None:
    old = build_demo(tmp_path / "demo", NOW)
    for left_out in ("backups/older.zip", "transit/warsaw.zip", "agent.db.v5.bak"):
        path = old.private / left_out
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"left out")

    made = write_backup(old, None, NOW)
    back = restore_backup(new_home, made.path, NOW)

    assert made.path.parent == old.private / "backups"
    assert (back.made_at, back.files) == (NOW, made.files)
    before, after = rows(old.database), rows(new_home.database)
    changed = {table for table in before if before[table] != after[table]}
    assert changed <= {"meta", "sqlite_sequence", "drafts"}
    for number, draft in enumerate(before["drafts"]):
        assert after["drafts"][number] | {"content_hash": ""} == draft | {"content_hash": ""}
    names = {path.relative_to(old.private).as_posix() for path in old.private.rglob("*.*")}
    kept = {name for name in names if not name.startswith(("backups/", "transit/", "agent.db."))}
    assert len(kept) > 5 and "cv.pdf" in kept
    found = {
        path.relative_to(new_home.private).as_posix() for path in new_home.private.rglob("*.*")
    }
    assert found == kept
    for name in kept - {"agent.db"}:
        assert (new_home.private / name).read_bytes() == (old.private / name).read_bytes()


def test_the_keys_stay_out(old_home: Settings) -> None:
    made = write_backup(old_home, None, NOW)
    with zipfile.ZipFile(made.path) as archive:
        assert archive.namelist() == [MANIFEST, "private/agent.db", "private/profile.yaml"]
        assert not any(b"SECRET" in archive.read(name) for name in archive.namelist())


def test_copies_of_the_keys_stay_out_too(old_home: Settings) -> None:
    (old_home.private / ".env.bak").write_text("SECRET", encoding="utf-8")
    with suppress(OSError):  # Windows does not let everybody make links.
        (old_home.private / "link").symlink_to(old_home.home / ".env")
    with zipfile.ZipFile(write_backup(old_home, None, NOW).path) as archive:
        assert archive.namelist() == [MANIFEST, "private/agent.db", "private/profile.yaml"]


def test_a_cv_that_is_made_during_the_backup_is_complete(old_home: Settings, monkeypatch) -> None:
    """The database names the files, so what it knows has to be in the backup."""
    copy = backup._copy_database

    def copy_and_go_on(path: Path) -> bytes:
        with closing(Store(path)) as store:
            store.add_cv("studio", "key", None, 1, lambda number: save(f"{number}.pdf"))
        return copy(path)

    def save(name: str) -> str:
        (old_home.private / name).write_bytes(b"%PDF")
        return name

    monkeypatch.setattr(backup, "_copy_database", copy_and_go_on)
    with zipfile.ZipFile(write_backup(old_home, None, NOW).path) as archive:
        assert "private/1.pdf" in archive.namelist()


def test_a_file_with_the_temporary_name_is_left_alone(old_home: Settings, tmp_path: Path) -> None:
    other = tmp_path / "mine.zip.part"
    other.write_text("something else", encoding="utf-8")
    write_backup(old_home, tmp_path / "mine.zip", NOW)
    assert other.read_text(encoding="utf-8") == "something else"
    assert [path.name for path in tmp_path.glob("*.part")] == ["mine.zip.part"]


def test_an_interrupted_restore_is_not_taken_for_a_complete_one(
    old_home: Settings, new_home: Settings, monkeypatch
) -> None:
    """Without a profile, no command works. When there is one, everything else is there too."""
    (old_home.private / "zoo.txt").touch()
    (old_home.private / "cvs").mkdir()
    (old_home.private / "cvs" / "1.pdf").write_bytes(b"%PDF")
    made = write_backup(old_home, None, NOW)
    rename, moved = Path.rename, []

    def record(path: Path, target: Path) -> Path:
        moved.append(path.name)
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", record)
    restore_backup(new_home, made.path, NOW)
    assert sorted(moved) == ["agent.db", "cvs", "profile.yaml", "zoo.txt"]
    assert moved[-1] == "profile.yaml"


def test_a_backup_while_the_program_writes(old_home: Settings, new_home: Settings) -> None:
    with closing(sqlite3.connect(old_home.database)) as other:
        other.execute("BEGIN IMMEDIATE")
        other.execute("UPDATE jobs SET status = 'applied'")
        made = write_backup(old_home, None, NOW)
        other.commit()
    restore_backup(new_home, made.path, NOW)
    assert [job["status"] for job in rows(new_home.database)["jobs"]] == ["offered"]


def test_a_backup_replaces_nothing(old_home: Settings, tmp_path: Path) -> None:
    folder = tmp_path / "usb stick"
    named = write_backup(old_home, folder / "mine.zip", NOW).path
    dated = write_backup(old_home, folder, NOW).path
    assert sorted(folder.iterdir()) == sorted([named, dated])
    before = named.read_bytes()
    for target in (named, folder):
        with pytest.raises(BackupError, match="already exists"):
            write_backup(old_home, target, NOW)
    assert named.read_bytes() == before


def test_a_restore_replaces_nothing(old_home: Settings) -> None:
    made = write_backup(old_home, None, NOW)
    before = old_home.database.read_bytes()
    with pytest.raises(BackupError, match="is not empty"):
        restore_backup(old_home, made.path, NOW)
    assert old_home.database.read_bytes() == before


def test_only_a_timetable_and_backups_are_no_obstacle(old_home, new_home: Settings) -> None:
    for name in ("transit", "backups"):
        (new_home.private / name).mkdir(parents=True)
    made = write_backup(old_home, new_home.private / "backups", NOW)
    restore_backup(new_home, made.path, NOW)
    assert new_home.database.exists() and made.path.exists()


def test_a_damaged_database_is_not_backed_up(old_home: Settings) -> None:
    data = bytearray(old_home.database.read_bytes())
    data[4096 * 2 :] = b"x" * (len(data) - 4096 * 2)
    old_home.database.write_bytes(data)
    with pytest.raises(BackupError, match="is damaged"):
        write_backup(old_home, None, NOW)
    assert not (old_home.private / "backups").exists(), "no half backup"


def test_git_ignores_what_a_restore_leaves_behind() -> None:
    root = Path(__file__).parents[1]
    names = [
        "private-old/a",
        "private.restoring-x/a",
        "private/a",
        "internos-2026.zip",
        "data/.env",
    ]
    done = subprocess.run(
        ["git", "check-ignore", "--no-index", *names], cwd=root, capture_output=True, text=True
    )
    if done.returncode == 128:
        pytest.skip("not a git repository")
    assert done.stdout.split() == names


def test_nothing_to_back_up(new_home: Settings) -> None:
    with pytest.raises(BackupError, match="nothing to back up"):
        write_backup(new_home, None, NOW)
    assert not new_home.home.exists()


@pytest.mark.parametrize(
    "name",
    [
        "../outside.txt", "private/../../outside.txt", "/outside.txt", "outside.txt", "private",
        "private/..\\..\\outside.txt", "C:/outside.txt", "private/C:/outside.txt",
        "private/backups/older.zip",
    ],
)  # fmt: skip
def test_a_file_from_elsewhere_is_refused(tmp_path: Path, new_home: Settings, name: str) -> None:
    path = zip_with(tmp_path / "b.zip", {"private/profile.yaml": b"name: Ada", name: b"x"})
    with pytest.raises(BackupError, match="another place"):
        restore_backup(new_home, path, NOW)
    assert list(new_home.home.iterdir()) == []
    assert not list(tmp_path.rglob("outside.txt"))


def test_an_unusable_file_changes_nothing(tmp_path: Path, old_home, new_home: Settings) -> None:
    good = write_backup(old_home, None, NOW).path.read_bytes()
    with zipfile.ZipFile(tmp_path / "foreign.zip", "w") as archive:
        archive.writestr("private/profile.yaml", "name: Ada")
    newer = tmp_path / "newer.db"
    with closing(Store(newer)) as store:
        store._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    (tmp_path / "text.zip").write_text("not a zip file", encoding="utf-8")
    (tmp_path / "cut.zip").write_bytes(good[: len(good) // 2])
    middle = good.index(b"agent.db") + 200
    (tmp_path / "bad.zip").write_bytes(good[:middle] + b"damaged" + good[middle + 7 :])
    zip_with(tmp_path / "db.zip", {"private/agent.db": b"not a database" * 99})
    zip_with(tmp_path / "newer-db.zip", {"private/agent.db": newer.read_bytes()})
    zip_with(tmp_path / "newer.zip", {"private/profile.yaml": b""}, format=2)
    with (
        zipfile.ZipFile(tmp_path / "less.zip", "w") as less,
        zipfile.ZipFile(io.BytesIO(good)) as archive,
    ):
        for name in set(archive.namelist()) - {"private/agent.db"}:
            less.writestr(name, archive.read(name))
    zip_with(tmp_path / "undated.zip", {"private/profile.yaml": b""}, made_at=None)
    for name in (
        "foreign",
        "text",
        "cut",
        "bad",
        "less",
        "db",
        "newer-db",
        "newer",
        "undated",
        "missing",
    ):
        with pytest.raises(BackupError):
            restore_backup(new_home, tmp_path / f"{name}.zip", NOW)
        assert not new_home.home.exists() or list(new_home.home.iterdir()) == [], name


def test_an_older_backup_is_brought_up_to_date(old_home: Settings, new_home: Settings) -> None:
    with closing(sqlite3.connect(old_home.database)) as db:
        db.executescript(f"{WITHOUT_VERSION_7} PRAGMA user_version = 6;")
    restore_backup(new_home, write_backup(old_home, None, NOW).path, NOW)
    with closing(sqlite3.connect(new_home.database)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert len(rows(new_home.database)["jobs"]) == 1


def test_numbers_from_after_the_backup_are_not_used_again(
    old_home: Settings, new_home: Settings, make_job
) -> None:
    """A button in Telegram that names listing 2 must not decide about another listing."""
    made = write_backup(old_home, None, NOW)

    def add_one_of_each(settings: Settings) -> set[int]:
        with closing(Store(settings.database)) as store:
            store.add_job(make_job(title="Data Intern", url="https://example.com/2"))
            newest = store.jobs("new")[-1].id
            store.set_status(newest, "offered")
            store.mark_applied(newest, "manual")
            store.set_stage(newest, "interview", 1)
            interview = store.plan_interview(newest, NOW, NOW + timedelta(hours=1), "", NOW)
            version = store.add_cv("studio", "key", None, 1, lambda number: f"{number}.pdf")
            return {newest, interview.id, version.id}

    given_before = add_one_of_each(old_home)
    restore_backup(new_home, made.path, NOW)
    given_after = add_one_of_each(new_home)
    assert min(given_after) > 1000 > max(given_before)

    # The same backup once more, a minute later. A search has found many listings by then.
    new_home.private.rename(new_home.home / "private-old")
    restore_backup(new_home, made.path, NOW + timedelta(minutes=1))
    assert min(add_one_of_each(new_home)) > max(given_after) + 500


def test_an_open_letter_has_to_be_approved_again(old_home: Settings, new_home: Settings) -> None:
    """It may have been sent after the backup, and its Send button can still be there."""
    with closing(Store(old_home.database)) as store:
        store.save_draft(1, "jobs@example.com", Letter(subject="Hello", body="Text"), "hash")
        store.link_draft_message(1, 7)
    restore_backup(new_home, write_backup(old_home, None, NOW).path, NOW)
    with closing(Store(new_home.database)) as store:
        assert store.claim_draft(1, 7, "hash") == "changed"
        assert store.draft(1).status == "draft"


@pytest.mark.skipif(os.name != "posix", reason="Windows protects the folders of a user itself")
def test_other_accounts_cannot_read_it(old_home: Settings, new_home: Settings) -> None:
    made = write_backup(old_home, None, NOW)
    restore_backup(new_home, made.path, NOW)
    assert stat.S_IMODE(made.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(new_home.private.stat().st_mode) == 0o700


def test_the_commands(old_home, new_home: Settings, tmp_path, monkeypatch, capsys) -> None:
    def run(settings: Settings, *words: str) -> str:
        monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(settings.home))
        monkeypatch.setattr(sys, "argv", ["x", *words])
        cli.main()
        return capsys.readouterr().out

    assert "another disk" in run(old_home, "backup")
    path = tmp_path / "mine.zip"
    said = run(old_home, "backup", str(path))
    assert "Your keys (.env) are not in it" in said and "another disk" not in said
    said = run(new_home, "restore", str(path))
    assert "Look into Sent before you apply again" in said and "internship-agent setup" in said
    assert datetime.now(UTC).astimezone().strftime("%Y-%m-%d") in said
    with pytest.raises(SystemExit, match="is not empty"):
        run(new_home, "restore", str(path))


def test_a_cv_in_another_folder_is_named(old_home, monkeypatch, capsys, profile) -> None:
    monkeypatch.setattr(cli, "_profile", lambda _: profile.model_copy(update={"cv_path": "cv.pdf"}))
    cli.backup(old_home, None)
    assert f"Not in it: {(old_home.home / 'cv.pdf').resolve()}" in capsys.readouterr().out
