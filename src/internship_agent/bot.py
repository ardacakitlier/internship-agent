"""The conversation: offers internships, shows the exact email, and drafts it on a button press.

It never sends an email, and it never names a recipient. The student looks the address up in the
official listing, types it into Gmail and sends the email there, alone and by hand.
"""

import html
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import make_msgid

from .application_method import Method
from .cv import not_in_profile
from .cv_check import contact_problem
from .cv_files import ChosenCv, CvFiles
from .draft_check import FOR_A_FORM, Checked, check_draft, check_listing, way_to_apply
from .drafts import DraftBox, DraftError, GmailDraft, OutcomeUnknown
from .errors import AssistantError, explain
from .gmail import page_of
from .identity import FIRST_PARTY, revision
from .message import (
    MessageError,
    body_of,
    build_message,
    content_hash,
    letter_language,
    sign,
    without_signature,
)
from .models import Letter, MailProblem, ReplyKind, Stage
from .planner import Planner
from .profile import Profile
from .replies import is_news
from .rules import Assistant, RuleAssistant
from .store import Draft, Store, StoredJob
from .telegram import LONGEST_MESSAGE, Button, Chat, Event, TelegramError
from .texts import Texts
from .workplace import place_of

_MOST_CHOICES = 20
# What each button records. None: the company has not decided yet.
_STAGES: dict[str, Stage | None] = {
    "interview": "interview",
    "joboffer": "job_offer",
    "rejection": "rejection",
    "waiting": None,
}
# The answers to "is it there?". The first two are about an email of an older version.
_FOUND_OR_NOT = {"insent", "notsent", "indrafts", "notindrafts"}


def _esc(value: str) -> str:
    return html.escape(value, quote=False)


def _attached(message: EmailMessage) -> bytes:
    """The CV in it, as the company would get it."""
    (file,) = message.iter_attachments()
    return bytes(file.get_content())


