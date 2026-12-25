"""The PDF, what a program reads in it, and the versions that were made and sent."""

import sys
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import pytest
import yaml
from pypdf import PdfReader, PdfWriter

from internship_agent import cli
from internship_agent.cv import CvDetails, compose
from internship_agent.cv_check import check_cv, read_pdf
from internship_agent.cv_files import CvFiles, plan_cv
from internship_agent.cv_pdf import count_pages, write_cv, write_letter
from internship_agent.models import Decision, Letter
from internship_agent.profile import Profile
from internship_agent.store import CV_IN_USE, Store

NOW = datetime(2027, 1, 4, 12, tzinfo=UTC)
LETTERS = "Zażółć gęślą jaźń, IĞDIR ığdır İzmir ş, fi fl ffi"


@pytest.fixture
def student(profile) -> Profile:
    projects = [{"name": "Tile Quest", "description": "a puzzle game in Python"}]
    return Profile.model_validate(profile.model_dump() | {"projects": projects, "about": LETTERS})


@pytest.fixture
def pdf(student) -> bytes:
    return write_cv(compose(student, CvDetails()), NOW).content


def states(content: bytes, profile: Profile) -> dict[str, str]:
    return {check.name: check.state for check in check_cv(content, profile)}


def test_a_program_can_read_the_cv(student, pdf) -> None:
    found = read_pdf(pdf)
    assert found is not None and found.pages == 1
    assert LETTERS in found.text
    lines = found.text.splitlines()
    order = [lines.index(name) for name in ("Education", "Projects", "Skills", "Languages")]
    assert order == sorted(order), "it is read from the top to the bottom"
    assert set(states(pdf, student).values()) == {"good"}


def test_the_file_says_whose_cv_it_is(student, pdf) -> None:
    about = PdfReader(BytesIO(pdf)).metadata
    assert about is not None
    assert (about.title, about.author) == ("CV: Alex Example", "Alex Example")
    assert about.creation_date == NOW


def test_letters_that_the_font_lacks_are_named(student) -> None:
    changed = Profile.model_validate(student.model_dump() | {"about": "Games 🎮 and 日本"})
    assert write_cv(compose(changed, CvDetails()), NOW).unprintable == "日本🎮"


def test_a_long_cv_goes_on_on_a_second_page(student) -> None:
    points = [f"Did something useful, number {number}" for number in range(60)]
    details = CvDetails.model_validate({"experience": [{"role": "Intern", "points": points}]})
    document = compose(student, details)
    assert count_pages(document) == 2
    content = write_cv(document, NOW).content
    assert states(content, student)["length"] == "warning"
    assert "number 59" in read_pdf(content).text


def test_very_long_words_do_not_break_it(student) -> None:
    changed = {"links": {"site": f"https://example.com/{'a' * 300}"}, "skills": ["x" * 300]}
    document = compose(Profile.model_validate(student.model_dump() | changed), CvDetails())
    assert write_cv(document, NOW).pages == 1


def test_the_letter_as_a_file(student) -> None:
    letter = Letter(subject="Praktyki", body="Dzień dobry,\n\npierwszy akapit.\n\nDrugi.")
    document = compose(student, CvDetails())
    pdf = write_letter(document, "Acme", letter, "Z wyrazami szacunku", "pl", NOW)
    found = read_pdf(pdf.content)
    for part in ("Alex Example", "Acme", "Praktyki", "pierwszy akapit.", "Z wyrazami szacunku,"):
        assert part in found.text


def test_what_a_program_misses_is_named(student, pdf) -> None:
    changed = {"name": "Kim Other", "phone": "+48 111 222 333", "skills": ["Python", "Rust"]}
    other = Profile.model_validate(student.model_dump() | changed)
    found = {check.name: check for check in check_cv(pdf, other)}
    assert (found["contact"].state, found["contact"].found) == ("problem", ("name", "phone"))
    assert found["skills"].found == ("Rust",)
    assert found["extra_skills"].found == ("SQL",)
    without = Profile.model_validate(student.model_dump() | {"phone": ""})
    assert states(pdf, without)["contact"] == "good", "a phone number is optional"


def picture() -> bytes:
    writer, file = PdfWriter(), BytesIO()
    writer.add_blank_page(595, 842)
    writer.write(file)
    return file.getvalue()


