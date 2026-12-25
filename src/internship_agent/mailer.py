"""Sends an approved application from the student's Gmail, or saves it to a file in test mode."""

import hashlib
import json
import mimetypes
import smtplib
from collections.abc import Buffer
from contextlib import suppress
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

from .models import Assessment, Letter, MailProblem
from .profile import Profile

_POLISH_LETTER_LEVEL = 4  # B2: below that, a Polish letter would promise too much
_HOST, _PORT, _TIMEOUT = "smtp.gmail.com", 465, 30


class MailError(Exception):
    """The email was certainly not sent, so trying again is safe. The message is safe to show."""

    def __init__(self, message: str, problem: MailProblem = "file") -> None:
        super().__init__(message)
        self.problem: MailProblem = problem


class DeliveryUnknown(Exception):
    """The email may have been sent. Only the student can find out, by looking into Sent."""


class Mailer(Protocol):
    @property
    def is_test(self) -> bool:
        """Whether emails are only saved. What was approved for one way is not for the other."""
        ...

    def send(self, message: EmailMessage) -> Path | None:
        """Returns the file when the email was only saved, None when it was really sent."""
        ...


def letter_language(assessment: Assessment | None, profile: Profile) -> str:
    is_polish = assessment is not None and assessment.listing_language == "pl"
    return "pl" if is_polish and profile.language_level("pl") >= _POLISH_LETTER_LEVEL else "en"


def closing_in(language: str) -> str:
    return "Z wyrazami szacunku" if language == "pl" else "Best regards"


def sign(letter: Letter, profile: Profile, language: str) -> str:
    details = [profile.name, profile.phone, profile.email, *profile.links.values()]
    return f"{letter.body.strip()}\n\n{closing_in(language)},\n" + "\n".join(
        d for d in details if d
    )


def attachment_name(profile: Profile, cv: Path) -> str:
    return f"CV_{'_'.join(profile.name.split())}{cv.suffix}"


def build_message(
    profile: Profile, recipient: str, subject: str, body: str, cv: Path
) -> EmailMessage:
    try:
        cv_content = cv.read_bytes()
    except FileNotFoundError:
        # Only the name: the message goes through Telegram, and the folders name the student.
        raise MailError(f"CV not found: {cv.name}") from None
    except OSError as error:
        raise MailError(f"CV could not be read ({type(error).__name__}): {cv.name}") from error
    if not cv_content:
        raise MailError(f"CV is empty: {cv.name}")
    message = EmailMessage()
    message["From"] = f"{profile.name} <{profile.email}>"
    message["To"] = recipient
    message["Subject"] = " ".join(subject.split())
    message.set_content(body)
    kind = mimetypes.guess_type(cv.name)[0] or "application/octet-stream"
    main, sub = kind.split("/", 1)
    message.add_attachment(
        cv_content, maintype=main, subtype=sub, filename=attachment_name(profile, cv)
    )
    return message


def body_of(message: EmailMessage) -> str:
    body = message.get_body(("plain",))
    return str(body.get_content()) if body else ""


def content_hash(message: EmailMessage) -> str:
    """Identifies everything the recipient gets: addresses, subject, text and attached files.

    The raw email is not used, because Python puts a random separator between its parts.
    """
    parts = [str(message[header]) for header in ("From", "To", "Subject")]
    parts.append(body_of(message))
    for file in message.iter_attachments():
        content = hashlib.sha256(file.get_content()).hexdigest()
        parts += [str(file.get_filename()), file.get_content_type(), content]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


class _Connection(smtplib.SMTP_SSL):
    """Knows whether the text of the email was on its way. Before that, nothing can arrive."""

    is_delivering = False

    def data(self, msg: Buffer | str) -> tuple[int, bytes]:
        self.is_delivering = True
        return super().data(msg)


class GmailMailer:
    is_test = False

    def __init__(self, address: str, app_password: str) -> None:
        self._address = address
        self._password = app_password

    def send(self, message: EmailMessage) -> Path | None:
        server: _Connection | None = None
        try:
            server = _Connection(_HOST, _PORT, timeout=_TIMEOUT)
            server.login(self._address, self._password)
            server.send_message(message)
            # Gmail has accepted the email here, so a problem while saying goodbye changes nothing.
            with suppress(smtplib.SMTPException, OSError):
                server.quit()
        except smtplib.SMTPAuthenticationError:
            raise MailError("Gmail rejected the address or the app password", "login") from None
        except smtplib.SMTPRecipientsRefused:
            raise MailError(f"the address {message['To']} was refused", "recipient") from None
        except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as error:
            raise MailError(f"Gmail refused the email ({error.smtp_code})", "refused") from None
        except (smtplib.SMTPException, OSError) as error:
            name = type(error).__name__
            if server and server.is_delivering:
                raise DeliveryUnknown(name) from error
            raise MailError(name, "connection") from error
        finally:
            if server:
                server.close()
        return None


class FileMailer:
    """Test mode: writes the exact email to a file that any mail program can open."""

    is_test = True

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def send(self, message: EmailMessage) -> Path | None:
        path = self._folder / f"{datetime.now():%Y-%m-%d_%H%M%S_%f}.eml"
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes(message))
        except OSError as error:
            # Only the name: the message goes through Telegram, and the folders name the student.
            raise MailError(f"{type(error).__name__}: {path.name}", "file") from error
        return path
