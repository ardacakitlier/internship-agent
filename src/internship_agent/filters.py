"""Cheap checks that run before any listing costs an AI call."""

import re

from .models import Job
from .text import normalize

# Matched against the title only. In a description "staż" often means years of experience
# ("staż pracy min. 3 lata"), which is the opposite of an internship.
_INTERNSHIP = re.compile(
    r"\b(?:interns?|internships?|trainees?|traineeships?|apprentices?|apprenticeships?|"
    r"staz|stazu|staze|stazyst\w*|praktyk(?:a|i|ach)?|praktykant\w*|"
    r"program\w* (?:stazow\w*|dla studen\w*)|"
    r"(?:student|industrial|summer) placements?|placement (?:student|year)|werkstudent\w*|"
    # Programmes for students that do not say 'intern'. A graduate programme is not one of them.
    r"(?:summer|student|insight|spring) (?:program(?:me)?s?|weeks?|academy|school|jobs?)|"
    r"summer (?:analysts?|associates?)|off-?cycle)\b"
)
# 'Student - QA', 'Working Student', 'Tester (student)', 'praca dla studenta', 'Studentka IT'.
_STUDENT = re.compile(r"\bstuden(?:ts?|t[aeyk]\w*|ci|ck\w+|tow)\b")
# Work for or about students, which others do.
_ABOUT_STUDENTS = re.compile(
    r"\bstudents? (?:success|engagement|affairs|recruit\w*|admissions?|enrol\w*|services?|support|"
    r"housing|accommodation|experience|finance|loans?|care|life|outreach|relations|acquisition|"
    r"marketing|communit\w*|partnerships?|learning)\b"
)
_WITH_EXPERIENCE = re.compile(r"\b(?:senior|sr|head|director|principal|staff|starsz\w+)\b")
# Jobs that run an internship programme rather than being one.
_RUNS_PROGRAMME = re.compile(
    r"\b(interns?|internships?|trainees?|students?|apprentices\w*|staz\w*|praktyk\w*)\b.{0,20}"
    r"\b(manager|coordinator|koordynator\w*|recruiter|lead|supervisor|opiekun\w*|mentor\w*)\b"
    r"|\b(opiekun\w*|koordynator\w*|mentor\w*) (stazyst|staz|praktyk|student)\w*"
    r"|\bstaz\w* pracy\b"
)
_WARSAW = re.compile(r"\b(warsaw|warszawa|warszawie|warszawy|varsovia)\b")
# The whole country and no city, as in 'Poland, Multiple Locations': Warsaw may be one of them.
_ALL_OF_POLAND = re.compile(r"(?:^|/) ?(?:poland|polska)(?:,? multiple locations)*(?=$| ?/)")
_REMOTE = re.compile(r"\b(remote|remotely|zdaln\w+|home office)\b")
_POLAND_OR_WIDER = re.compile(
    r"\b(poland|polska|pl|europe|european union|eu|emea|eea|worldwide|anywhere|global)\b"
)


def is_internship_title(title: str) -> bool:
    """Also a job that is meant for students beside their studies."""
    text = normalize(title)
    if _RUNS_PROGRAMME.search(text):
        return False
    is_for_students = _STUDENT.search(text) and not (
        _ABOUT_STUDENTS.search(text) or _WITH_EXPERIENCE.search(text)
    )
    return bool(_INTERNSHIP.search(text) or is_for_students)


def in_warsaw(location: str) -> bool:
    return bool(_WARSAW.search(normalize(location)))


def without_warsaw(text: str, instead: str) -> str:
    return _WARSAW.sub(instead, normalize(text))


def mentions_remote(text: str) -> bool:
    return bool(_REMOTE.search(normalize(text)))


def is_reachable(job: Job, accept_remote: bool) -> bool:
    """In Warsaw, or remote and open to people in Poland."""
    if in_warsaw(job.location) or _ALL_OF_POLAND.search(normalize(job.location)):
        return True
    # Some sources mark hybrid work as remote too, but its office has to be in Warsaw.
    if not (accept_remote and job.is_remote) or job.workplace in {"hybrid", "office"}:
        return False
    region = _REMOTE.sub(" ", normalize(job.location))
    has_region = bool(re.search(r"[a-z]", region))
    return not has_region or bool(_POLAND_OR_WIDER.search(region))


def passes(job: Job, accept_remote: bool) -> bool:
    return is_internship_title(job.title) and is_reachable(job, accept_remote)