def locked(content: bytes) -> bytes:
    writer, file = PdfWriter(clone_from=BytesIO(content)), BytesIO()
    writer.encrypt("secret", algorithm="RC4-128")
    writer.write(file)
    return file.getvalue()


def test_files_that_no_program_can_read(student, pdf) -> None:
    assert states(picture(), student) == {"opens": "good", "text": "problem"}
    for broken in (b"", b"%PDF-1.4 demo", b"PK\x03\x04 a Word file", locked(pdf)):
        assert states(broken, student) == {"opens": "problem"}
    for size in range(0, len(pdf), 997):
        check_cv(pdf[:size], student)  # cut off anywhere, it must not raise


@pytest.fixture
def offered(store: Store, make_job):
    def add(number: int = 1, **changes):
        store.add_job(make_job(url=f"https://example.com/{number}", **changes))
        job_id = store.jobs("new")[0].id
        store.set_status(job_id, "offered")
        return store.job(job_id)

    return add


def sent_with(store: Store, job_id: int, cv_id: int) -> None:
    letter = Letter(subject="Hello", body="I know Python.")
    assert store.save_draft(job_id, "jobs@example.com", letter, "hash")
    store.link_draft_message(job_id, 7)
    assert store.claim_draft(job_id, 7, "hash", "mail", cv_id) == "claimed"


def test_a_version_for_a_listing_goes_with_that_listing_only(cvs, cv, student, offered) -> None:
    first, second = offered(1), offered(2, title="Java Intern")
    assert cvs.chosen_for(first.id).path == cv, "the student's own file, until there is another"
    built = cvs.build(plan_cv(student, CvDetails(), first.job), first, NOW)
    assert built.path.name == "0001-acme-python-intern.pdf"
    assert cvs.chosen_for(first.id).path == built.path
    assert cvs.chosen_for(first.id).is_for_listing
    assert cvs.chosen_for(second.id).path == cv


def test_the_version_in_use_goes_with_every_other_listing(cvs, cv, store, student, offered) -> None:
    first, second = offered(1), offered(2, title="Java Intern")
    general = cvs.build(plan_cv(student, CvDetails(), None), None, NOW)
    assert cvs.chosen_for(first.id).path == cv, "a new version is not sent by itself"
    store.set_meta(CV_IN_USE, str(general.version.id))
    special = cvs.build(plan_cv(student, CvDetails(), first.job), first, NOW)
    assert cvs.chosen_for(first.id).path == special.path
    assert cvs.chosen_for(second.id).path == general.path
    assert not cvs.chosen_for(second.id).is_for_listing


def test_the_same_content_is_no_new_version(cvs, student) -> None:
    first = cvs.build(plan_cv(student, CvDetails(), None), None, NOW)
    again = cvs.build(plan_cv(student, CvDetails(), None), None, NOW.replace(day=5))
    assert first.is_new and not again.is_new
    assert again.version == first.version
    changed = cvs.build(plan_cv(student, CvDetails(title="Developer"), None), None, NOW)
    assert changed.is_new and changed.version.id == 2
    assert first.path.is_file(), "the old one stays as it was"
    changed.path.unlink()
    rebuilt = cvs.build(plan_cv(student, CvDetails(title="Developer"), None), None, NOW)
    assert rebuilt.is_new, "a file that somebody deleted is made again"


def test_a_file_of_an_older_database_is_not_replaced(cvs, tmp_path: Path, student) -> None:
    old = tmp_path / "cv" / "0001-general.pdf"
    old.parent.mkdir()
    old.write_bytes(b"what a company got")
    built = cvs.build(plan_cv(student, CvDetails(), None), None, NOW)
    assert built.path.name == "0001-general-2.pdf"
    assert old.read_bytes() == b"what a company got"


def test_names_from_a_listing_stay_inside_the_folder(cvs, tmp_path, student, offered) -> None:
    stored = offered(company="..\\..\\Acme: <Łódź>", title="/etc/passwd " + "x" * 200)
    built = cvs.build(plan_cv(student, CvDetails(), stored.job), stored, NOW)
    assert built.path.parent == tmp_path / "cv"
    assert built.path.name.startswith("0001-acme-lodz-etc-passwd-x")
    assert len(built.path.name) < 70


