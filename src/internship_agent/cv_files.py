"""The versions of the CV: which file goes with an application, and which one a company got.

A version is never changed. A new one is another file in `private/cv`, so what was sent stays as it
was. The student's own file (`cv_path` in the profile) is only read, never written.
"""

import hashlib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import count
from pathlib import Path

from .cv import CvDetails, CvDocument, compose, fit, tailor
from .cv_check import read_pdf
from .cv_pdf import Pdf, count_pages, is_same_pdf, write_cv
from .models import Job
from .profile import Profile
from .skills import Need, StudentSkills
from .store import CV_IN_USE, CvVersion, Store, StoredJob
from .text import normalize

_LONGEST_NAME = 50


@dataclass(frozen=True)
class ChosenCv:
    """The file that goes with an application."""

    path: Path
    version: CvVersion | None = None  # None: the student's own file
    is_for_listing: bool = False


@dataclass(frozen=True)
class Plan:
    """A CV as it would be made now, for one listing or for all."""

    document: CvDocument
    needs: Sequence[Need] = ()  # what the listing asks for
    left_out: Sequence[str] = ()  # titles of projects


@dataclass(frozen=True)
class Built:
    version: CvVersion
    path: Path
    pdf: Pdf
    is_new: bool  # False when nothing changed since that version


def plan_cv(profile: Profile, details: CvDetails, job: Job | None) -> Plan:
    document = compose(profile, details)
    if job is None:
        return Plan(document)
    student = StudentSkills(profile.skills)
    needs = student.needs(job)
    document, left_out = fit(tailor(document, needs, student), needs, student, count_pages)
    return Plan(document, needs, left_out)


class CvFiles:
    def __init__(self, store: Store, own: Path, folder: Path) -> None:
        self._store = store
        self._own = own
        self._folder = folder

    def path_of(self, version: CvVersion) -> Path:
        return self._folder / version.file

    def chosen_for(self, job_id: int | None) -> ChosenCv:
        """The newest one made for the listing, or the one in use, or the student's own file."""
        versions = self._store.cvs()
        in_use = self._store.get_meta(CV_IN_USE)
        made_for_it = (one for one in versions if job_id is not None and one.job_id == job_id)
        for_all = (one for one in versions if str(one.id) == in_use)
        if version := next(made_for_it, None):
            return ChosenCv(self.path_of(version), version, is_for_listing=True)
        if version := next(for_all, None):
            return ChosenCv(self.path_of(version), version)
        return ChosenCv(self._own)

    def build(self, plan: Plan, stored: StoredJob | None, now: datetime) -> Built:
        """Nothing new when the content is the same as in the newest version.

        A version whose file is gone or damaged stays as it is, and a new one is made. That can
        also happen once after an update, when a library draws the same content differently.
        """
        job_id = stored.id if stored else None
        key = plan.document.key
        pdf = write_cv(plan.document, now)
        same = [one for one in self._store.cvs() if one.kind == "studio" and one.job_id == job_id]
        if same and same[0].key == key and is_same_pdf(self._read(same[0]), pdf.content):
            return Built(same[0], self.path_of(same[0]), pdf, is_new=False)
        about = f"{stored.job.company} {stored.job.title}" if stored else "general"
        version = self._store.add_cv(
            "studio", key, job_id, pdf.pages, self._writer(_file_name(about), ".pdf", pdf.content)
        )
        return Built(version, self.path_of(version), pdf, is_new=True)

    def keep_own(self, content: bytes) -> CvVersion:
        """A copy of the student's own file, because that file may change after it was sent."""
        key = hashlib.sha256(content).hexdigest()
        for version in self._store.cvs():
            # Read again, because the file could have been changed or damaged since.
            if version.kind == "own" and version.key == key and self._read(version) == content:
                return version
        write = self._writer("own", self._own.suffix, content)
        return self._store.add_cv("own", key, None, None, write)

    def is_usable(self, version: CvVersion, content: bytes | None = None) -> bool:
        """Whether the file is still what was made. `content` is what was read from it."""
        if content is None:
            content = self._read(version)
        if version.kind == "own":  # any kind of file, so it is only compared
            return hashlib.sha256(content).hexdigest() == version.key
        pdf = read_pdf(content)
        return pdf is not None and pdf.pages == version.pages

    def _read(self, version: CvVersion) -> bytes:
        """Empty when it cannot be read, which no version is."""
        try:
            return self.path_of(version).read_bytes()
        except OSError:
            return b""

    def remove(self, version: CvVersion) -> bool:
        """False when it was sent with an application."""
        if not self._store.delete_cv(version.id):
            return False
        self.path_of(version).unlink(missing_ok=True)
        return True

    def _writer(self, name: str, suffix: str, content: bytes) -> Callable[[int], str]:
        """Never replaces a file. One with the same name can be there from an older database."""

        def write(number: int) -> str:
            self._folder.mkdir(parents=True, exist_ok=True)
            for copy in count(1):
                more = f"-{copy}" if copy > 1 else ""
                path = self._folder / f"{number:04d}-{name}{more}{suffix}"
                try:
                    with path.open("xb") as file:
                        file.write(content)
                except FileExistsError:
                    continue
                return path.name
            raise AssertionError("count() never ends")

        return write


def _file_name(text: str) -> str:
    """Only plain letters, because the text comes from a listing."""
    return re.sub(r"[^a-z0-9]+", "-", normalize(text))[:_LONGEST_NAME].strip("-") or "listing"