class Bot:
    def __init__(
        self,
        chat: Chat,
        store: Store,
        profile: Profile,
        assistant: Assistant,
        drafts: DraftBox,
        cvs: CvFiles,
        search: Callable[[], None],
        run_at: str | None,
        usage: Callable[[], str] | None = None,
    ) -> None:
        self._chat = chat
        self._store = store
        self._profile = profile
        self._assistant = assistant
        self._drafts = drafts
        self._cvs = cvs
        self._search = search
        self._run_at = run_at
        self._usage = usage
        self._text = Texts(profile.message_language)
        self.planner = Planner(chat, store, profile, self._text)
        self._asked: set[int] = set()  # About these drafts, since the program started.

    def offer(self, stored: StoredJob) -> None:
        buttons = [
            Button(self._text("apply"), f"apply:{stored.id}"),
            Button(self._text("skip"), f"skip:{stored.id}"),
        ]
        self._chat.send(self.card(stored), [buttons])

    def card(self, stored: StoredJob) -> str:
        job, decision = stored.job, stored.decision
        assert decision is not None, "only assessed jobs are offered"
        # Two openings can share a title, and then the team tells them apart.
        where = " · ".join(part for part in (job.company or job.source, job.team) if part)
        lines = [f"<b>{_esc(job.title)}</b>", _esc(where)]
        lines.append(f"{self._text('score')}: <b>{decision.score}/100</b>")
        if decision.eligibility:
            lines.append(self._text(f"may_apply_{decision.eligibility}"))
        lines.append(self._travel_line(stored))
        if decision.by_rules:
            lines.append(self._text("by_rules"))
        lines += [f"➕ {_esc(reason)}" for reason in decision.pros]
        lines += [f"➖ {_esc(reason)}" for reason in decision.cons]
        lines.append(self._link(stored))
        return "\n".join(lines)

    def _link(self, stored: StoredJob, key: str = "open") -> str:
        return f'<a href="{html.escape(stored.job.url)}">{self._text(key)}</a>'

    def _about(self, stored: StoredJob) -> str:
        """Which listing a message is about, with its link in the text, where it always stays."""
        job = stored.job
        place = self._text("remote") if job.is_remote else job.location
        # A search engine can link to a copy. What counts is what the company itself says.
        key = "open_official" if job.source in FIRST_PARTY else "open_copy"
        return (
            f"<b>{_esc(job.title)}</b>, {_esc(job.company or job.source)}\n"
            f"📍 {_esc(place or self._text('place_unknown'))}\n{self._link(stored, key)}"
        )

    def _own_buttons(self, stored: StoredJob) -> list[Button]:
        """For what the student does alone: look at the listing, and say that it is done."""
        return [
            Button(self._text("open"), url=stored.job.url),
            Button(self._text("applied_myself"), f"manual:{stored.id}"),
        ]

    def _travel_line(self, stored: StoredJob) -> str:
        decision = stored.decision
        place = place_of(stored.job, decision)
        if place == "remote":
            return self._text("remote")
        parts = [self._text("commute_unknown")]
        if decision and decision.commute_minutes is not None:
            key = "commute" if decision.commute_is_exact else "commute_centre"
            parts = [self._text(key, minutes=decision.commute_minutes)]
            if decision.commute_is_exact and decision.campus_minutes is not None:
                parts.append(self._text("commute_campus", minutes=decision.campus_minutes))
        if place == "hybrid":
            days = decision.office_days if decision else None
            parts.append(self._text("hybrid_days", count=days) if days else self._text("hybrid"))
        return ", ".join(parts)

    def handle(self, event: Event) -> None:
        if event.action:
            name, _, number = event.action.partition(":")
            stored = self._store.job(int(number)) if number.isdigit() else None
            if stored:
                self._press(name, stored, event.message_id)
        elif event.reply_to is not None:
            if not self.planner.answer(event.reply_to, event.text):
                self._revise(event.reply_to, event.text)
        else:
            self._command(event.text.strip().lower())

    def _command(self, text: str) -> None:
        if text in {"/ara", "/search"}:
            self._chat.send(self._text("searching"))
            self._search()
        elif text in {"/durum", "/status"}:
            counts = self._store.count_by_status()
            names = ("offered", "applied", "skipped", "rejected")
            undecided = sum(
                1 for job in self._store.open_jobs() if job.decision and not job.decision.keep
            )
            numbers = {name: counts.get(name, 0) for name in names}
            stages = self._store.count_stages()
            self._chat.send(
                self._text(
                    "status",
                    undecided=undecided,
                    interviews=stages.get("interview", 0),
                    job_offers=stages.get("job_offer", 0),
                    rejections=stages.get("rejection", 0),
                    **numbers,
                )
            )
        elif text in {"/basvurular", "/başvurular", "/applications"}:
            applied = self._store.applied_jobs(_MOST_CHOICES)
            self._choose(applied, self._text("track_list" if applied else "track_none"))
        elif text in {"/takvim", "/calendar"}:
            self.planner.show_days()
        elif text in {"/kullanim", "/kullanım", "/usage"} and self._usage:
            self._chat.send(_esc(self._usage()))
        else:
            self._help()

    def _help(self) -> None:
        key = "search_daily" if self._run_at else "search_on_request"
        self._chat.send(self._text("help", schedule=self._text(key, run_at=self._run_at)))

    def _press(self, name: str, stored: StoredJob, message_id: int) -> None:
        draft = self._store.draft(stored.id)
        is_unclear = draft is not None and draft.is_unclear
        if name in _STAGES or name in {"track", "noted"}:
            self._track(name, stored, message_id)
        elif name == "plan":
            self.planner.show(stored)
        elif name == "unplan":
            self.planner.cancel(message_id)
        elif name in _FOUND_OR_NOT:
            self._settle(stored, name, message_id)
        elif is_unclear and name in {"gmail", "send", "apply", "skip"}:
            self._ask_if_there(stored)
        elif name in {"gmail", "send"}:
            # 'send' stands under messages of older versions. No approval from there fits any more,
            # so it only shows a new preview.
            self._create_draft(stored, message_id)
        elif stored.status != "offered":
            self._chat.send(self._text("already_handled"))
        elif name == "apply" and draft is not None and draft.status == "created":
            self._show_created(stored, draft)
        elif name == "apply":
            self._prepare(stored)
        elif name == "cv":
            self._show_cv(stored, message_id)
        elif name == "skip":
            self._skip(stored, message_id)
        elif name == "cancel":
            is_cancelled = self._store.cancel_draft(stored.id, message_id)
            self._chat.remove_buttons(message_id)
            self._chat.send(self._text("cancelled" if is_cancelled else "already_handled"))
        elif name == "manual":
            self._store.mark_applied(stored.id, "manual")
            self._chat.remove_buttons(message_id)
            self._chat.send(f"{self._text('marked_applied')}\n{self._about(stored)}")

    def _skip(self, stored: StoredJob, message_id: int) -> None:
        draft = self._store.draft(stored.id)
        self._store.skip_job(stored.id)
        self._chat.remove_buttons(message_id)
        if draft and draft.message_id:
            self._chat.remove_buttons(draft.message_id)
        is_in_gmail = draft is not None and draft.status == "created"
        self._chat.send(self._text("skipped_with_draft" if is_in_gmail else "skipped"))

    def _prepare(
        self, stored: StoredJob, previous: Letter | None = None, request: str = ""
    ) -> None:
        """Write or rewrite the letter, then show it."""
        # Checked first, because a letter that is of no use still costs money.
        checked = check_listing(stored, self._store.listing_state(stored.id))
        if checked.mismatch and checked.mismatch not in FOR_A_FORM:
            text = f"{self._why_not(checked)}\n\n{self._about(stored)}"
            self._chat.send(text, [self._own_buttons(stored)])
            return
        if not checked.mismatch:
            try:
                blank = Letter(subject="", body="")
                self._email(stored, blank, self._cvs.chosen_for(stored.id))
            except MessageError as error:
                self._chat.send(self._text("cv_problem", error=_esc(str(error))))
                return
        self._chat.send(self._text("writing"))
        language, warning = letter_language(stored.assessment, self._profile), ""
        try:
            letter = self._assistant.write_letter(
                stored.job, self._profile, language, previous, request
            )
        except AssistantError as error:
            reason = explain(error, self._text)
            if previous:
                letter, warning = previous, self._text("not_revised", error=reason)
            else:
                letter = RuleAssistant().write_letter(stored.job, self._profile, language)
                warning = self._text("template_used", error=reason)
        self._show(stored, letter, warning)

    def _email(self, stored: StoredJob, letter: Letter, cv: ChosenCv) -> EmailMessage:
        """An email without a recipient.

        Raises MessageError when the CV is missing, empty, not the file that was saved, or not about
        this student at these addresses. The bytes that are looked at are those in the email.
        """
        body = sign(letter, self._profile, letter_language(stored.assessment, self._profile))
        message = build_message(self._profile, letter.subject, body, cv.path)
        if cv.version and not self._cvs.is_usable(cv.version, _attached(message)):
            raise MessageError(self._text("cv_not_as_saved", number=cv.version.id))
        if problem := contact_problem(_attached(message), self._profile):
            found = ", ".join(self._text(f"cv_part_{part}") for part in problem.found)
            said = self._text(f"cv_{problem.name}_bad", found=found)
            raise MessageError(f"{said}. {self._text('cv_fix')}")
        return message

    def _approval(self, stored: StoredJob, message: EmailMessage) -> str:
        """What a press agrees to: this email, for this listing as it is written today, and whether
        it goes to Gmail.
        """
        way = "file" if self._drafts.is_test else "gmail"
        return f"{way}:{stored.id}:{revision(stored.job)}:{content_hash(message)}"

    def _check(self, stored: StoredJob, letter: Letter, cv: ChosenCv) -> Checked:
        listing = self._store.listing_state(stored.id)
        others = self._store.other_jobs(stored.id)
        return check_draft(stored, listing, letter, cv, self._profile, others)

    def _why_not(self, checked: Checked) -> str:
        return self._text(f"no_draft_{checked.mismatch}", name=_esc(checked.name))

    def _show(self, stored: StoredJob, letter: Letter, warning: str = "") -> None:
        """Show exactly what the draft would hold, and remember it.

        A warning stands in the same message, so it cannot be missed before pressing the button.
        When something does not belong together, the letter is shown without that button.
        """
        # A search in another program can have brought a new text while the letter was written.
        stored = self._store.job(stored.id) or stored
        if self._store.was_edited_since(stored.id, "offered"):
            edited = self._text("listing_edited")
            warning = f"{warning}\n\n{edited}" if warning else edited
        unknown = not_in_profile(f"{letter.subject}\n{letter.body}", self._profile, stored.job)
        if unknown:
            claims = self._text("letter_claims", names=", ".join(unknown))
            warning = f"{warning}\n\n{claims}" if warning else claims
        cv = self._cvs.chosen_for(stored.id)
        checked = self._check(stored, letter, cv)
        buttons: list[list[Button]] = []
        approval = None
        if not checked.mismatch:
            try:
                message = self._email(stored, letter, cv)
            except MessageError as error:
                self._chat.send(self._text("cv_problem", error=_esc(str(error))))
                return
            preview = self._email_preview(message, cv, way_to_apply(stored))
            approval = self._approval(stored, message)
            create = self._text("save_trial" if self._drafts.is_test else "create_draft")
            buttons += [
                [Button(self._text("show_cv"), f"cv:{stored.id}")],
                [
                    Button(create, f"gmail:{stored.id}"),
                    Button(self._text("cancel"), f"cancel:{stored.id}"),
                ],
            ]
        else:
            language = letter_language(stored.assessment, self._profile)
            body = self._without_signature(sign(letter, self._profile, language))
            preview = f"{self._chosen(cv)}\n\n{self._why_not(checked)}\n\n{body}"
        buttons.append(self._own_buttons(stored))
        preview = f"{self._about(stored)}\n\n{preview}"
        if warning:
            preview = f"{_esc(warning)}\n\n{preview}"
        can_revise = not isinstance(self._assistant, RuleAssistant)
        preview += f"\n\n<i>{self._text('revise_hint' if can_revise else 'template_hint')}</i>"
        if len(preview) > LONGEST_MESSAGE:
            error_text = "the letter is too long to show in one message"
            self._chat.send(self._text("letter_failed", error=error_text))
        elif not self._store.save_draft(stored.id, letter, approval):
            self._chat.send(self._text("already_handled"))
        else:
            self._store.link_draft_message(stored.id, self._chat.send(preview, buttons))

    def _email_preview(self, message: EmailMessage, cv: ChosenCv, method: Method) -> str:
        """Built from the finished email, so it cannot show something else than the draft holds."""
        return (
            f"<b>{self._text('preview_test' if self._drafts.is_test else 'preview_gmail')}</b>\n"
            f"{self._text(f'method_{method}')}\n"
            f"{self._text('no_recipient')}\n"
            f"{self._text('subject')}: {_esc(str(message['Subject']))}\n"
            f"{self._chosen(cv, len(_attached(message)))}\n\n"
            f"{self._without_signature(body_of(message))}"
        )

    def _chosen(self, cv: ChosenCv, size: int | None = None) -> str:
        """Which CV goes with this application. The full name of the file names the student, and
        this goes through Telegram.
        """
        file = f"CV{cv.path.suffix}"
        if size is not None:
            file += f" ({max(1, round(size / 1024))} KB)"
        key = "cv_for_listing" if cv.is_for_listing else "cv_version" if cv.version else "cv_own"
        version = self._text(key, number=cv.version.id if cv.version else None)
        return f"{self._text('chosen_cv')}: {file}, {version}"

    def _without_signature(self, text: str) -> str:
        letter = _esc(without_signature(text, self._profile))
        return f"{letter}\n<i>{self._text('signature_hidden')}</i>"

    def _show_cv(self, stored: StoredJob, message_id: int) -> None:
        """The file that this preview names, before anything is approved. It goes only to this chat,
        and only when the student asks for it.
        """
        draft = self._store.draft(stored.id)
        if draft is None or draft.message_id != message_id:
            self._chat.send(self._text("already_handled"))
            return
        cv = self._cvs.chosen_for(stored.id)
        try:
            message = self._email(stored, draft.letter, cv)
        except MessageError as error:
            self._chat.send(self._text("cv_problem", error=_esc(str(error))))
            return
        if not draft.shows(self._approval(stored, message)):
            self._show_changed(stored, draft, message_id)
            return
        (file,) = message.iter_attachments()
        name = file.get_filename() or cv.path.name
        self._chat.send_file(name, _attached(message), self._text("cv_shown"))

    def _show_changed(self, stored: StoredJob, draft: Draft, message_id: int) -> None:
        """What was agreed to is not what the draft would hold now, so that needs its own yes."""
        self._chat.remove_buttons(message_id)
        self._chat.send(self._text("content_changed"))
        self._show(stored, draft.letter)

    def _revise(self, message_id: int, request: str) -> None:
        draft = self._store.draft_by_message(message_id)
        stored = self._store.job(draft.job_id) if draft else None
        if draft is None or stored is None or not request:
            self._help()
        elif draft.status == "created" and stored.status == "offered":
            self._show_created(stored, draft)  # From now on it is changed in Gmail.
        elif draft.status not in {"draft", "failed"} or stored.status != "offered":
            self._chat.send(self._text("already_handled"))
        else:
            self._chat.remove_buttons(message_id)
            self._prepare(stored, draft.letter, request)

    def _create_draft(self, stored: StoredJob, message_id: int) -> None:
        draft = self._store.draft(stored.id)
        if draft is None:
            return
        if stored.status != "offered":
            self._chat.send(self._text("already_handled"))
            return
        if draft.status == "created":  # There is never a second one for a listing.
            self._show_created(stored, draft)
            return
        cv = self._cvs.chosen_for(stored.id)
        # Again, because the listing can have closed since the preview.
        if self._check(stored, draft.letter, cv).mismatch:
            if draft.status != "cancelled" and draft.message_id == message_id:
                self._show_changed(stored, draft, message_id)
            else:
                self._chat.send(self._text("already_handled"))
            return
        try:
            # The CV is read once. The bytes that are checked are the bytes that the draft gets.
            message = self._email(stored, draft.letter, cv)
            version = cv.version or self._cvs.keep_own(_attached(message))
        except MessageError as error:
            self._chat.send(self._text("create_failed", error=_esc(str(error))))
            return
        except OSError as error:
            problem = f"no copy of the CV could be saved ({type(error).__name__})"
            self._chat.send(self._text("create_failed", error=_esc(problem)))
            return
        # An answer may name this id. The library would take the name of this computer into it.
        message["Message-ID"] = make_msgid(domain=self._profile.email.rpartition("@")[2])
        approval = self._approval(stored, message)
        claim = self._store.claim_draft(
            stored.id, message_id, approval, message["Message-ID"], version.id
        )
        if claim == "changed":
            self._show_changed(stored, draft, message_id)
        elif claim == "repeated":
            self._chat.send(self._text("saved_already"))
        elif claim == "claimed":
            self._hand_over(stored, message, message_id)
        elif claim == "unclear":
            self._ask_if_there(stored)
        else:
            self._chat.send(self._text("already_handled"))

    def _hand_over(self, stored: StoredJob, message: EmailMessage, message_id: int) -> None:
        """Only for a claimed draft. Nobody but the student gets anything from it."""
        try:
            made = self._drafts.create(message)
        except DraftError as error:
            self._store.set_draft_status(stored.id, "failed", error.problem)
            reason = self._text(f"draft_{error.problem}")
            self._chat.send(self._text("create_failed", error=reason))
            return
        except OutcomeUnknown:
            self._store.set_draft_status(stored.id, "unclear")
            self._chat.remove_buttons(message_id)
            self._ask_if_there(stored)
            return
        if not isinstance(made, GmailDraft):
            # Test mode: keep the letter. A draft in Gmail takes a new preview later.
            self._store.mark_tested(stored.id)
            # Without the folders above it: they name the student, and this goes through Telegram.
            place = f"{made.parent.name}/{made.name}"
            self._chat.send(self._text("dry_run", path=_esc(place)))
            return
        self._store.mark_created(stored.id, made.id, made.message_id, made.is_confirmed)
        self._chat.remove_buttons(message_id)
        self._show_created(stored, self._store.draft(stored.id))

    def _show_created(self, stored: StoredJob, draft: Draft | None) -> None:
        """A draft is no application. The student opens it, sends it, and says so here.

        The warnings come from the database, so they stand here however often this is shown.
        """
        method = self._text(f"method_{way_to_apply(stored)}")
        text = f"{self._text('draft_created')}\n\n{self._about(stored)}\n{method}"
        if draft is None or not draft.is_confirmed:
            text += f"\n\n{self._text('draft_not_checked')}"
        is_listed = self._store.listing_state(stored.id) == "listed"
        if not is_listed or self._store.was_edited_since(stored.id, "created"):
            text += f"\n\n{self._text('draft_outdated')}"
        open_it = Button(
            self._text("open_draft"), url=page_of(draft.gmail_message if draft else None)
        )
        self._chat.send(text, [[open_it], self._own_buttons(stored)])

    def report_reply(self, kind: ReplyKind, jobs: list[StoredJob]) -> int | None:
        """Says which application was answered and what the answer looks like, not what it says.

        Returns the message when it asks the student for the new stage of one application.
        """
        first = jobs[0]
        company = _esc(first.job.company or first.job.source)
        if len(jobs) > 1:
            self._choose(jobs, self._text("reply_which", company=company))
            return None
        about = {"title": _esc(first.job.title), "company": company}
        change = Button(self._text("stage_change"), f"track:{first.id}")
        nothing = Button(self._text("nothing_new"), f"noted:{first.id}")
        if not is_news(kind, first.stage):
            stage = self._text(f"stage_{first.stage}")
            self._chat.send(self._text("reply_more", **about, stage=stage), [[change]])
            return None
        if kind == "received":
            self._chat.send(self._text("reply_received", **about), [[change]])
            return None
        if kind == "undelivered":
            return self._chat.send(self._text("reply_undelivered", **about), [[nothing]])
        text = self._text("reply", **about, guess=self._text(f"reply_{kind}"))
        return self._chat.send(text, [*self._stage_buttons(first), [nothing]])

    def _choose(self, jobs: list[StoredJob], question: str) -> None:
        def label(stored: StoredJob) -> str:
            return " · ".join(part for part in (stored.job.title, stored.job.company) if part)

        self._chat.send(question, [[Button(label(job), f"track:{job.id}")] for job in jobs])

    def _stage_buttons(self, stored: StoredJob) -> list[list[Button]]:
        return [
            [
                Button(self._text("stage_interview"), f"interview:{stored.id}"),
                Button(self._text("stage_job_offer"), f"joboffer:{stored.id}"),
                Button(self._text("stage_rejection"), f"rejection:{stored.id}"),
            ]
        ]

    def _track(self, name: str, stored: StoredJob, message_id: int) -> None:
        """How an application went on. Only a press of the student changes that."""
        title = _esc(stored.job.title)
        if stored.status != "applied":
            self._chat.send(self._text("already_handled"))
        elif name == "track":
            waiting = Button(self._text("stage_waiting"), f"waiting:{stored.id}")
            text = self._text(
                "track_one",
                title=title,
                company=_esc(stored.job.company or stored.job.source),
                stage=self._text(f"stage_{stored.stage or 'waiting'}"),
            )
            self._chat.send(text, [*self._stage_buttons(stored), [waiting]])
        elif name == "noted":
            self._store.settle_replies(stored.id, message_id)
            self._chat.remove_buttons(message_id)
            self._chat.send(self._text("noted"))
        else:
            stage = _STAGES[name]
            self._store.set_stage(stored.id, stage, message_id)
            self._chat.remove_buttons(message_id)
            change = Button(self._text("stage_change"), f"track:{stored.id}")
            text = self._text(
                "stage_saved", title=title, stage=self._text(f"stage_{stage or 'waiting'}")
            )
            self._chat.send(text, [[change]])
            if stage == "interview":
                self.planner.show(stored)

    def ask_about_unclear(self) -> None:
        """Once after every start, until the student has answered."""
        problem: TelegramError | None = None
        for stored in self._store.unclear_drafts():
            if stored.id not in self._asked:
                try:
                    self._ask_if_there(stored)
                except TelegramError as error:
                    problem = error  # The others may still get through.
        if problem:
            raise problem

    def _ask_if_there(self, stored: StoredJob) -> None:
        draft = self._store.draft(stored.id)
        # An email that an older version tried to send is looked for in another place.
        is_email = draft is not None and draft.status == "unconfirmed"
        yes, no = ("insent", "notsent") if is_email else ("indrafts", "notindrafts")
        buttons = [
            Button(self._text(f"is_{yes}"), f"{yes}:{stored.id}"),
            Button(self._text("not_there"), f"{no}:{stored.id}"),
        ]
        question = self._text("send_unclear" if is_email else "draft_unclear")
        self._chat.send(f"{question}\n\n{self._about(stored)}", [buttons])
        self._asked.add(stored.id)

    def _settle(self, stored: StoredJob, answer: str, message_id: int) -> None:
        """The student looked into Gmail. Even if nothing is there, only a new press acts again."""
        self._asked.discard(stored.id)
        draft = self._store.draft(stored.id)
        self._chat.remove_buttons(message_id)
        is_about_email = answer in {"insent", "notsent"}
        if (
            draft is None
            or not draft.is_unclear
            or is_about_email != (draft.status == "unconfirmed")
        ):
            self._chat.send(self._text("already_handled"))
        elif answer == "insent":
            self._store.mark_applied(stored.id, "sent", "in_sent")
            self._chat.send(self._text("confirmed_sent"))
        elif answer == "indrafts":
            self._store.mark_created(stored.id, None, None)
            self._show_created(stored, self._store.draft(stored.id))
        else:
            problem: MailProblem = "not_in_sent" if is_about_email else "not_in_drafts"
            self._store.set_draft_status(stored.id, "failed", problem)
            self._chat.send(self._text("confirmed_missing"))
            self._show(stored, draft.letter)