def test_a_file_that_cannot_be_saved_leaves_no_version(store, cv, tmp_path, student) -> None:
    blocked = tmp_path / "a file"
    blocked.write_bytes(b"")
    with pytest.raises(OSError):
        CvFiles(store, cv, blocked).build(plan_cv(student, CvDetails(), None), None, NOW)
    assert store.cvs() == []


def test_a_version_that_was_sent_stays(cvs, store, student, offered) -> None:
    stored = offered()
    built = cvs.build(plan_cv(student, CvDetails(), stored.job), stored, NOW)
    sent_with(store, stored.id, built.version.id)
    for status in ("creating", "unclear", "unconfirmed"):
        store.set_draft_status(stored.id, status)
        assert not cvs.remove(built.version)
    store.mark_created(stored.id, "r-1", "m1")
    assert not cvs.remove(built.version)
    store.mark_applied(stored.id, "manual")
    assert not cvs.remove(built.version)
    assert built.path.is_file()
    assert [(use.cv_id, use.job_id) for use in store.cv_uses()] == [(1, stored.id)]


@pytest.mark.parametrize("status", ["creating", "unclear"])
def test_a_version_in_a_draft_that_was_lost_track_of_stays(
    cvs, store, student, offered, status
) -> None:
    """The student says 'I applied' before anybody has found out whether Gmail has the draft."""
    stored = offered()
    built = cvs.build(plan_cv(student, CvDetails(), stored.job), stored, NOW)
    sent_with(store, stored.id, built.version.id)
    store.set_draft_status(stored.id, status)
    store.mark_applied(stored.id, "manual")
    assert not cvs.remove(built.version)
    assert [(use.cv_id, use.job_id) for use in store.cv_uses()] == [(1, stored.id)]


def test_a_version_that_was_not_sent_can_go(cvs, store, student, offered) -> None:
    stored = offered()
    built = cvs.build(plan_cv(student, CvDetails(), None), None, NOW)
    store.set_meta(CV_IN_USE, str(built.version.id))
    sent_with(store, stored.id, built.version.id)
    store.set_draft_status(stored.id, "failed", "connection")
    assert store.cv_uses() == []
    assert cvs.remove(built.version)
    assert not built.path.exists()
    assert store.get_meta(CV_IN_USE) is None, "the student's own file goes with the next one"
    new = cvs.build(plan_cv(student, CvDetails(), None), None, NOW)
    assert new.version.id == 2, "a number never means another version later"


@pytest.fixture
def command(tmp_path, monkeypatch, capsys, student, make_job, make_assessment):
    """`internship-agent cv ...` in a home folder with one listing."""
    private = tmp_path / "private"
    private.mkdir()
    values = student.model_dump(mode="json", exclude={"weekly_busy", "work_start", "work_end"})
    (private / "profile.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")
    store = Store(private / "agent.db")
    store.add_job(make_job(description="Python, SQL and Rust. Kubernetes is a plus."))
    store.save_evaluation(1, make_assessment(), Decision(keep=True, score=70))
    store.set_status(1, "offered")
    store.close()
    monkeypatch.setenv("INTERNSHIP_AGENT_HOME", str(tmp_path))
    monkeypatch.setattr("webbrowser.open", lambda address: print(f"opened {address}"))

    def run(*words: str) -> str:
        monkeypatch.setattr(sys, "argv", ["internship-agent", "cv", *words])
        cli.main()
        return capsys.readouterr().out

    return run


def test_from_a_new_version_to_the_one_that_is_sent(command, tmp_path: Path) -> None:
    assert "your own file" in command("list")
    built = command("build", "--open")
    assert "internship-agent cv use 1" in built
    assert f"opened {(tmp_path / 'private' / 'cv' / '0001-general.pdf').as_uri()}" in built
    assert "0001-general.pdf" in command("use", "1")
    assert "▶ 1: genel / general" in command()
    assert "unchanged" in command("build")
    assert "It will go into the draft for this listing" in command("build", "1")
    assert "Python Intern, Acme" in command("list")
    assert "✅ 0001-general.pdf: silindi / removed" in command("remove", "1")
    assert str(tmp_path / "private" / "cv.pdf") in command("own")


