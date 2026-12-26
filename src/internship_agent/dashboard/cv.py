"""The CV page: the CV as it would be made now, what a program finds in it, and its versions.

It only looks. Versions are made and chosen on the command line, and sent from Telegram.
"""

from collections import defaultdict

from ..cv import CvDetails, CvDocument, Entry, advise, compose, short_address
from ..cv_check import check_cv
from ..cv_files import CvFiles, Plan, plan_cv
from ..cv_pdf import look_at
from ..profile import Profile
from ..settings import Settings
from ..skills import StudentSkills
from . import schemas
from .queries import JobRow, ReadOnlyStore
from .views import as_time


def cv_files(store: ReadOnlyStore, profile: Profile, settings: Settings) -> CvFiles:
    return CvFiles(store, settings.home / profile.cv_path, settings.cvs)


def cv_view(
    store: ReadOnlyStore,
    settings: Settings,
    profile: Profile,
    details: CvDetails,
    row: JobRow | None,
) -> schemas.CvView:
    files = cv_files(store, profile, settings)
    general = compose(profile, details)
    plan = plan_cv(profile, details, row.stored.job if row else None)
    advice = None
    if row:
        found = advise(general, row.stored.job, plan.needs, StudentSkills(profile.skills))
        advice = [schemas.CvAdvice.model_validate(one._asdict()) for one in found]
    return schemas.CvView(
        listing=_listing(row) if row else None,
        has_details=settings.cv_details.exists(),
        preview=_preview(plan),
        file=_file(files, profile, plan, general, row),
        advice=advice,
        versions=_versions(store, files),
        letters=[
            schemas.CvLetter(
                listing=_listing(one),
                state=one.application,
                changed_at=as_time(one.changed_at) if one.changed_at else None,
                cv_version=one.cv_id,
            )
            for one in store.letters()
        ],
        listings=[_listing(one) for one in store.open_matches()],
    )


def _listing(row: JobRow) -> schemas.NamedListing:
    job = row.stored.job
    return schemas.NamedListing(job_id=row.stored.id, title=job.title, company=job.company)


def _entry(entry: Entry) -> schemas.CvEntry:
    return schemas.CvEntry(
        title=entry.title,
        place=entry.place,
        when=entry.when,
        address=short_address(entry.url),
        text=entry.text,
        points=entry.points,
        skills=entry.skills,
    )


def _preview(plan: Plan) -> schemas.CvPreview:
    document, look = plan.document, look_at(plan.document)
    return schemas.CvPreview(
        name=document.name,
        title=document.title,
        contact=[one.kind for one in document.contact],
        summary=document.summary,
        education=_entry(document.education),
        experience=[_entry(one) for one in document.experience],
        projects=[_entry(one) for one in document.projects],
        skills=document.skills,
        languages=document.languages,
        certificates=document.certificates,
        consent=document.consent,
        pages=look.pages,
        left_out=list(plan.left_out),
        unprintable=look.unprintable,
    )


def _file(
    files: CvFiles, profile: Profile, plan: Plan, general: CvDocument, row: JobRow | None
) -> schemas.CvFile:
    chosen = files.chosen_for(row.stored.id if row else None)
    try:
        content = chosen.path.read_bytes()
    except OSError:
        content = b""
    can_be_sent = bool(content)
    if chosen.version:
        can_be_sent = files.is_usable(chosen.version, content)
    is_up_to_date = None
    if can_be_sent and chosen.version and chosen.version.kind == "studio":
        now = plan.document if chosen.is_for_listing else general
        is_up_to_date = chosen.version.key == now.key
    return schemas.CvFile(
        version=chosen.version.id if chosen.version else None,
        is_for_listing=chosen.is_for_listing,
        exists=can_be_sent,
        is_up_to_date=is_up_to_date,
        checks=[
            schemas.CvCheck.model_validate(check._asdict())
            for check in (check_cv(content, profile) if content else [])
        ],
    )


def _versions(store: ReadOnlyStore, files: CvFiles) -> list[schemas.CvVersionView]:
    in_use = files.chosen_for(None).version
    sent: dict[int, list[schemas.NamedListing]] = defaultdict(list)
    for use in store.cv_uses():
        if row := store.job_row(use.job_id):
            sent[use.cv_id].append(_listing(row))
    views = []
    for version in store.cvs():
        made_for = store.job_row(version.job_id) if version.job_id else None
        views.append(
            schemas.CvVersionView(
                number=version.id,
                kind=version.kind,
                saved_at=as_time(version.saved_at),
                pages=version.pages,
                listing=_listing(made_for) if made_for else None,
                is_in_use=version == in_use,
                exists=files.is_usable(version),
                sent_to=sent[version.id],
            )
        )
    return views
