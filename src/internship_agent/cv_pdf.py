"""Draws a CV or a letter as a PDF that people and programs can read.

One column, real text, the usual headings and an embedded font with Polish and Turkish letters:
that is what the programs of employers (ATS) read best. No tables, pictures or text boxes.
"""

import logging
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from fpdf import FPDF

from .cv import Contact, CvDocument, Entry, short_address
from .models import Letter

_FONTS = Path(__file__).with_name("fonts")
_FONT = "Source Sans"
_MARGIN, _LINE = 18, 5.0  # millimetres
_TEXT, _SMALL = 10.5, 9.0  # points
_INK, _QUIET, _ACCENT = (28, 28, 32), (92, 92, 102), (30, 64, 120)
_BULLET = 4.0
# The only parts of a PDF that differ when the same document is drawn again. The id is a hash of
# the rest, with the date.
_MADE_AT = re.compile(rb"/CreationDate \([^)]*\)|/ID \[[^\]]*\]")

# The library reports every letter that the font does not have. They are counted here instead.
logging.getLogger("fpdf").setLevel(logging.ERROR)
logging.getLogger("fontTools").setLevel(logging.ERROR)


class Look(NamedTuple):
    pages: int
    unprintable: str  # letters that the font does not have, such as emoji


class Pdf(NamedTuple):
    content: bytes
    pages: int
    unprintable: str


class _Sheet(FPDF):
    def __init__(self, title: str, author: str, language: str = "en") -> None:
        super().__init__(format="A4")
        self.set_title(title)
        self.set_author(author)
        self.set_lang(language)
        self.set_margins(_MARGIN, 16, _MARGIN)
        self.set_auto_page_break(True, margin=14)
        self.c_margin = 0  # so that text and lines begin at the same place
        self.add_font(_FONT, "", _FONTS / "SourceSans3-Regular.ttf")
        self.add_font(_FONT, "B", _FONTS / "SourceSans3-SemiBold.ttf")
        self.add_page()

    def style(
        self,
        size: float = _TEXT,
        is_bold: bool = False,
        color: tuple[int, int, int] = _INK,
    ) -> None:
        self.set_font(_FONT, "B" if is_bold else "", size)
        self.set_text_color(*color)

    def paragraph(self, text: str, height: float = _LINE) -> None:
        self.multi_cell(0, height, text, align="L", new_x="LMARGIN", new_y="NEXT")

    def keep_together(self, height: float) -> None:
        """Starts a new page when there is no room for this much."""
        if self.will_page_break(height):
            self.add_page()

    def heading(self, text: str, room: float) -> None:
        self.ln(3)
        self.keep_together(8 + room)
        self.style(11.5, is_bold=True, color=_ACCENT)
        self.cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 204, 212)
        self.line(self.l_margin, self.y, self.w - self.r_margin, self.y)
        self.ln(1.5)

    def contacts(self, contacts: Sequence[Contact]) -> None:
        """Side by side. One that has no room goes to the next line as a whole."""
        self.style(_SMALL + 0.5, color=_QUIET)
        gap = "   |   "
        for number, contact in enumerate(contacts):
            width = self.get_string_width(contact.text)
            if number:
                if self.x + self.get_string_width(gap) + width > self.w - self.r_margin:
                    self.ln(_LINE)
                else:
                    self.cell(self.get_string_width(gap), _LINE, gap)
            self.cell(min(width, self.epw), _LINE, contact.text, link=contact.url or "")
        self.ln(_LINE)

    def entry(self, entry: Entry) -> None:
        self.keep_together(3 * _LINE)
        self.style(is_bold=True)
        title = f"{entry.title}, {entry.place}" if entry.place else entry.title
        when_width = self._width_of(entry.when)
        if when_width and self.get_string_width(title) + when_width < self.epw - 4:
            self.style(is_bold=True)
            self.cell(self.epw - when_width, _LINE, title)
            self.style(_SMALL + 0.5, color=_QUIET)
            self.cell(when_width, _LINE, entry.when, align="R", new_x="LMARGIN", new_y="NEXT")
        else:
            self.style(is_bold=True)
            self.paragraph(title)
            if entry.when:
                self.style(_SMALL + 0.5, color=_QUIET)
                self.paragraph(entry.when)
        self.style()
        if entry.text:
            self.paragraph(entry.text)
        for point in entry.points:
            self.bullet(point)
        self.style(_SMALL + 0.5, color=_QUIET)
        if entry.skills:
            self.paragraph(f"Used: {', '.join(entry.skills)}")
        if entry.url:
            self.cell(
                0, _LINE, short_address(entry.url), link=entry.url, new_x="LMARGIN", new_y="NEXT"
            )
        self.ln(1.8)

    def _width_of(self, when: str) -> float:
        if not when:
            return 0
        self.style(_SMALL + 0.5)
        width = float(self.get_string_width(when))
        self.style(is_bold=True)
        return width

    def bullet(self, text: str) -> None:
        self.cell(_BULLET, _LINE, "•")
        self.multi_cell(self.epw - _BULLET, _LINE, text, align="L", new_x="LMARGIN", new_y="NEXT")

    def look(self, text: str) -> Look:
        letters = {ord(letter) for letter in text if not letter.isspace()}
        font = self.fonts[self.font_family + self.font_style]
        missing = letters.difference(getattr(font, "cmap", letters))
        return Look(self.pages_count, "".join(map(chr, sorted(missing))))

    def finish(self, text: str, made_at: datetime) -> Pdf:
        self.set_creation_date(made_at)
        look = self.look(text)
        return Pdf(bytes(self.output()), *look)


