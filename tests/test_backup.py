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
from itertools import product
from pathlib import Path

import pytest

from fake_google import CLIENT, REFRESH, signed_in
from internship_agent import backup, cli
from internship_agent.backup import BackupError, restore_backup, write_backup
from internship_agent.bot import Bot
from internship_agent.cv_files import CvFiles
from internship_agent.dashboard.demo import build_demo
from internship_agent.locks import only_one
from internship_agent.models import Decision, Letter
from internship_agent.settings import Settings, demo_settings
from internship_agent.store import SCHEMA_VERSION, Store
from internship_agent.telegram import Event
from test_bot import Chat, Drafts, Writer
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


def test_the_files_of_running_programs_stay_out_of_it(old_home, new_home) -> None:
    """`start` holds a lock while a backup is made, and nobody can read a locked file on Windows."""
    old_home.running.mkdir()
    (old_home.running / "daily.log").write_text("a note", encoding="utf-8")
    with only_one(old_home.bot_lock) as is_only:
        assert is_only
        made = write_backup(old_home, None, NOW)
    with zipfile.ZipFile(made.path) as archive:
        assert not [name for name in archive.namelist() if "/run/" in name]
    with only_one(new_home.bot_lock):  # They are no data that a restore could replace.
        restore_backup(new_home, made.path)
    assert (new_home.private / "profile.yaml").read_text(encoding="utf-8") == "name: Ada"


def test_the_sign_in_to_gmail_stays_out_of_it(old_home, new_home) -> None:
    """Whoever finds a backup must not be able to use the student's Gmail."""
    signed_in(old_home.private)
    path = write_backup(old_home, None, NOW).path
    with zipfile.ZipFile(path) as archive:
        assert not [name for name in archive.namelist() if "gmail" in name]
        everything = b"".join(archive.read(name) for name in archive.namelist())
    assert REFRESH.encode() not in everything and CLIENT["client_secret"].encode() not in everything
    restore_backup(new_home, path)
    assert not (new_home.private / "gmail").exists()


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
    back = restore_backup(new_home, made.path)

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
        old_home.cvs.mkdir(exist_ok=True)
        (old_home.cvs / name).write_bytes(b"%PDF")
        return name

    monkeypatch.setattr(backup, "_copy_database", copy_and_go_on)
    with zipfile.ZipFile(write_backup(old_home, None, NOW).path) as archive:
        assert "private/cv/1.pdf" in archive.namelist()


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
    restore_backup(new_home, made.path)
    assert sorted(moved) == ["agent.db", "cvs", "profile.yaml", "zoo.txt"]
    assert moved[-1] == "profile.yaml"


def test_a_backup_while_the_program_writes(old_home: Settings, new_home: Settings) -> None:
    with closing(sqlite3.connect(old_home.database)) as other:
        other.execute("BEGIN IMMEDIATE")
        other.execute("UPDATE jobs SET status = 'applied'")
        made = write_backup(old_home, None, NOW)
        other.commit()
    restore_backup(new_home, made.path)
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
        restore_backup(old_home, made.path)
    assert old_home.database.read_bytes() == before


def test_only_a_timetable_and_backups_are_no_obstacle(old_home, new_home: Settings) -> None:
    for name in ("transit", "backups"):
        (new_home.private / name).mkdir(parents=True)
    made = write_backup(old_home, new_home.private / "backups", NOW)
    restore_backup(new_home, made.path)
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
        restore_backup(new_home, path)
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
            restore_backup(new_home, tmp_path / f"{name}.zip")
        assert not new_home.home.exists() or list(new_home.home.iterdir()) == [], name


