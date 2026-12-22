"""The conversation: offers internships, shows the exact email, sends only on a button press."""

import html
from collections.abc import Callable
from pathlib import Path

from .assistant import Assistant, AssistantError
from .mailer import Mailer, MailError, attachment_name, build_message, sign
from .models import Letter
from .profile import Profile
from .store import Store, StoredJob
from .telegram import LONGEST_MESSAGE, Button, Chat, Event
from .text import find_application_email
from .texts import Texts

_POLISH_LETTER_LEVEL = 4  # B2: below that, a Polish letter would promise too much


def _esc(value: str) -> str:
    return html.escape(value, quote=False)


class Bot:
    def __init__(
        self,
        chat: Chat,
        store: Store,
        profile: Profile,
        assistant: Assistant,
        mailer: Mailer,
        cv: Path,
        search: Callable[[], None],
        run_at: str,
    ) -> None:
        self._chat = chat
        self._store = store
        self._profile = profile
        self._assistant = assistant
        self._mailer = mailer
        self._cv = cv
        self._search = search
        self._run_at = run_at
        self._text = Texts(profile.message_language)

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
        lines.append(self._travel_line(stored))
        lines += [f"➕ {_esc(reason)}" for reason in decision.pros]
        lines += [f"➖ {_esc(reason)}" for reason in decision.cons]
        lines.append(f'<a href="{html.escape(job.url)}">{self._text("open")}</a>')
        return "\n".join(lines)

    def _travel_line(self, stored: StoredJob) -> str:
        decision = stored.decision
        if stored.job.is_remote:
            return self._text("remote")
        if decision is None or decision.commute_minutes is None:
            return self._text("commute_unknown")
        key = "commute" if decision.commute_is_exact else "commute_centre"
        return self._text(key, minutes=decision.commute_minutes)

    def handle(self, event: Event) -> None:
        if event.action:
            name, _, number = event.action.partition(":")
            stored = self._store.job(int(number)) if number.isdigit() else None
            if stored:
                self._press(name, stored, event.message_id)
        elif event.reply_to is not None:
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
            self._chat.send(self._text("status", **{name: counts.get(name, 0) for name in names}))
        else:
            self._chat.send(self._text("help", run_at=self._run_at))

    def _press(self, name: str, stored: StoredJob, message_id: int) -> None:
        if name == "send":
            self._send(stored, message_id)
        elif stored.status != "offered":
            self._chat.send(self._text("already_handled"))
        elif name == "apply":
            draft = self._store.draft(stored.id)
            if draft and draft.status == "sending":
                self._chat.send(self._text("send_unclear"))
                return
            self._chat.send(self._text("writing"))
            self._prepare(stored)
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

    def _letter_language(self, stored: StoredJob) -> str:
        is_polish = stored.assessment is not None and stored.assessment.listing_language == "pl"
        speaks_it = self._profile.language_level("pl") >= _POLISH_LETTER_LEVEL
        return "pl" if is_polish and speaks_it else "en"

    def _prepare(
        self, stored: StoredJob, previous: Letter | None = None, request: str = ""
    ) -> None:
        """Write or rewrite the letter, then show exactly what would be sent."""
        language = self._letter_language(stored)
        # The recipient comes from the listing's text, never from the AI model.
        recipient = find_application_email(stored.job.description)
        try:
            letter = self._assistant.write_letter(
                stored.job, self._profile, language, previous, request
            )
            preview = self._preview(letter, language, recipient)
            if len(preview) > LONGEST_MESSAGE:
                raise AssistantError("the letter is too long to show in one message")
        except AssistantError as error:
            self._chat.send(self._text("letter_failed", error=_esc(str(error))))
            return
        if not self._store.save_draft(stored.id, recipient, letter):
            self._chat.send(self._text("already_handled"))
            return
        if recipient:
            buttons = [
                Button(self._text("send"), f"send:{stored.id}"),
                Button(self._text("cancel"), f"cancel:{stored.id}"),
            ]
        else:
            buttons = [
                Button(self._text("open"), url=stored.job.url),
                Button(self._text("applied_myself"), f"manual:{stored.id}"),
            ]
        self._store.link_draft_message(stored.id, self._chat.send(preview, [buttons]))

    def _preview(self, letter: Letter, language: str, recipient: str | None) -> str:
        body = _esc(sign(letter, self._profile, language))
        if recipient is None:
            return f"{self._text('form_only')}\n\n{body}\n\n<i>{self._text('revise_hint')}</i>"
        return (
            f"<b>{self._text('preview')}</b>\n"
            f"{self._text('to')}: {_esc(recipient)}\n"
            f"{self._text('subject')}: {_esc(letter.subject)}\n"
            f"{self._text('attachment')}: {_esc(attachment_name(self._profile, self._cv))}\n\n"
            f"{body}\n\n<i>{self._text('revise_hint')}</i>"
        )

    def _revise(self, message_id: int, request: str) -> None:
        draft = self._store.draft_by_message(message_id)
        stored = self._store.job(draft.job_id) if draft else None
        if draft is None or stored is None or not request:
            self._chat.send(self._text("help", run_at=self._run_at))
        elif draft.status not in {"draft", "failed"} or stored.status != "offered":
            self._chat.send(self._text("already_handled"))
        else:
            self._chat.remove_buttons(message_id)
            self._chat.send(self._text("writing"))
            self._prepare(stored, draft.letter, request)

    def _send(self, stored: StoredJob, message_id: int) -> None:
        draft = self._store.draft(stored.id)
        if draft is None or draft.recipient is None:
            return
        claim = self._store.claim_draft(stored.id, message_id)
        if claim != "claimed":
            self._chat.send(self._text("send_unclear" if claim == "unclear" else "already_handled"))
            return
        try:
            body = sign(draft.letter, self._profile, self._letter_language(stored))
            message = build_message(
                self._profile, draft.recipient, draft.letter.subject, body, self._cv
            )
            saved_to = self._mailer.send(message)
        except MailError as error:
            self._store.set_draft_status(stored.id, "failed")
            self._chat.send(self._text("send_failed", error=_esc(str(error))))
            return
        if saved_to:
            # Test mode: keep the draft, so it can still be sent for real later.
            self._store.set_draft_status(stored.id, "draft")
            self._chat.send(self._text("dry_run", path=_esc(str(saved_to))))
            return
        self._store.mark_applied(stored.id, "sent")
        self._chat.remove_buttons(message_id)
        self._chat.send(self._text("sent", recipient=_esc(draft.recipient)))
