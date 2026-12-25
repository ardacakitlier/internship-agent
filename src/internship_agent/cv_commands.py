"""`internship-agent cv ...`: makes, checks and chooses versions of the CV. No AI, no internet."""

import webbrowser
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import ValidationError

from .cv import Advice, CvDetails, advise, compose, load_details, not_in_profile
from .cv_check import Check, check_cv, contact_problem
from .cv_files import CvFiles, plan_cv
from .cv_pdf import write_letter
from .message import closing_in, letter_language
from .profile import Profile, without_values
from .settings import Settings
from .skills import StudentSkills
from .store import CV_IN_USE, CvVersion, Store, StoredJob
from .texts import Texts

_MARKS = {"good": "✅", "warning": "⚠️", "problem": "❌"}
_ADVICE_MARKS = {"shown": "✅", "missing": "❌"}  # the others can be improved


class CvProblem(Exception):
    """Something the student has to fix. Shown without a traceback."""


def read_details(path: Path) -> CvDetails:
    """Names a mistake without the values, which are personal."""
    try:
        return load_details(path)
    except (ValidationError, yaml.YAMLError, UnicodeDecodeError) as error:
        raise CvProblem(f"{path}:\n{without_values(error)}") from None


class CvCommands:
    def __init__(self, settings: Settings, profile: Profile, store: Store) -> None:
        self._settings = settings
        self._profile = profile
        self._store = store
        self._files = CvFiles(store, settings.home / profile.cv_path, settings.cvs)
        self._text = Texts(profile.message_language)

    def run(self, action: str, number: int | None, open_it: bool) -> None:
        with_version: dict[str, Callable[[CvVersion], None]] = {
            "use": self.use,
            "remove": self.remove,
        }
        if action == "own":
            self._store.delete_meta(CV_IN_USE)
            print(f"✅ {self._files.chosen_for(None).path}")
        elif action == "build":
            path = self.build(self._job(number))
            if open_it:
                webbrowser.open(path.resolve().as_uri())
        elif action == "check":
            self.check(self._job(number))
        elif action == "letter":
            path = self.letter(self._job(number))
            if open_it:
                webbrowser.open(path.resolve().as_uri())
        elif action in with_version:
            with_version[action](self._version(number))
        else:
            self.show()

    def show(self) -> None:
        chosen = self._files.chosen_for(None)
        used: dict[int, list[str]] = {}
        for use in self._store.cv_uses():
            used.setdefault(use.cv_id, []).append(self._name_of(use.job_id))
        for version in self._store.cvs():
            mark = "▶" if chosen.version == version else " "
            about = self._name_of(version.job_id) if version.job_id else "genel / general"
            if version.kind == "own":
                about = "kendi dosyanın kopyası / copy of your own file"
            print(f"{mark} {version.id}: {about}, {version.saved_at} UTC, {version.file}")
            for name in used.get(version.id, []):
                print(f"     taslakta ya da gönderildi / in a draft or sent: {name}")
        if not chosen.version:
            print(f"▶ kendi dosyan / your own file: {chosen.path}")

    def build(self, stored: StoredJob | None) -> Path:
        plan = plan_cv(self._profile, self._details(), stored.job if stored else None)
        built = self._files.build(plan, stored, datetime.now(UTC))
        news = "yeni / new" if built.is_new else "değişmedi / unchanged"
        print(f"✅ {built.version.id} ({news}, {built.pdf.pages} s. / p.): {built.path}")
        if plan.left_out:
            names = ", ".join(plan.left_out)
            print(f"Tek sayfa için çıkarıldı / Left out to fit one page: {names}")
        if built.pdf.unprintable:
            print(f"⚠️ Yazı tipinde yok / Not in the font: {built.pdf.unprintable}")
        if stored:
            print("Bu ilanın taslağına eklenecek / It will go into the draft for this listing.")
        elif self._files.chosen_for(None).version != built.version:
            print(
                f"Taslaklara eklemek için / To use it: internship-agent cv use {built.version.id}"
            )
        return built.path

    def check(self, stored: StoredJob | None) -> None:
        """The file that would go with an application, and what the listing asks for."""
        chosen = self._files.chosen_for(stored.id if stored else None)
        print(chosen.path)
        try:
            content = chosen.path.read_bytes()
        except OSError as error:
            raise CvProblem(f"{chosen.path}: okunamadı / not readable") from error
        for check in check_cv(content, self._profile):
            print(f"{_MARKS[check.state]} {self._result(check)}")
        if stored is None:
            return
        student = StudentSkills(self._profile.skills)
        needs = student.needs(stored.job)
        document = compose(self._profile, self._details())
        print(f"\n{self._text('cv_asked' if needs else 'cv_asked_nothing')}")
        for advice in advise(document, stored.job, needs, student):
            print(f"{_ADVICE_MARKS.get(advice.kind, '➖')} {self._advice(advice)}")

    def letter(self, stored: StoredJob | None) -> Path:
        """The letter that was already written, for a form that wants a file."""
        draft = self._store.draft(stored.id) if stored else None
        if stored is None or draft is None:
            raise CvProblem(
                "Bu ilan için mektup yok, önce Telegram'da Başvur'a bas / "
                "There is no letter for this listing. Press Apply in Telegram first"
            )
        language = letter_language(stored.assessment, self._profile)
        pdf = write_letter(
            compose(self._profile, self._details()),
            stored.job.company,
            draft.letter,
            closing_in(language),
            language,
            datetime.now(UTC),
        )
        path = self._settings.private / "letters" / f"letter-{stored.id}.pdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pdf.content)
        print(f"✅ {path}")
        text = f"{draft.letter.subject}\n{draft.letter.body}"
        if unknown := not_in_profile(text, self._profile, stored.job):
            print(self._text("letter_claims", names=", ".join(unknown)))
        return path

    def use(self, version: CvVersion) -> None:
        if not self._files.path_of(version).is_file():
            raise CvProblem(f"{self._files.path_of(version)} yok / not found")
        if not self._files.is_usable(version):
            raise CvProblem(
                f"{self._files.path_of(version)}: hasarlı, değişmiş ya da doğrulanamıyor / "
                "damaged, changed, or it cannot be verified. "
                "Yenisi için / For a new one: internship-agent cv build"
            )
        content = self._files.path_of(version).read_bytes()
        if problem := contact_problem(content, self._profile):
            raise CvProblem(f"{version.file}: {self._result(problem)}")
        self._store.set_meta(CV_IN_USE, str(version.id))
        print(f"✅ Artık bu eklenecek / From now on this one goes into drafts: {version.file}")

    def remove(self, version: CvVersion) -> None:
        if not self._files.remove(version):
            raise CvProblem(
                f"{version.id}: bir taslakta ya da gönderildi, bu yüzden kalıyor / "
                "it is in a draft or was sent, so it stays"
            )
        print(f"✅ {version.file}: silindi / removed")

    def _details(self) -> CvDetails:
        return read_details(self._settings.cv_details)

    def _job(self, number: int | None) -> StoredJob | None:
        if number is None:
            return None
        stored = self._store.job(number)
        if stored is None:
            raise CvProblem(f"{number}: böyle bir ilan yok / there is no such listing")
        return stored

    def _version(self, number: int | None) -> CvVersion:
        version = self._store.cv(number) if number is not None else None
        if version is None:
            raise CvProblem("Böyle bir sürüm yok / No such version. internship-agent cv list")
        return version

    def _name_of(self, job_id: int) -> str:
        stored = self._store.job(job_id)
        return f"{stored.job.title}, {stored.job.company}" if stored else str(job_id)

    def _result(self, check: Check) -> str:
        found = check.found
        if check.name in {"contact", "headings"}:
            found = tuple(self._text(f"cv_part_{part}") for part in found)
        state = "good" if check.state == "good" else "bad"
        return self._text(f"cv_{check.name}_{state}", found=", ".join(found))

    def _advice(self, advice: Advice) -> str:
        name = self._text("cv_or").join(advice.options)
        optional = self._text("cv_optional") if advice.is_optional else ""
        text = self._text(
            f"cv_advice_{advice.kind}",
            yours=advice.yours,
            listing_word=advice.listing_word,
            where=", ".join(advice.where),
        )
        return f"{name}{optional}: {text}"
