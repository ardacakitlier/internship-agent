"""Sends an approved application from the student's Gmail, or saves it to a file in test mode."""

import hashlib
import json
import mimetypes
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

from .models import Letter
from .profile import Profile

_HOST, _PORT = "smtp.gmail.com", 465


class MailError(Exception):
    """The email was not sent. The message is safe to show."""


class Mailer(Protocol):
    def send(self, message: EmailMessage) -> Path | None:
        """Returns the file when the email was only saved, None when it was really sent."""
        ...


def sign(letter: Letter, profile: Profile, language: str) -> str:
    closing = "Z wyrazami szacunku" if language == "pl" else "Best regards"
    details = [profile.name, profile.phone, profile.email, *profile.links.values()]
    return f"{letter.body.strip()}\n\n{closing},\n" + "\n".join(d for d in details if d)


def attachment_name(profile: Profile, cv: Path) -> str:
    return f"CV_{'_'.join(profile.name.split())}{cv.suffix}"


def build_message(
    profile: Profile, recipient: str, subject: str, body: str, cv: Path
) -> EmailMessage:
    try:
        cv_content = cv.read_bytes()
    except FileNotFoundError:
        raise MailError(f"CV not found: {cv}") from None
    except OSError as error:
        raise MailError(f"CV could not be read ({type(error).__name__}): {cv}") from error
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


class GmailMailer:
    def __init__(self, address: str, app_password: str) -> None:
        self._address = address
        self._password = app_password

    def send(self, message: EmailMessage) -> Path | None:
        try:
            with smtplib.SMTP_SSL(_HOST, _PORT, timeout=30) as server:
                server.login(self._address, self._password)
                server.send_message(message)
        except smtplib.SMTPAuthenticationError:
            raise MailError("Gmail rejected the address or the app password") from None
        except smtplib.SMTPRecipientsRefused:
            raise MailError(f"the address {message['To']} was refused") from None
        except (smtplib.SMTPException, OSError) as error:
            raise MailError(type(error).__name__) from error
        return None


class FileMailer:
    """Test mode: writes the exact email to a file that any mail program can open."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def send(self, message: EmailMessage) -> Path | None:
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{datetime.now():%Y-%m-%d_%H%M%S_%f}.eml"
        path.write_bytes(bytes(message))
        return path
