"""Cheap checks that run before any listing costs an AI call."""

import re

from .models import Job
from .text import normalize

# Matched against the title only. In a description "staż" often means years of experience
# ("staż pracy min. 3 lata"), which is the opposite of an internship.
_INTERNSHIP = re.compile(
    r"\b(interns?|internships?|trainees?|traineeship|"
    r"staz|stazu|staze|stazyst\w*|praktyk[ai]|praktykant\w*|"
    r"working student|werkstudent\w*|student placement)\b"
)
# Jobs that run an internship programme rather than being one.
_RUNS_PROGRAMME = re.compile(
    r"\b(interns?|internships?|trainees?|staz\w*|praktyk\w*)\b.{0,20}"
    r"\b(manager|coordinator|koordynator\w*|recruiter|lead|supervisor|opiekun\w*)\b"
    r"|\b(opiekun\w*|koordynator\w*) (stazyst|staz|praktyk)\w*"
)
_WARSAW = re.compile(r"\b(warsaw|warszawa|warszawie|warszawy|varsovia)\b")
_REMOTE = re.compile(r"\b(remote|remotely|zdaln\w+|home office)\b")
_POLAND_OR_WIDER = re.compile(
    r"\b(poland|polska|pl|europe|european union|eu|emea|eea|worldwide|anywhere|global)\b"
)


def is_internship_title(title: str) -> bool:
    text = normalize(title)
    return bool(_INTERNSHIP.search(text)) and not _RUNS_PROGRAMME.search(text)


def in_warsaw(location: str) -> bool:
    return bool(_WARSAW.search(normalize(location)))


def mentions_remote(text: str) -> bool:
    return bool(_REMOTE.search(normalize(text)))


def is_reachable(job: Job, accept_remote: bool) -> bool:
    """In Warsaw, or remote and open to people in Poland."""
    if in_warsaw(job.location):
        return True
    # Some sources mark hybrid work as remote too, but its office has to be in Warsaw.
    if not (accept_remote and job.is_remote) or job.workplace in {"hybrid", "office"}:
        return False
    region = _REMOTE.sub(" ", normalize(job.location))
    has_region = bool(re.search(r"[a-z]", region))
    return not has_region or bool(_POLAND_OR_WIDER.search(region))


def passes(job: Job, accept_remote: bool) -> bool:
    return is_internship_title(job.title) and is_reachable(job, accept_remote)
