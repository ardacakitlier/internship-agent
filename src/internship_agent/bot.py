"""The conversation: offers internships, shows the exact email, sends only on a button press."""

import html
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import make_msgid

from .cv import not_in_profile
from .cv_files import ChosenCv, CvFiles
from .errors import AssistantError, explain
from .mailer import (
    DeliveryUnknown,
    Mailer,
    MailError,
    body_of,
    build_message,
    content_hash,
    letter_language,
    sign,
)
from .models import Letter, ReplyKind, Stage
from .planner import Planner
from .profile import Profile
from .replies import is_news
from .rules import Assistant, RuleAssistant
from .store import Draft, Store, StoredJob
from .telegram import LONGEST_MESSAGE, Button, Chat, Event, TelegramError
from .text import find_application_email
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


def _esc(value: str) -> str:
    return html.escape(value, quote=False)


def _attached(message: EmailMessage) -> bytes:
    """The CV in it, as it is sent."""
    (file,) = message.iter_attachments()
    return bytes(file.get_content())


class Bot:
    def __init__(
        self,
        chat: Chat,
        store: Store,
        profile: Profile,
        assistant: Assistant,
        mailer: Mailer,
        cvs: CvFiles,
        search: Callable[[], None],
        run_at: str | None,
        usage: Callable[[], str] | None = None,
    ) -> None:
        self._chat = chat
        self._store = store
        self._profile = profile
        self._assistant = assistant
        self._mailer = mailer
        self._cvs = cvs
        self._search = search
        self._run_at = run_at
        self._usage = usage
        self._text = Texts(profile.message_language)
        self.planner = Planner(chat, store, profile, self._text)
        self._asked: set[int] = set()  # About these emails, since the program started.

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
        lines.append(f'<a href="{html.escape(job.url)}">{self._text("open")}</a>')
        return "\n".join(lines)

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
        may_be_out = draft is not None and draft.may_be_out
        if name in _STAGES or name in {"track", "noted"}:
            self._track(name, stored, message_id)
        elif name == "plan":
            self.planner.show(stored)
        elif name == "unplan":
            self.planner.cancel(message_id)
        elif name in {"insent", "notsent"}:
            self._settle(stored, is_sent=name == "insent", message_id=message_id)
        elif may_be_out and name in {"send", "apply", "skip"}:
            self._ask_if_sent(stored)
        elif name == "send":
            self._send(stored, message_id)
        elif stored.status != "offered":
            self._chat.send(self._text("already_handled"))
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
            self._chat.send(self._text("marked_applied"))

    def _skip(self, stored: StoredJob, message_id: int) -> None:
        draft = self._store.draft(stored.id)
        self._store.skip_job(stored.id)
        self._chat.remove_buttons(message_id)
        if draft and draft.message_id:
            self._chat.remove_buttons(draft.message_id)
        self._chat.send(self._text("skipped"))

    def _prepare(
        self, stored: StoredJob, previous: Letter | None = None, request: str = ""
    ) -> None:
        """Write or rewrite the letter, then show it."""
        # The recipient comes from the listing's text, never from the AI model.
        recipient = find_application_email(stored.job.description)
        if recipient:
            try:
                # Checked first, because a letter that cannot be sent still costs money.
                blank = Letter(subject="", body="")
                self._email(stored, recipient, blank, self._cvs.chosen_for(stored.id))
            except MailError as error:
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
        self._show(stored, recipient, letter, warning)

    def _email(
        self, stored: StoredJob, recipient: str, letter: Letter, cv: ChosenCv
    ) -> EmailMessage:
        """Raises MailError when the CV is missing, empty or damaged."""
        body = sign(letter, self._profile, letter_language(stored.assessment, self._profile))
        message = build_message(self._profile, recipient, letter.subject, body, cv.path)
        if cv.version and not self._cvs.is_usable(cv.version, _attached(message)):
            raise MailError(f"CV is damaged: {cv.path.name}")
        return message

    def _approval(self, message: EmailMessage) -> str:
        """What a press of Send agrees to: this email, and whether it really leaves."""
        return f"{'test' if self._mailer.is_test else 'real'}:{content_hash(message)}"

    def _show(
        self, stored: StoredJob, recipient: str | None, letter: Letter, warning: str = ""
    ) -> None:
        """Show exactly what would be sent and how, and remember both.

        A warning stands in the same message, so it cannot be missed before pressing Send.
        """
        unknown = not_in_profile(f"{letter.subject}\n{letter.body}", self._profile, stored.job)
        if unknown:
            claims = self._text("letter_claims", names=", ".join(unknown))
            warning = f"{warning}\n\n{claims}" if warning else claims
        if recipient:
            cv = self._cvs.chosen_for(stored.id)
            try:
                message = self._email(stored, recipient, letter, cv)
            except MailError as error:
                self._chat.send(self._text("cv_problem", error=_esc(str(error))))
                return
            preview, approval = self._email_preview(message, cv), self._approval(message)
            buttons = [
                [Button(self._text("show_cv"), f"cv:{stored.id}")],
                [
                    Button(self._text("send"), f"send:{stored.id}"),
                    Button(self._text("cancel"), f"cancel:{stored.id}"),
                ],
            ]
        else:
            language = letter_language(stored.assessment, self._profile)
            body = _esc(sign(letter, self._profile, language))
            preview, approval = f"{self._text('form_only')}\n\n{body}", None
            buttons = [
                [
                    Button(self._text("open"), url=stored.job.url),
                    Button(self._text("applied_myself"), f"manual:{stored.id}"),
                ]
            ]
        if warning:
            preview = f"{_esc(warning)}\n\n{preview}"
        can_revise = not isinstance(self._assistant, RuleAssistant)
        preview += f"\n\n<i>{self._text('revise_hint' if can_revise else 'template_hint')}</i>"
        if len(preview) > LONGEST_MESSAGE:
            error_text = "the letter is too long to show in one message"
            self._chat.send(self._text("letter_failed", error=error_text))
        elif not self._store.save_draft(stored.id, recipient, letter, approval):
            self._chat.send(self._text("already_handled"))
        else:
            self._store.link_draft_message(stored.id, self._chat.send(preview, buttons))

    def _email_preview(self, message: EmailMessage, cv: ChosenCv) -> str:
        """Built from the finished email, so it cannot show something else than what is sent."""
        files = [
            f"{file.get_filename()} ({max(1, round(len(file.get_content()) / 1024))} KB)"
            for file in message.iter_attachments()
        ]
        if cv.version:
            key = "cv_for_listing" if cv.is_for_listing else "cv_version"
            files.append(self._text(key, number=cv.version.id))
        return (
            f"<b>{self._text('preview_test' if self._mailer.is_test else 'preview_real')}</b>\n"
            f"{self._text('to')}: {_esc(str(message['To']))}\n"
            f"{self._text('subject')}: {_esc(str(message['Subject']))}\n"
            f"{self._text('attachment')}: {_esc(', '.join(files))}\n\n"
            f"{_esc(body_of(message).strip())}"
        )

    def _show_cv(self, stored: StoredJob, message_id: int) -> None:
        """The file that this preview names, before anything is approved. It goes only to this chat,
        and only when the student asks for it.
        """
        draft = self._store.draft(stored.id)
        if draft is None or draft.recipient is None or draft.message_id != message_id:
            self._chat.send(self._text("already_handled"))
            return
        cv = self._cvs.chosen_for(stored.id)
        try:
            message = self._email(stored, draft.recipient, draft.letter, cv)
        except MailError as error:
            self._chat.send(self._text("cv_problem", error=_esc(str(error))))
            return
        if not draft.shows(self._approval(message)):
            self._show_changed(stored, draft, message_id)
            return
        (file,) = message.iter_attachments()
        name = file.get_filename() or cv.path.name
        self._chat.send_file(name, _attached(message), self._text("cv_shown"))

    def _show_changed(self, stored: StoredJob, draft: Draft, message_id: int) -> None:
        """What was agreed to is not what would be sent now, so the new email needs its own yes."""
        self._chat.remove_buttons(message_id)
        self._chat.send(self._text("content_changed"))
        self._show(stored, draft.recipient, draft.letter)

    def _revise(self, message_id: int, request: str) -> None:
        draft = self._store.draft_by_message(message_id)
        stored = self._store.job(draft.job_id) if draft else None
        if draft is None or stored is None or not request:
            self._help()
        elif draft.status not in {"draft", "failed"} or stored.status != "offered":
            self._chat.send(self._text("already_handled"))
        else:
            self._chat.remove_buttons(message_id)
            self._prepare(stored, draft.letter, request)

    def _send(self, stored: StoredJob, message_id: int) -> None:
        draft = self._store.draft(stored.id)
        if draft is None or draft.recipient is None:
            return
        if stored.status != "offered":
            self._chat.send(self._text("already_handled"))
            return
        cv = self._cvs.chosen_for(stored.id)
        try:
            # The CV is read once. The bytes that are checked are the bytes that are sent.
            message = self._email(stored, draft.recipient, draft.letter, cv)
            version = cv.version or self._cvs.keep_own(_attached(message))
        except MailError as error:
            self._chat.send(self._text("send_failed", error=_esc(str(error))))
            return
        except OSError as error:
            problem = f"no copy of the CV could be saved ({type(error).__name__})"
            self._chat.send(self._text("send_failed", error=_esc(problem)))
            return
        # An answer names this id. The library would take the name of this computer into it.
        message["Message-ID"] = make_msgid(domain=self._profile.email.rpartition("@")[2])
        claim = self._store.claim_draft(
            stored.id, message_id, self._approval(message), message["Message-ID"], version.id
        )
        if claim == "changed":
            self._show_changed(stored, draft, message_id)
        elif claim == "repeated":
            self._chat.send(self._text("saved_already"))
        elif claim == "claimed":
            self._deliver(stored, message, message_id)
        elif claim == "unclear":
            self._ask_if_sent(stored)
        else:
            self._chat.send(self._text("already_handled"))

    def _deliver(self, stored: StoredJob, message: EmailMessage, message_id: int) -> None:
        """Only for a claimed draft."""
        try:
            saved_to = self._mailer.send(message)
        except MailError as error:
            self._store.set_draft_status(stored.id, "failed", error.problem)
            self._chat.send(self._text("send_failed", error=_esc(str(error))))
            return
        except DeliveryUnknown:
            self._store.set_draft_status(stored.id, "unconfirmed")
            self._chat.remove_buttons(message_id)
            self._ask_if_sent(stored)
            return
        if saved_to:
            # Test mode: keep the draft. Sending it for real later takes a new preview.
            self._store.mark_tested(stored.id)
            # Without the folders above it: they name the student, and this goes through Telegram.
            place = f"{saved_to.parent.name}/{saved_to.name}"
            self._chat.send(self._text("dry_run", path=_esc(place)))
            return
        self._store.mark_applied(stored.id, "sent")
        self._chat.remove_buttons(message_id)
        self._chat.send(self._text("sent", recipient=_esc(str(message["To"]))))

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

    def ask_about_unconfirmed(self) -> None:
        """Once after every start, until the student has answered."""
        problem: TelegramError | None = None
        for stored in self._store.unconfirmed_sends():
            if stored.id not in self._asked:
                try:
                    self._ask_if_sent(stored)
                except TelegramError as error:
                    problem = error  # The others may still get through.
        if problem:
            raise problem

    def _ask_if_sent(self, stored: StoredJob) -> None:
        draft = self._store.draft(stored.id)
        recipient = (draft.recipient if draft else None) or "?"
        buttons = [
            Button(self._text("is_in_sent"), f"insent:{stored.id}"),
            Button(self._text("not_in_sent"), f"notsent:{stored.id}"),
        ]
        text = self._text("send_unclear", title=_esc(stored.job.title), recipient=_esc(recipient))
        self._chat.send(text, [buttons])
        self._asked.add(stored.id)

    def _settle(self, stored: StoredJob, is_sent: bool, message_id: int) -> None:
        """The student looked into Sent. Even if nothing is there, only a new press sends."""
        self._asked.discard(stored.id)
        draft = self._store.draft(stored.id)
        self._chat.remove_buttons(message_id)
        if draft is None or not draft.may_be_out:
            self._chat.send(self._text("already_handled"))
        elif is_sent:
            self._store.mark_applied(stored.id, "sent", "in_sent")
            self._chat.send(self._text("confirmed_sent"))
        else:
            self._store.set_draft_status(stored.id, "failed", "not_in_sent")
            self._chat.send(self._text("confirmed_unsent"))
            self._show(stored, draft.recipient, draft.letter)
