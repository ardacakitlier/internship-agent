"""Small text helpers shared by the sources and filters."""

import html
import re
import unicodedata

_BLOCK_TAGS = re.compile(r"</?(p|div|li|ul|ol|br|h[1-6]|tr|td)\b[^>]*>", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Polish listings nearly always include a data protection officer's address (IOD / RODO).
# Applications must never go there.
_NOT_FOR_APPLICATIONS = re.compile(
    r"^(iod|iodo|rodo|gdpr|dpo|privacy|dane|odo|daneosobowe|no-?reply|donotreply|"
    r"accommodations?|accessibility|support|help|press|abuse|legal)\b|"
    r"(iod|rodo|gdpr|privacy|ochronadanych|noreply|accommodation)",
    re.IGNORECASE,
)
_FOR_APPLICATIONS = re.compile(
    r"(^|[._+-])(praca|rekrutacj|karier|staz|praktyk|jobs?\b|career|recruit|talent|intern|hr\b)",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    """Lowercase without accents, so 'Staż' and 'staz' compare equal."""
    text = text.casefold().replace("ł", "l").replace("ı", "i")
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(without_accents.split())


def html_to_text(markup: str) -> str:
    text = _TAGS.sub("", _BLOCK_TAGS.sub("\n", markup))
    lines = (" ".join(line.split()) for line in html.unescape(text).splitlines())
    return "\n".join(line for line in lines if line)


def find_application_email(text: str) -> str | None:
    """The address to apply to, or None when the listing does not clearly give one."""
    found: set[str] = {match.rstrip(".").lower() for match in _EMAIL.findall(text)}
    candidates = sorted(e for e in found if not _NOT_FOR_APPLICATIONS.search(e.split("@")[0]))
    preferred = [e for e in candidates if _FOR_APPLICATIONS.search(e.split("@")[0])]
    if preferred:
        return preferred[0]
    return candidates[0] if len(candidates) == 1 else None