def test_an_older_backup_is_brought_up_to_date(old_home: Settings, new_home: Settings) -> None:
    with closing(sqlite3.connect(old_home.database)) as db:
        db.executescript(f"{WITHOUT_VERSION_7} PRAGMA user_version = 6;")
    restore_backup(new_home, write_backup(old_home, None, NOW).path)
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
    restore_backup(new_home, made.path)
    given_after = add_one_of_each(new_home)
    assert min(given_after) > 1000 > max(given_before)

    new_home.private.rename(new_home.home / "private-old")
    restore_backup(new_home, made.path)
    assert not add_one_of_each(new_home) & (given_before | given_after)


def test_an_open_letter_has_to_be_approved_again(old_home: Settings, new_home: Settings) -> None:
    """It may be in Gmail since the backup, and its button can still be there."""
    with closing(Store(old_home.database)) as store:
        store.save_draft(1, "jobs@example.com", Letter(subject="Hello", body="Text"), "hash")
        store.link_draft_message(1, 7)
    restore_backup(new_home, write_backup(old_home, None, NOW).path)
    with closing(Store(new_home.database)) as store:
        assert store.claim_draft(1, 7, "hash") == "changed"
        assert store.draft(1).status == "draft"


@pytest.mark.skipif(os.name != "posix", reason="Windows protects the folders of a user itself")
def test_other_accounts_cannot_read_it(old_home: Settings, new_home: Settings) -> None:
    made = write_backup(old_home, None, NOW)
    restore_backup(new_home, made.path)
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
    assert (
        "Your keys (.env) and the sign-in to Gmail are not in it" in said
        and "another disk" not in said
    )
    said = run(new_home, "restore", str(path))
    assert (
        "Look into Drafts and Sent before you apply again" in said
        and "internship-agent setup" in said
    )
    assert datetime.now(UTC).astimezone().strftime("%Y-%m-%d") in said
    with pytest.raises(SystemExit, match="is not empty"):
        run(new_home, "restore", str(path))


def test_a_cv_in_another_folder_is_named(old_home, monkeypatch, capsys, profile) -> None:
    monkeypatch.setattr(
        cli, "own_profile", lambda _: profile.model_copy(update={"cv_path": "cv.pdf"})
    )
    cli.backup(old_home, None)
    assert f"Not in it: {(old_home.home / 'cv.pdf').resolve()}" in capsys.readouterr().out


# --- Numbers after a restore ---


def aside(settings: Settings) -> None:
    """What the student is told to do before restoring again."""
    done = len(list(settings.home.glob("private-old*")))
    settings.private.rename(settings.home / f"private-old{done}")


def test_two_restores_never_give_the_same_numbers(
    old_home: Settings, new_home: Settings, make_job
) -> None:
    """However soon the second one comes, and however many listings one search finds."""
    made = write_backup(old_home, None, NOW)
    given: list[dict[str, set[int]]] = []
    for life in range(4):
        restore_backup(new_home, made.path)
        with closing(Store(new_home.database)) as store:
            jobs = [
                make_job(title=f"Intern {life}-{n}", url=f"https://example.com/{life}/{n}")
                for n in range(120)
            ]
            assert store.add_jobs(jobs) == 120
            new = {job.id for job in store.jobs("new")}
            for job_id in new:
                store.mark_applied(job_id, "manual")
                store.set_stage(job_id, "interview", 1)
                store.plan_interview(job_id, NOW, NOW + timedelta(hours=1), "", NOW)
                store.add_cv("studio", "key", job_id, 1, lambda number: f"{number}.pdf")
            interviews = {one.id for one in store.interviews()}
            given.append({"jobs": new, "interviews": interviews, "cvs": {
                version.id for version in store.cvs()}})  # fmt: skip
            assert store.job(1) is not None, "what was in the backup keeps its number"
        aside(new_home)
    for name in given[0]:
        numbers = [number for life in given for number in life[name]]
        assert len(numbers) == len(set(numbers)) == 4 * 120, name
        assert max(numbers) < 2**53, "the pages read them as JavaScript numbers"