def test_check_reads_the_file_that_would_be_sent(command) -> None:
    with pytest.raises(SystemExit) as problem:
        command("check")
    assert "not readable" in str(problem.value), "there is no private/cv.pdf here"
    command("build", "1")
    found = command("check", "1")
    assert "0001-acme-python-intern.pdf" in found
    assert "✅ Your contact details were found" in found
    assert "✅ Python: your CV shows it: Tile Quest" in found
    assert "➖ SQL: only in your list of skills" in found
    assert "❌ Rust: neither in your profile" in found
    assert "❌ Kubernetes (a plus): neither in your profile" in found


def test_a_mistake_in_the_details_is_named_without_the_values(
    command, tmp_path: Path, monkeypatch, capsys
) -> None:
    (tmp_path / "private" / "cv.yaml").write_text("experience: [{role: [SECRET]}]\ntitel: SECRET")
    with pytest.raises(SystemExit) as problem:
        command("build")
    monkeypatch.setattr(sys, "argv", ["internship-agent", "check"])
    cli.main()
    checked = capsys.readouterr().out
    assert "❌ cv.yaml" in checked
    for said in (str(problem.value), checked):
        assert "titel" in said and "experience.0.role" in said
        assert "SECRET" not in said


def test_the_stored_letter_becomes_a_file(command, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as problem:
        command("letter", "1")
    assert "Press Apply in Telegram first" in str(problem.value)
    store = Store(tmp_path / "private" / "agent.db")
    store.save_draft(1, None, Letter(subject="Hello", body="I know Docker."), None)
    store.close()
    said = command("letter", "1")
    assert "your profile does not: Docker" in said
    found = read_pdf((tmp_path / "private" / "letters" / "letter-1.pdf").read_bytes())
    assert "I know Docker." in found.text


@pytest.mark.parametrize(
    ("words", "text"),
    [
        (("build", "9"), "there is no such listing"),
        (("use", "9"), "No such version"),
        (("remove",), "No such version"),
    ],
)
def test_wrong_numbers_are_explained(command, words, text) -> None:
    with pytest.raises(SystemExit) as problem:
        command(*words)
    assert text in str(problem.value)


def cut(content: bytes) -> bytes:
    return content[: len(content) // 2]


def scratched(content: bytes) -> bytes:
    """In the middle of a font, where no text is lost."""
    middle = len(content) // 2
    return content[:middle] + bytes(20) + content[middle + 20 :]


@pytest.mark.parametrize("damage", [lambda _: b"", cut, scratched, None])
def test_a_damaged_version_is_made_again_and_kept(cvs, store, student, damage) -> None:
    plan = plan_cv(student, CvDetails(), None)
    first = cvs.build(plan, None, NOW)
    broken = damage(first.pdf.content) if damage else None
    if broken is None:
        first.path.unlink()
    else:
        first.path.write_bytes(broken)
    second = cvs.build(plan, None, NOW.replace(day=5))
    assert second.is_new and second.version.id == 2
    assert second.path.read_bytes() == second.pdf.content
    assert read_pdf(second.path.read_bytes()).pages == second.version.pages
    assert [version.id for version in store.cvs()] == [2, 1], "nothing is forgotten"
    assert (first.path.read_bytes() if first.path.exists() else None) == broken
    assert not cvs.build(plan, None, NOW.replace(day=6)).is_new


def test_a_damaged_version_that_was_sent_is_not_touched(cvs, store, student, offered) -> None:
    stored = offered()
    plan = plan_cv(student, CvDetails(), stored.job)
    built = cvs.build(plan, stored, NOW)
    sent_with(store, stored.id, built.version.id)
    store.mark_created(stored.id, "r-1", "m1")
    built.path.write_bytes(cut(built.pdf.content))
    again = cvs.build(plan, stored, NOW)
    assert again.is_new
    assert built.path.read_bytes() == cut(built.pdf.content)
    assert [(use.cv_id, use.job_id) for use in store.cv_uses()] == [(1, stored.id)]


def test_a_damaged_version_cannot_be_chosen(command, tmp_path: Path) -> None:
    command("build")
    path = tmp_path / "private" / "cv" / "0001-general.pdf"
    path.write_bytes(b"")
    with pytest.raises(SystemExit) as problem:
        command("use", "1")
    assert "damaged" in str(problem.value) and "internship-agent cv build" in str(problem.value)
    assert "yeni / new" in command("build")
    assert "0002-general.pdf" in command("use", "2")