def _draw_cv(document: CvDocument) -> _Sheet:
    sheet = _Sheet(f"CV: {document.name}", document.name)
    _draw_head(sheet, document)
    if document.summary:
        sheet.ln(2)
        sheet.style()
        sheet.paragraph(document.summary)
    for title, entries in (
        ("Education", [document.education]),
        ("Experience", document.experience),
        ("Projects", document.projects),
    ):
        if entries:
            sheet.heading(title, 3 * _LINE)
            for entry in entries:
                sheet.entry(entry)
    for title, line in (
        ("Skills", ", ".join(document.skills)),
        ("Languages", ", ".join(document.languages)),
    ):
        if line:
            sheet.heading(title, _LINE)
            sheet.style()
            sheet.paragraph(line)
    if document.certificates:
        sheet.heading("Certificates", _LINE)
        sheet.style()
        for certificate in document.certificates:
            sheet.bullet(certificate)
    if document.consent:
        sheet.ln(4)
        sheet.style(7.5, color=_QUIET)
        sheet.paragraph(document.consent, 3.4)
    return sheet


def _draw_head(sheet: _Sheet, document: CvDocument) -> None:
    sheet.style(21, is_bold=True)
    sheet.paragraph(document.name, 9)
    sheet.style(12, color=_ACCENT)
    sheet.paragraph(document.title, 6)
    sheet.ln(0.5)
    sheet.contacts(document.contact)


def look_at(document: CvDocument) -> Look:
    """What the PDF will be like, without writing one."""
    return _draw_cv(document).look(document.model_dump_json())


def count_pages(document: CvDocument) -> int:
    return _draw_cv(document).pages_count


def write_cv(document: CvDocument, made_at: datetime) -> Pdf:
    return _draw_cv(document).finish(document.model_dump_json(), made_at)


def is_same_pdf(one: bytes, other: bytes) -> bool:
    """The same file, apart from the time at which each was made."""
    return _MADE_AT.sub(b"", one) == _MADE_AT.sub(b"", other)


def write_letter(
    document: CvDocument,
    company: str,
    letter: Letter,
    closing: str,
    language: str,
    made_at: datetime,
) -> Pdf:
    """With the head of the CV, for a form that wants a file."""
    sheet = _Sheet(f"{letter.subject}, {document.name}", document.name, language)
    _draw_head(sheet, document)
    sheet.ln(8)
    sheet.style()
    if company:
        sheet.paragraph(company)
        sheet.ln(3)
    sheet.style(is_bold=True)
    sheet.paragraph(letter.subject)
    sheet.ln(3)
    sheet.style()
    for part in letter.body.strip().split("\n"):
        if part.strip():
            sheet.paragraph(part.strip(), 5.4)
        else:
            sheet.ln(2.6)
    sheet.ln(5)
    sheet.paragraph(f"{closing},")
    sheet.paragraph(document.name)
    head = f"{document.name}{document.title}{company}"
    return sheet.finish(f"{head}{letter.subject}{letter.body}", made_at)