def test_old_buttons_cannot_touch_what_came_after_a_restore(
    old_home, new_home, make_job, make_assessment, profile, tmp_path: Path
) -> None:
    """Every button that Telegram still shows is pressed again after each restore."""
    made = write_backup(old_home, None, NOW)
    chat, drafts = Chat(), Drafts()
    own = tmp_path / "own.pdf"
    own.write_bytes(b"%PDF-1.4")
    names = ("apply", "skip", "send", "gmail", "cancel", "manual", "insent", "notsent",
             "indrafts", "notindrafts", "track", "noted", "interview", "joboffer", "rejection",
             "waiting", "plan", "unplan")  # fmt: skip
    old: set[int] = set()

    def live(settings: Settings, life: str) -> None:
        with closing(Store(settings.database)) as store:
            cvs = CvFiles(store, own, settings.cvs)
            bot = Bot(chat, store, profile, Writer(), drafts, cvs, lambda: None, "08:00")
            jobs = [
                make_job(title=f"{life} {n}", url=f"https://example.com/{life}/{n}")
                for n in range(3)
            ]
            store.add_jobs(jobs)
            new = [job.id for job in store.jobs("new")]
            for job_id in new:
                store.save_evaluation(job_id, make_assessment(), Decision(keep=True, score=80))
                store.set_status(job_id, "offered")
                bot.offer(store.job(job_id))
            bot.handle(Event(1, action=f"apply:{new[1]}"))  # one letter is open,
            store.mark_applied(new[2], "manual")  # and one application is out
            before, shown = content(store._db), len(chat.messages)
            for number in old:
                for message, name in product(range(1, shown + 1), names):
                    bot.handle(Event(message, action=f"{name}:{number}"))
            assert content(store._db) == before, life
            assert drafts.made == []
            old.update(new)

    live(old_home, "before")
    for life in ("first", "second", "third"):
        restore_backup(new_home, made.path)
        live(new_home, life)
        aside(new_home)


# --- Versions of the CV that go away during a backup ---


@pytest.fixture
def with_cvs(old_home: Settings) -> Settings:
    """Two versions of the CV. The second one can be deleted."""
    with closing(Store(old_home.database)) as store:
        for number in (1, 2):
            write_cv_file(old_home, store, number)
    return old_home


def write_cv_file(settings: Settings, store: Store, number: int) -> None:
    def write(_: int) -> str:
        settings.cvs.mkdir(exist_ok=True)
        (settings.cvs / f"{number}.pdf").write_bytes(b"%PDF " + bytes([48 + number]))
        return f"{number}.pdf"

    store.add_cv("studio", f"key {number}", None, 1, write)


def delete_cv(settings: Settings, number: int) -> None:
    with closing(Store(settings.database)) as store:
        files = CvFiles(store, settings.private / "cv.pdf", settings.cvs)
        version = store.cv(number)
        assert version is not None and files.remove(version)


def files_of(settings: Settings) -> set[str]:
    """The names in the database, after checking that each file is there."""
    with closing(Store(settings.database)) as store:
        names = {version.file for version in store.cvs()}
    for name in names:
        assert (settings.cvs / name).read_bytes(), name
    return names


def test_a_cv_that_is_deleted_during_the_backup_is_left_out(
    with_cvs: Settings, new_home: Settings, monkeypatch
) -> None:
    copy, waiting = backup._copy_database, [2]

    def copy_and_delete(path: Path) -> bytes:
        data = copy(path)
        if waiting:
            delete_cv(with_cvs, waiting.pop())
        return data

    monkeypatch.setattr(backup, "_copy_database", copy_and_delete)
    made = write_backup(with_cvs, None, NOW)
    restore_backup(new_home, made.path)
    assert files_of(new_home) == {"1.pdf"}
    assert [path.name for path in new_home.cvs.iterdir()] == ["1.pdf"]


