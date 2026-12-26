"""Whether a line above a request says, or could say, that the request is for somebody else.

'London office', then 'How to apply', then 'Send your CV to …': the request belongs to London, and
the line between them does not change that. A plain text does not show where a section ends, so a
heading counts for everything below it. What a line can be:

- Every word is known here, as in 'How to apply', 'About the role', or 'Warsaw office' for a job in
  Warsaw. It limits nothing.
- It names somebody, or looks like a name: 'Sales team', 'For the London office', 'Berlin'. From
  there on, no request is certain to be for this opening.
- It is one of the skills or perks below 'Requirements' or 'What we offer'.
- Anything else is not understood. That is a doubt for a request right below it, and none any more
  after the next list.

No city and no company is named in this file, and none may be added: a list of them would never be
complete, and what it lacks would be taken for harmless.
"""

import re
from dataclasses import dataclass

from .application_request import any_of, is_about_this_opening, limits, plain
from .skills import words_for

# What a listing calls its own parts, and what it says of itself in a few words. A word that is also
# the name of a department is not here alone: 'Product', 'Legal', 'People', 'Development'.
_PARTS = any_of(
    r"(?:you|we|they|it|that|what|who|here|there)'(?:ll|re|ve|d|s) what who why how when where "
    r"which you your we they is are be will can do does doing the a an of in on at to with and or "
    r"our us this these it as if more all some along way due not sounds interesting "
    r"other_(?:benefits|details|information|perks|requirements|skills) "
    r"requirements? responsibilit\w* responsible qualifications? duties tasks? benefits? perks "
    r"offers? offered skills? experience expertise profile opportunity overview summary snapshot "
    r"description highlights? background must[_-]haves? must have nice[_-]to[_-]haves? nice bonus "
    r"points? plus preferred desired required minimum basic key core main essentials? desirable "
    r"additional helpful technical soft hard ideal day typical daily need needed needs expect "
    r"expectations? following follows include includes including look looks looking seeking for "
    r"bring own learn get know gain achieve make makes work working works find choose different "
    r"unique special great cool things areas? focus examples? projects? the_product our_people "
    r"join joining success measured measures impact matters value values believe your_time "
    r"compensation salary pay paid range base annual transparen(?:t|cy) earnings usd eur pln gbp "
    r"locations? workplace hours contract type employment conditions full-time part-time remote "
    r"hybrid on-?site home regular events time schedule duration length start starting date tools "
    r"technologies tech_stack stack competenc(?:y|ies) knowledge education languages? company "
    r"organi[sz]ation culture mission vision story life process stages? steps? timeline deadline "
    r"interview(?:s|ing)? conversation hiring_managers? moving tips? "
    r"requisition req id important notes? information details? facts "
    r"notice statement introduction welcome hello hi good friendly young "
    r"small ambitious supportive dynamic modern atmosphere place environment title posting advert "
    r"listing program(?:me)? candidates? person player someone everyone yourself love enjoy grow "
    r"career career_development growth_and_development next about equal opportunities "
    r"diversity inclusion poland polska polsce "
    r"wymagani\w* oczekiwani\w* oczekujemy oferujemy oferta obowiazk\w* zadani\w* zakres\w* mile "
    r"widzian\w* dodatkow\w* atut\w* czego co czym kogo kim jestesmy szukamy poszukujemy bedziesz "
    r"sie zajmowac robic robil\w* twoj\w* rol[aei] profil firma firmie nas nami korzysci "
    r"benefit\w* warunk\w* opis\w* prac[aey] umiejetnosc\w* doswiadczeni\w* znajomosc jezyk\w* "
    r"wyksztalceni\w* lokalizacja miejsce godzin\w* wynagrodzeni\w* umow\w* rodzaj typ czas\w* "
    r"trwani\w* termin\w* rozpoczecia dlaczego warto dolacz\w* etap\w* wyglada wazne narzedzi\w* "
    r"technologie kultur\w* wartosc\w* misj\w* idealn\w* zapewniamy zespol\w* i w z o do dla na "
    r"od to jest sa ze"
)
_BEGINS_A_LIST = any_of(
    r"requirements? responsibilit\w* responsible qualifications? duties tasks? benefits? perks "
    r"we_offer skills? experience must[_-]haves? must_have nice[_-]to[_-]haves? bonus preferred "
    r"desired required desirable essentials? helpful competenc(?:y|ies) technologies stack "
    r"tools you'll you_will you_bring you_need you_are you_get your_profile about_you we_expect "
    r"looking_for look_for success offered "
    r"wymagani\w* oczekiwani\w* oczekujemy oferujemy obowiazk\w* zadani\w* widzian\w* atut\w* "
    r"bedziesz korzysci benefit\w* umiejetnosc\w* technologie narzedzi\w* zapewniamy szukamy "
    r"poszukujemy twoj_profil"
)
_ABOUT_APPLYING = re.compile(
    r"^applications?\b|\b(?:apply|applying|applications? (?:for|from|in|to|process)|"
    r"recruitment|hiring|"
    r"aplikuj\w*|aplikowa\w*|aplikacj\w*|rekrutacj\w*|zgloszen\w*|kontakt dla)\b|"
    r"^(?:join us|next steps?|contact(?: us)?|kontakt|dolacz do nas)$"
)
# 'London is hiring too.'
_HIRING = re.compile(r"\b(?:hiring|recruiting|rekrutuje\w*|zatrudnia\w*)\b")
# What the lines of a list are about: something to know, to have or to get
_IN_A_LIST = any_of(
    r"experience_(?:with|in|of|as|working|using|building) experienced years? months? weeks? "
    r"knowledge familiar\w* understanding fluent fluency proficien\w* english polish language "
    r"communication skills? ability able willing\w* eager\w* degree bachelor\w* master\w* phd "
    r"stud(?:y|ies|ying) motivat\w* curious curiosity detail problem-solving thinking "
    r"mindset insurance healthcare health medical dental pension holidays? vacation days? "
    r"leave budget allowance card gym lunch\w* snacks coffee fruits? flexib\w* hours "
    r"salary paid bonus\w* mentor\w* trainings? courses? certificat\w* equipment laptop events? "
    r"parties atmosphere player teamwork you your benefits? compensation pay_range assurance "
    r"usd eur pln gbp zl zlotych "
    r"doswiadczeni\w* znajomosc umiejetnosc\w* chec\w* status_studenta studi\w* angielsk\w* "
    r"polsk\w* jezyk\w* komunikatywn\w* samodzieln\w* ubezpieczeni\w* medyczn\w* kart\w* urlop\w* "
    r"elastyczn\w* zdaln\w* hybrydow\w* szkoleni\w* kurs\w* owoc\w* kaw\w* sprzet\w* premi\w* "
    r"wynagrodzeni\w* atmosfer\w* godzin\w* rozwoj\w* umow\w*"
)
# Who could have an address of its own. With one more word, that is a name: 'Sales team'.
_SOMEBODY = re.compile(
    r"^(?:[\w&/-]+ ){0,4}(?:offices?|branch(?:es)?|departments?|divisions?|teams?|labs?|sites?|"
    r"headquarters|schemes?|roles|positions|jobs|vacancies|internships|locations|cities|countries|"
    r"colleagues|hires|students|pupils|interns|"
    r"biur\w+|oddzial\w*|dzial\w*|zespol\w*|siedzib\w*|stanowisk\w*|oferty|lokalizacje|"
    r"kandydac\w*|kandydat\w*|studenci|uczniowie|praktykanci|stazysci)(?: [\w&/-]+){0,3}$|"
    r"^(?:[\w&/-]+ ){0,3}\w+(?:[eo]rs|ists?|ysts|ants|ates|people)(?: (?:in|from|w|z) [\w -]+)?$"
)
# What departments do. Such a word alone is enough: 'Marketing and sales', 'Customer service'.
_FIELD_OF_WORK = any_of(
    r"sales marketing finance financial accounting accountancy procurement purchasing logistics "
    r"supply(?:_chain)? transport warehouse production manufacturing operations administration "
    r"administrative legal law "
    r"human_resources hr payroll customer_(?:service|support|care|success|experience) it_ r&d "
    r"research quality_assurance public_relations business_development graphic retail e-commerce "
    r"consulting maintenance staff shift night hospitality data_science software engineering "
    r"design "
    r"sprzedaz\w* marketing\w* finans\w* ksiegow\w* kadr\w* zakup\w* logistyk\w* transport\w* "
    r"magazyn\w* produkcj\w* administracj\w* prawn\w* obslug\w*_klient\w* badani\w* serwis\w* "
    r"jakosci"
)
_NEAR_AN_OFFICE = re.compile(
    r"\b([a-z][\w-]*) (?:offices?|branch(?:es)?|biur\w+)\b|"
    r"\b(?:offices?|branch(?:es)?|biur\w+|oddzial\w*) (?:in |at |w |we )([a-z][\w-]*)"
)
_BEGINS_WITH_A_LIMIT = re.compile(
    r"(?:for(?! (?:example|instance)\b)|if|only(?! (?:our|the|an?)\b)|dla|jesli|jezeli|tylko)\b"
)
_ENDS_WITH_A_LIMIT = re.compile(r"\b(?:only|tylko|wylacznie)$")
_WHERE_YOU_ARE = re.compile(r"\b(?:based|located|live|living|reside|mieszkasz|mieszkacie)\b")
_BEGINS_WITH_AN_ARTICLE = re.compile(r"(?:the|an?|our|your|my)\b")
_IN_BRACKETS = re.compile(r"(?<=\w) \([^()]*\)")
_HASHTAG = re.compile(r"#[\w-]+")
_MARK = re.compile(r"^\s*(?:[^\w\s(#]+|\(?(?:\d{1,2}|[a-z])[.)])\s+")  # '- ', '• ', '1. ', 'a) '
_SMALL_WORD = r"\b(?:an?|and|at|by|de|for|in|la|of|on|or|the|to|und|upon|i|lub|oraz|w|we|z)\b"
_WORD = re.compile(r"[^\W\d_][\w'-]*")
_LONGEST_HEADING = 80  # characters
_LONGEST_WITH_COLON = 300
_LONGEST_NAME = 4  # words
_LONGEST_LIMIT = 8  # as in 'For candidates based in …'. A longer sentence says something else
_KEPT = 3  # headings to show


