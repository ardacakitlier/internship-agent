"""The skills page: what open listings ask for, what the student has, and what is worth learning.

Counted from the listings that nothing else rules out. A listing that needs fluent Polish or is too
far away does not become possible with one more skill.
"""

from collections import defaultdict
from collections.abc import Iterator, Sequence

from ..profile import Profile
from ..skills import Need, StudentSkills, bases_of, kind_of
from . import schemas
from .queries import JobRow

_MOST_TO_LEARN = 5


def skills_view(rows: Sequence[JobRow], profile: Profile) -> schemas.SkillsView:
    student = StudentSkills(profile.skills)
    asked = {row.stored.id: student.needs(row.stored.job) for row in rows}
    named = {job_id: needs for job_id, needs in asked.items() if needs}
    wanted = _wanted(named, student)
    listed = {job_id for skill in wanted for job_id in (*skill.required_in, *skill.optional_in)}
    return schemas.SkillsView(
        jobs=len(rows),
        without_skills=len(rows) - len(named),
        nothing_missing=sum(
            all(need.yours or need.is_optional for need in needs) for needs in named.values()
        ),
        wanted=wanted,
        learn=list(_worth_learning(named, student, profile)),
        not_asked_for=student.not_among({skill.name for skill in wanted}),
        listings=[
            schemas.NamedListing(
                job_id=row.stored.id, title=row.stored.job.title, company=row.stored.job.company
            )
            for row in rows
            if row.stored.id in listed
        ],
    )


def _wanted(named: dict[int, list[Need]], student: StudentSkills) -> list[schemas.WantedSkill]:
    required: dict[str, list[int]] = defaultdict(list)
    optional: dict[str, list[int]] = defaultdict(list)
    for job_id, needs in named.items():
        for need in needs:  # the required ones come first
            for name in need.options:
                if job_id not in required[name] and job_id not in optional[name]:
                    (optional if need.is_optional else required)[name].append(job_id)
    skills = [
        schemas.WantedSkill(
            name=name,
            kind=kind_of(name),
            yours=student.covering(name),
            jobs=len(required[name]) + len(optional[name]),
            required_in=required[name],
            optional_in=optional[name],
        )
        for name in required
    ]
    return sorted(skills, key=lambda one: (-one.jobs, -len(one.required_in), one.name.lower()))


def _worth_learning(
    named: dict[int, list[Need]], student: StudentSkills, profile: Profile
) -> Iterator[schemas.LearningStep]:
    """One after the other: each time the most useful skill, as if those before were learned.

    So of 'Power BI or Tableau' only one is suggested. A listing in which nothing else is missing
    counts twice.
    """
    project = profile.projects[0].name if profile.projects else None
    open_needs = {
        job_id: [need for need in needs if need.yours is None] for job_id, needs in named.items()
    }
    for _ in range(_MOST_TO_LEARN):
        steps = [
            _step(name, open_needs, student, project)
            for name in {
                name for needs in open_needs.values() for need in needs for name in need.options
            }
        ]
        if not steps:
            return
        best = min(steps, key=_usefulness)
        yield best
        learned = {best.name, *bases_of(best.name)}
        open_needs = {
            job_id: [need for need in needs if learned.isdisjoint(need.options)]
            for job_id, needs in open_needs.items()
        }


def _step(
    name: str, open_needs: dict[int, list[Need]], student: StudentSkills, project: str | None
) -> schemas.LearningStep:
    missing_in, optional_in, completes = 0, 0, []
    learned = {name, *bases_of(name)}  # FastAPI comes with Python
    accepted: list[set[str]] = []
    for job_id, needs in open_needs.items():
        met = [need for need in needs if name in need.options]
        accepted += [set(need.options) for need in met]
        required = [need for need in needs if not need.is_optional]
        if any(need in required for need in met):
            missing_in += 1
            if not any(learned.isdisjoint(need.options) for need in required):
                completes.append(job_id)
        elif met:
            optional_in += 1
    return schemas.LearningStep(
        name=name,
        kind=kind_of(name),
        missing_in=missing_in,
        optional_in=optional_in,
        completes=completes,
        alternatives=sorted(set.intersection(*accepted) - {name}, key=str.lower),
        builds_on=list(dict.fromkeys(filter(None, map(student.covering, bases_of(name))))),
        project=project,
    )


def _usefulness(step: schemas.LearningStep) -> tuple[int, int, bool, str]:
    points = step.missing_in + len(step.completes)
    return -points, -step.optional_in, not step.builds_on, step.name.lower()