def test_a_cv_that_is_deleted_while_files_are_copied(
    with_cvs: Settings, new_home: Settings, monkeypatch
) -> None:
    write, waiting = zipfile.ZipFile.write, [2]

    def delete_and_write(archive: zipfile.ZipFile, file: Path, name: str) -> None:
        if waiting:
            delete_cv(with_cvs, waiting.pop())
        write(archive, file, name)

    monkeypatch.setattr(zipfile.ZipFile, "write", delete_and_write)
    made = write_backup(with_cvs, None, NOW)
    back = restore_backup(new_home, made.path)
    assert files_of(new_home) == {"1.pdf"}
    assert back.files == made.files == len([p for p in new_home.private.rglob("*") if p.is_file()])


def test_a_backup_that_never_gets_complete_is_an_error(with_cvs: Settings, monkeypatch) -> None:
    older = write_backup(with_cvs, None, NOW - timedelta(days=1)).path
    before = {path: path.read_bytes() for path in with_cvs.private.rglob("*") if path.is_file()}
    copy, tries = backup._copy_database, []

    def copy_and_lose(path: Path) -> bytes:
        tries.append(path)
        with closing(Store(path)) as store:
            write_cv_file(with_cvs, store, 2 + len(tries))
        data = copy(path)
        delete_cv(with_cvs, 2 + len(tries))
        return data

    monkeypatch.setattr(backup, "_copy_database", copy_and_lose)
    with pytest.raises(BackupError, match="missing"):
        write_backup(with_cvs, None, NOW)
    assert 1 < len(tries) < 10
    assert list(older.parent.iterdir()) == [older], "no half backup, and the older one stays"
    database = with_cvs.database
    after = {path: path.read_bytes() for path in with_cvs.private.rglob("*") if path.is_file()}
    assert {**after, database: b""} == {**before, database: b""}


@pytest.mark.parametrize("damage", [Path.unlink, lambda path: path.write_bytes(b"")])
def test_a_cv_without_its_file_is_no_silent_success(
    with_cvs: Settings, new_home: Settings, monkeypatch, capsys, damage
) -> None:
    """Without a way out, one lost file would keep the student from saving all the others."""
    damage(with_cvs.cvs / "1.pdf")
    for settings, words in ((with_cvs, ("backup",)), (new_home, ("restore", "x.zip"))):
        monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(settings.home))
        path = with_cvs.home / "x.zip"
        command = [words[0], str(path)]
        monkeypatch.setattr(sys, "argv", ["x", *command])
        with pytest.raises(SystemExit) as problem:
            cli.main()
        assert "1.pdf" in str(problem.value) and "--allow-missing" in str(problem.value)
        assert "2.pdf" not in str(problem.value)
        assert path.exists() == (settings is new_home)
        assert not new_home.private.exists()
        monkeypatch.setattr(sys, "argv", ["x", *command, "--allow-missing"])
        cli.main()
        said = capsys.readouterr().out
        assert "1.pdf" in said and "missing" in said and "✅" not in said.splitlines()[0]
    with closing(Store(new_home.database)) as store:
        assert [version.file for version in store.cvs()] == ["2.pdf", "1.pdf"]


def test_an_incomplete_backup_restores_nothing_by_itself(
    with_cvs: Settings, new_home: Settings, tmp_path: Path
) -> None:
    """Such as one that version 0.3.0 made while a CV was deleted."""
    made = write_backup(with_cvs, None, NOW)
    with zipfile.ZipFile(made.path) as archive:
        files = {name: archive.read(name) for name in archive.namelist() if name != MANIFEST}
    del files["private/cv/2.pdf"]
    path = zip_with(tmp_path / "old.zip", files)
    with pytest.raises(BackupError, match=r"2\.pdf"):
        restore_backup(new_home, path)
    assert list(new_home.home.iterdir()) == []


def test_the_output_says_that_the_file_is_personal(old_home, monkeypatch, capsys, tmp_path) -> None:
    for target in (None, tmp_path / "mine.zip"):
        cli.backup(old_home, target)
        said = capsys.readouterr().out
        assert "not encrypted" in said and "şifreli değil" in said
        assert "Do not share it" in said and "own disk" in said