@dataclass
class Headings:
    """What stands above the next line. `own` are the words in the title, team and company."""

    own: frozenset[str]
    lines: tuple[str, ...] = ()  # the last ones, as far as they follow each other
    _was_heading: bool = False
    _is_in_list: bool = False
    # From here on, nothing is certain any more.
    _names_somebody: bool = False
    # A long heading or a question that is not understood. The next list has nothing to do with it.
    _is_unclear: bool = False
    # As in 'Help with reports' below 'What you will do'. If its list goes on, or another one
    # begins, it was one of the lines. If a request or a text follows, it could be a heading.
    _is_odd_item: bool = False

    @property
    def may_be_for_others(self) -> bool:
        return self._names_somebody or self._is_unclear or self._is_odd_item

    def pass_by(self, line: str, words: str, is_first: bool) -> None:
        """`words` is the line as `_neutral` in `recipient.py` leaves it. `is_first`: nothing stands
        before it in its line of the listing.
        """
        words = _HASHTAG.sub("", _MARK.sub("", words)).strip(" .:!?;*#-")
        is_title, is_short = _is_heading(line), _is_short(words)
        is_item = is_title and (self._is_in_list or bool(_MARK.match(line)))
        is_item = is_item and (is_short or not line.endswith(":"))
        if is_title:
            self.lines = (*(self.lines[1 - _KEPT :] if self._was_heading else ()), line)
        self._was_heading = is_title
        is_known = _is_known(words, self.own)
        if is_known and is_title and _ABOUT_APPLYING.search(words):
            self._is_in_list = False
            return
        if self._is_odd_item and not is_title:
            self._names_somebody = True
        self._is_odd_item = False
        if is_known:
            if is_title and _BEGINS_A_LIST.search(words):
                self._is_in_list, self._is_unclear = True, False
        elif _names_somebody(_MARK.sub("", line), words, is_first, self.own):
            self._names_somebody = True
        elif is_item:
            self._is_odd_item = not _is_in_a_list(line, words)
        elif is_title and is_short:
            self._names_somebody = True
        elif is_title or line.endswith("?"):
            self._is_unclear = True


