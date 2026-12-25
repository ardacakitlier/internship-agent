"""Builds the email of an application. This program never sends it: it becomes a draft."""

import hashlib
import json
import mimetypes
from email.message import EmailMessage
from pathlib import Path

from .models import Assessment, Letter
from .profile import Profile

_POLISH_LETTER_LEVEL = 4  # B2: below that, a Polish letter would promise too much


class MessageError(Exception):
    """There is no complete email, for example because the CV is gone. Safe to show."""


def letter_language(assessment: Assessment | None, profile: Profile) -> str:
    is_polish = assessment is not None and assessment.listing_language == "pl"
    return "pl" if is_polish and profile.language_level("pl") >= _POLISH_LETTER_LEVEL else "en"


def closing_in(language: str) -> str:
    return "Z wyrazami szacunku" if language == "pl" else "Best regards"


def _signature(profile: Profile) -> str:
    details = [profile.name, profile.phone, profile.email, *profile.links.values()]
    return "\n".join(detail for detail in details if detail)


def sign(letter: Letter, profile: Profile, language: str) -> str:
    return f"{letter.body.strip()}\n\n{closing_in(language)},\n{_signature(profile)}"


def without_signature(text: str, profile: Profile) -> str:
    """For Telegram: the letter as it is, but not how to reach the student."""
    return text.strip().removesuffix(_signature(profile)).strip()


def attachment_name(profile: Profile, cv: Path) -> str:
    return f"CV_{'_'.join(profile.name.split())}{cv.suffix}"


def build_message(
    profile: Profile, recipient: str, subject: str, body: str, cv: Path
) -> EmailMessage:
    try:
        cv_content = cv.read_bytes()
    except FileNotFoundError:
        # Only the name: the message goes through Telegram, and the folders name the student.
        raise MessageError(f"CV not found: {cv.name}") from None
    except OSError as error:
        raise MessageError(f"CV could not be read ({type(error).__name__}): {cv.name}") from error
    if not cv_content:
        raise MessageError(f"CV is empty: {cv.name}")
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