def _is_heading(line: str) -> bool:
    """A line that ends like a sentence is none, and neither is a long one."""
    if line.endswith(":"):
        return len(line) <= _LONGEST_WITH_COLON
    return len(line) <= _LONGEST_HEADING and line[-1:] not in ".!?;"


def _is_short(words: str) -> bool:
    return len(words.split()) <= _LONGEST_NAME


def _names_somebody(line: str, words: str, is_first: bool, own: frozenset[str]) -> bool:
    is_title, is_name, is_short = _is_heading(line), _is_written_like_a_name(line), _is_short(words)
    if line.endswith("?"):
        if _WHERE_YOU_ARE.search(words):
            return not _is_known(_WHERE_YOU_ARE.sub(" ", words), own)
        return limits(words) and _has_a_name(line, own)
    is_brief = len(words.split()) <= _LONGEST_LIMIT
    if is_brief and _ENDS_WITH_A_LIMIT.search(words):
        return True
    if (is_title or (is_brief and "," not in words)) and (
        _BEGINS_WITH_A_LIMIT.match(words) and limits(words)
    ):
        return True
    if (is_short or (is_title and is_name)) and _SOMEBODY.match(words):
        return True
    if is_short and _is_known(_FIELD_OF_WORK.sub(" ", words), frozenset()):
        return True
    near = [word for match in _NEAR_AN_OFFICE.finditer(words) for word in match.groups() if word]
    if is_title and any(not _is_known(word, frozenset()) for word in near):
        return True
    if is_title and _ABOUT_APPLYING.search(words) and not _IN_A_LIST.search(words):
        return is_brief or _has_a_name(line, own)
    if is_brief and _HIRING.search(words):
        return True
    if _is_in_a_list(line, words) and not line.endswith(":"):
        return False
    if is_title and _has_a_name(line, own):
        return True
    may_be_a_name = is_first and is_name and is_short
    return may_be_a_name and not _BEGINS_WITH_AN_ARTICLE.match(words)


def _is_in_a_list(line: str, words: str) -> bool:
    return not _is_short(words) or bool(_IN_A_LIST.search(words)) or bool(words_for(line))


def _is_known(words: str, own: frozenset[str]) -> bool:
    not_own = " ".join(word for word in re.findall(r"[\w'-]+", words) if word not in own)
    return any(
        is_about_this_opening(" ".join(_PARTS.sub(" ", one).split()), or_when=True)
        for one in (words, not_own)
    )


def _is_written_like_a_name(line: str) -> bool:
    """As in 'New York and Berlin', 'MARKETING' or 'London (remote)': only small words are not."""
    line = _IN_BRACKETS.sub(" ", line) or line
    return all(word[0].isupper() for word in _WORD.findall(re.sub(_SMALL_WORD, " ", line)))


def _has_a_name(line: str, own: frozenset[str]) -> bool:
    """One of its words, but not the first, has a capital letter and is not known."""
    if _is_written_like_a_name(line):
        return False  # 'Who You Are': there the capital letters say nothing.
    names = [word for word in _WORD.findall(line)[1:] if word[0].isupper()]
    return any(not _is_known(plain(name), own) for name in names)
