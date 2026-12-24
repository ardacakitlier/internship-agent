"""Which technologies a listing asks for, and which of them the student has.

Read with a fixed catalogue instead of the AI: it is free, gives the same answer every time, and the
AI's stored answers stay valid. It only sees names. A technology that a listing mentions in passing
counts too, and one that is not in the catalogue is found only if the profile names it.
"""

import re
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from functools import lru_cache
from itertools import pairwise
from typing import Literal, NamedTuple

from .models import Job, SkillLevel
from .profile import Profile
from .text import Sentence, normalize, sentences
from .texts import Texts

SkillKind = Literal[
    "language", "frontend", "backend", "database", "data", "ai", "infrastructure", "testing",
    "mobile", "embedded", "tool", "other",
]  # fmt: skip

# One technology per line: its name, then other ways to write it. After '<', what it builds on:
# who knows it knows that too, and who knows that has a head start.
# '=' before a spelling: only with these capitals ('React', but not 'react').
# '?' before a spelling: also a normal word or letter, so it only counts in a list of technologies
# or after a word such as 'in' ('Python, Go' and 'written in C', but not 'Go to our page').
_CATALOGUE: dict[SkillKind, str] = {
    "language": """
        Python | python3
        Java
        JavaScript | js | ecmascript
        TypeScript < JavaScript
        C | ?C
        C++ | cpp
        C# | csharp
        Go | golang | ?Go
        Rust | =Rust
        Kotlin
        Swift | =Swift
        Ruby | =Ruby
        PHP
        Scala | =Scala
        R | ?R
        Dart | =Dart
        MATLAB
        Bash | shell script | shell scripts | shell scripting
        PowerShell
        Objective-C
        VBA""",
    "frontend": """
        HTML and CSS | html | html5 | css | css3 | html/css | html5/css3 | html & css
        React | reactjs | react.js | =React < JavaScript
        Next.js | nextjs < React
        Angular | =Angular | angularjs < TypeScript
        Vue | vue.js | vuejs < JavaScript
        Svelte < JavaScript
        Redux < React
        jQuery < JavaScript
        Tailwind CSS | =Tailwind < HTML and CSS""",
    "backend": """
        Node.js | nodejs | node js | ?Node < JavaScript
        Express | express.js | expressjs | ?Express < Node.js
        NestJS | nest.js < Node.js, TypeScript
        Django < Python
        Flask | =Flask < Python
        FastAPI < Python
        Spring Boot | spring framework | spring mvc | ?Spring < Java
        .NET | dotnet | asp.net | .net core < C#
        Ruby on Rails | =Rails < Ruby
        Laravel < PHP
        REST APIs | =REST | rest api | restful | restful api | restful apis
        GraphQL
        gRPC""",
    "database": """
        SQL
        PostgreSQL | postgres < SQL
        MySQL | mariadb < SQL
        SQLite < SQL
        SQL Server | mssql | ms sql | t-sql < SQL
        Oracle Database | pl/sql < SQL
        BigQuery < SQL
        Snowflake | =Snowflake < SQL
        MongoDB | mongo
        Redis
        Elasticsearch | elastic search
        NoSQL""",
    "data": """
        Excel | ms excel | microsoft excel | =Excel
        Power BI | powerbi
        Tableau | =Tableau
        Looker
        pandas < Python
        NumPy < Python
        Matplotlib < Python
        Jupyter | jupyter notebook | jupyter notebooks < Python
        Apache Spark | pyspark | =Spark
        Apache Kafka | =Kafka
        Airflow | apache airflow < Python
        dbt < SQL
        Databricks
        Hadoop""",
    "ai": """
        Machine learning | =ML | uczenie maszynowe | uczenia maszynowego | uczeniu maszynowym
        Deep learning < Machine learning
        Computer vision < Machine learning
        NLP | natural language processing < Machine learning
        LLMs | llm | large language models
        PyTorch < Python
        TensorFlow < Python
        Keras < Python
        scikit-learn | sklearn | scikit < Python
        OpenCV
        Hugging Face | huggingface < Python
        LangChain""",
    "infrastructure": """
        Linux | unix
        Docker
        Kubernetes | k8s < Docker
        Helm | =Helm < Kubernetes
        AWS | amazon web services
        Azure | microsoft azure
        Google Cloud | gcp | google cloud platform
        Terraform
        Ansible
        CI/CD
        Jenkins < CI/CD
        GitHub Actions < Git, CI/CD
        GitLab CI | gitlab ci/cd < Git, CI/CD
        Prometheus
        Grafana
        Nginx
        TCP/IP""",
    "testing": """
        pytest < Python
        JUnit < Java
        Selenium | selenium webdriver
        Cypress < JavaScript
        Playwright
        Jest | ?Jest < JavaScript
        Postman""",
    "mobile": """
        Android
        iOS
        React Native < React
        Flutter | =Flutter < Dart""",
    "embedded": """
        Arduino
        STM32
        RTOS | freertos
        ROS | =ROS | ros2 | ros 2
        FPGA
        VHDL
        Verilog | systemverilog""",
    "tool": """
        Git | github | gitlab
        Jira
        Figma
        CMake
        SAP | =SAP
        Unity | =Unity < C#
        Unreal Engine""",
}  # fmt: skip


class Skill(NamedTuple):
    name: str
    kind: SkillKind
    builds_on: tuple[str, ...] = ()


class Need(NamedTuple):
    """Something a listing asks for. Of 'Java or Kotlin', either one is enough."""

    options: tuple[str, ...]
    is_optional: bool = False  # nice to have
    yours: str | None = None  # the skill, as the profile writes it, that covers it
    level: SkillLevel | None = None  # how well the student knows that one, if the profile says so


class _Spelling(NamedTuple):
    name: str
    has_exact_case: bool = False
    needs_context: bool = False


class _Found(NamedTuple):
    name: str
    start: int
    end: int
    needs_context: bool


def _read_catalogue() -> tuple[dict[str, Skill], dict[str, _Spelling]]:
    """Every technology by its name, and every way to write one."""
    skills: dict[str, Skill] = {}
    spellings: dict[str, _Spelling] = {}
    for kind, lines in _CATALOGUE.items():
        for line in lines.strip().splitlines():
            names, _, bases = line.partition(" < ")
            name, *others = [part.strip() for part in names.split(" | ")]
            skills[name] = Skill(name, kind, tuple(bases.split(", ")) if bases else ())
            # A spelling with rules of its own replaces the name: 'react' alone does not count.
            has_rules = any(other.lstrip("=?").lower() == name.lower() for other in others)
            for other in others if has_rules else [name, *others]:
                word = other.lstrip("=?")
                exact = other[0] in "=?"
                spellings[word if exact else word.lower()] = _Spelling(name, exact, other[0] == "?")
    return skills, spellings


CATALOGUE, _SPELLINGS = _read_catalogue()
# In a profile, 'react' and 'go' can only mean the technology.
_IN_PROFILE = {spelling.lower(): written.name for spelling, written in _SPELLINGS.items()}

# Addresses are full of names: 'github.com/company' does not ask for Git.
_ADDRESS = re.compile(
    r"\b\w+://\S*|\bwww\.\S*|(?<![\w.+-])[\w.+-]+@\S+|(?<![\w-])[\w-]+\.(?:com|org|io|pl|eu)\b\S*",
    re.IGNORECASE,
)
_NO_TECHNOLOGY = re.compile(
    r"React(?= (?:to|quickly|fast)\b)|Excel(?= (?:in|at|as)\b)|Unity(?= Catalog\b)"
    r"|(?:(?<=\b[Ii]n )|(?<=\bthis ))Spring\b"
    r"|Spring(?=[\s,/–-]*(?:\d{4}|[Ss]ummer|[Ff]all|[Aa]utumn|[Ww]inter|[Ss]emester|[Tt]erm)\b)"
)
_LANGUAGE = re.compile(
    r"\b(?:English|Polish|German|French|Spanish|Italian|Ukrainian|Russian|Czech|Dutch|angielsk\w*|"
    r"polsk\w*|niemieck\w*|francusk\w*|hiszpańsk\w*|włosk\w*|ukraińsk\w*|rosyjsk\w*|czesk\w*)\b",
    re.IGNORECASE,
)
_IN = re.compile(
    r"(?:\b(?:in|using|language|code|język\w*|jezyk\w*|w)|[Pp]rogramming:?) \(?$", re.IGNORECASE
)
_LINK = re.compile(
    r"[\s,/|&+•·]*(?:\b(?:and/or|and|or|i|oraz|lub|albo|bądź)\b[\s,/|&+•·]*)?", re.IGNORECASE
)
_OR = re.compile(r"\b(?:or|lub|albo|bądź)\b", re.IGNORECASE)
_AND = re.compile(r"[&+]|\b(?:and|i|oraz)\b", re.IGNORECASE)
_EXAMPLES = re.compile(
    r"\b(?:(?:one|any|either|some) of(?: \w+){0,3}|(?:one or more|at least one)(?: \w+){0,4}"
    r"|such as|like|e\.? ?g\.?|for example|for instance|na przykład|np\.?|tak\w+ jak"
    r"|(?:jeden|jedno|jednego|jednym|jedną|jedna)(?: \w+){1,4})[\s:,(]*$",
    re.IGNORECASE,
)
_OR_SIMILAR = re.compile(
    r"[\s,)]*(?:or|lub|albo)\b[\w\s]{0,12}?\b(?:similar|other|another|equivalent|comparable"
    r"|related|podobn\w+|inn\w+)",
    re.IGNORECASE,
)
_SHORT = 3
_NEARBY = 60  # letters before a list that can introduce it


@lru_cache(maxsize=16)
def _finder(own: tuple[str, ...]) -> tuple[re.Pattern[str], dict[str, _Spelling]]:
    """Finds the catalogue, and the skills of the profile that are not in it."""
    spellings = dict(_SPELLINGS)
    for name in own:
        # Short ones are often letters of something else: 'CAD', but not 'cad'.
        is_short = len(name) <= _SHORT
        spellings[name if is_short else name.lower()] = _Spelling(name, is_short)
    # The longest first, so that 'React Native' is not read as 'React'.
    names = sorted(spellings, key=len, reverse=True)
    free = "|".join(re.escape(name) for name in names if not spellings[name].has_exact_case)
    exact = "|".join(re.escape(name) for name in names if spellings[name].has_exact_case)
    # 'R&D', 'C-level' and 'Go-to-market' are no technologies.
    return re.compile(
        rf"(?<![\w+#.])(?:(?i:{free})(?![\w+#])|(?:{exact})(?![\w+#]|[-&'’]\w))"
    ), spellings


def _find(text: str, own: tuple[str, ...]) -> Iterator[_Found]:
    pattern, spellings = _finder(own)
    for match in pattern.finditer(text):
        word = match.group()
        # None for letters that only look the same to the pattern, such as the Turkish 'ı'.
        spelling = spellings.get(word) or spellings.get(word.lower())
        if spelling and not _NO_TECHNOLOGY.match(text, match.start()):
            yield _Found(spelling.name, match.start(), match.end(), spelling.needs_context)


def _lists(text: str, own: tuple[str, ...]) -> Iterator[list[_Found]]:
    """Technologies that stand next to each other: 'Python, SQL and Git'."""
    current: list[_Found] = []
    for found in _find(text, own):
        if current and not _LINK.fullmatch(text, current[-1].end, found.start):
            yield current
            current = []
        current.append(found)
    if current:
        yield current


def _choices(text: str, items: Sequence[_Found]) -> Iterator[tuple[str, ...]]:
    """What a list asks for. 'Java or Kotlin' is one thing, 'Java and Kotlin' are two."""
    before = text[max(0, items[0].start - _NEARBY) : items[0].start]
    if _EXAMPLES.search(before) or _OR_SIMILAR.match(text, items[-1].end):
        yield tuple(dict.fromkeys(item.name for item in items))
        return
    part = [[items[0].name]]
    is_choice = was_or = False
    for last, item in pairwise(items):
        link = text[last.end : item.start]
        is_or = bool(_OR.search(link))
        if is_or:
            is_choice = True
        elif _AND.search(link) or (was_or and "/" not in link):  # 'Java or Kotlin, SQL'
            yield from _needs_of_part(part, is_choice)
            part, is_choice = [], False
        elif "/" in link and kind_of(last.name) == kind_of(item.name):
            # 'C/C++' belongs together, also in the middle of a longer list. 'Python/SQL' does not.
            part[-1].append(item.name)
            continue
        part.append([item.name])
        was_or = is_or
    yield from _needs_of_part(part, is_choice)


def _needs_of_part(part: Sequence[Sequence[str]], is_choice: bool) -> Iterator[tuple[str, ...]]:
    if is_choice:
        yield tuple(dict.fromkeys(name for options in part for name in options))
    else:
        yield from (tuple(dict.fromkeys(options)) for options in part)


def wishes(description: str, own: tuple[str, ...] = ()) -> Iterator[Sentence]:
    """Every sentence, and whether it is only about what would be nice to have."""

    def names_something(sentence: str) -> bool:
        return bool(_LANGUAGE.search(sentence)) or any(
            not found.needs_context for found in _find(sentence, own)
        )

    return sentences(description, names_something)


@lru_cache(maxsize=5000)  # more than the listings of a month
def _named(title: str, company: str, description: str, own: tuple[str, ...]) -> tuple[Need, ...]:
    text = _ADDRESS.sub(" ", description)
    if company.lower() in _IN_PROFILE:  # 'At GitLab, we ...' does not ask for Git.
        text = re.sub(rf"\b{re.escape(company)}\b", " ", text)
    needs = [*_named_in(title, own, is_optional=False)]
    for sentence in wishes(text, own):
        needs += _named_in(sentence.words, own, sentence.is_optional)
    return tuple(_without_repeats(needs))


def _named_in(text: str, own: tuple[str, ...], is_optional: bool) -> Iterator[Need]:
    for items in _lists(text, own):
        first = items[0]
        before = text[max(0, first.start - _NEARBY) : first.start]
        if len(items) == 1 and first.needs_context and not _IN.search(before):
            continue
        for options in _choices(text, items):
            yield Need(options, is_optional)


def _without_repeats(needs: Sequence[Need]) -> list[Need]:
    """'Python' and later 'Python or Java' ask for Python. What is required is not optional too."""
    kept: list[Need] = []
    by_first: dict[str, list[set[str]]] = defaultdict(list)  # comparing with all of them is slow
    for need in sorted(needs, key=lambda one: (one.is_optional, len(one.options))):
        options = set(need.options)
        if not any(other <= options for name in options for other in by_first[name]):
            by_first[need.options[0]].append(options)
            kept.append(need)
    return kept


_LEVELS: tuple[SkillLevel, ...] = ("beginner", "intermediate", "advanced")
# A skill without a level counts like this one: neither for the student nor against. The page says
# that the profile leaves it open.
_WITHOUT_LEVEL: SkillLevel = "intermediate"


class StudentSkills:
    """The skills of the profile, in the student's own words, and what else they include."""

    def __init__(
        self, skills: Sequence[str], levels: Mapping[str, SkillLevel] | None = None
    ) -> None:
        self._levels = {name.strip(): level for name, level in (levels or {}).items()}
        self._names: dict[str, list[str]] = {}
        self._covers: dict[str, str] = {}
        unknown: list[str] = []
        for written in filter(None, map(str.strip, skills)):
            # A profile may also say 'HTML/CSS' or 'Git & GitHub'.
            name = _IN_PROFILE.get(written.lower())
            names = [name] if name else [found.name for found in _find(written, ())]
            if not names:
                names = [written]
                unknown.append(written)
            self._names[written] = names
        # What the student wrote counts before what it includes, and the best known one first.
        best_first = sorted(self._names, key=self._rank, reverse=True)
        for written in best_first:
            for name in self._names[written]:
                self._covers.setdefault(name, written)
        for written in best_first:
            for name in self._names[written]:
                for base in bases_of(name):
                    self._covers.setdefault(base, written)
        self.unknown = tuple(unknown)  # not in the catalogue

    def _rank(self, written: str) -> int:
        return _LEVELS.index(self._levels.get(written, _WITHOUT_LEVEL))

    def covering(self, name: str) -> str | None:
        """The skill that covers it. FastAPI covers Python, but not the other way round."""
        return self._covers.get(name)

    def not_among(self, asked: Collection[str]) -> list[str]:
        """The student's skills that nobody asks for by name."""
        return [
            written for written, names in self._names.items() if not any(n in asked for n in names)
        ]

    def _named(self, job: Job) -> Sequence[Need]:
        return _named(job.title, job.company, job.description, self.unknown)

    def needs(self, job: Job) -> list[Need]:
        """What the listing asks for, the required things first. Of several options that the student
        has, the best known one counts."""
        return [self._met(need) for need in self._named(job)]

    def _met(self, need: Need) -> Need:
        known = [written for name in need.options if (written := self.covering(name))]
        yours = max(known, key=self._rank, default=None)
        return need._replace(yours=yours, level=self._levels.get(yours) if yours else None)

    def names_in(self, texts: Iterable[str]) -> set[str]:
        """What sentences about the student name, by the same rules as in a listing."""
        return {
            name
            for text in texts
            for need in _named_in(_ADDRESS.sub(" ", text), self.unknown, is_optional=False)
            for name in need.options
        }

    def shown_in(self, texts: Iterable[str]) -> set[str]:
        """The same, with what it includes: who used FastAPI used Python."""
        names = self.names_in(texts)
        return names.union(*map(bases_of, names))

    def named_in(self, job: Job) -> list[str]:
        """The student's skills that the listing asks for, in the student's own words."""
        names = (name for need in self._named(job) for name in need.options)
        return list(dict.fromkeys(filter(None, map(self.covering, names))))


def words_for(text: str, own: tuple[str, ...] = ()) -> dict[str, list[str]]:
    """How a text writes each technology that it names: 'Postgres' for PostgreSQL."""
    words: dict[str, list[str]] = defaultdict(list)
    text = _ADDRESS.sub(" ", text)
    for found in _find(text, own):
        word = text[found.start : found.end]
        if word not in words[found.name]:
            words[found.name].append(word)
    return words


def bases_of(name: str) -> Iterator[str]:
    """What it builds on, and what that builds on: React and JavaScript for Next.js."""
    for base in CATALOGUE[name].builds_on if name in CATALOGUE else ():
        yield base
        yield from bases_of(base)


def kind_of(name: str) -> SkillKind:
    return CATALOGUE[name].kind if name in CATALOGUE else "other"


# The score by keywords, on the scale that the AI is given too: from 80 the student has most of what
# is asked for, 60 is a realistic stretch, and below 40 it is another field.
_START, _FOR_SKILLS, _FOR_INTERESTS = 30, 55, 15  # 100 together
_PER_INTEREST = 5
# What one skill brings, when it is required and when it is only nice to have. A missing one brings
# nothing, and still counts among those that were asked for: that is what lowers the score.
_WORTH: dict[SkillLevel, tuple[int, int]] = {
    "advanced": (10, 4),
    "intermediate": (8, 3),
    "beginner": (6, 2),
}
# As much as two required skills. A listing that names one tool alone says too little for more.
_LEAST_ASKED = 20
_MOST_MISSING = 4  # names in one reason


class Counted(NamedTuple):
    """One thing that the listing asks for, and what it brings of the most it could."""

    need: Need
    worth: int
    most: int


def _count(need: Need) -> Counted:
    column = int(need.is_optional)
    worth = _WORTH[need.level or _WITHOUT_LEVEL][column] if need.yours else 0
    return Counted(need, worth, _WORTH["advanced"][column])


class Keywords(NamedTuple):
    """How well a listing suits the student, read without AI."""

    skills: list[str]  # every one that the listing names, in the student's own words
    interests: list[str]
    counted: list[Counted]

    start: int = _START
    most_for_skills: int = _FOR_SKILLS
    most_for_interests: int = _FOR_INTERESTS
    per_interest: int = _PER_INTEREST

    @property
    def worth(self) -> int:
        return sum(one.worth for one in self.counted)

    @property
    def asked(self) -> int:
        """What `worth` is a part of."""
        return max(_LEAST_ASKED, sum(one.most for one in self.counted))

    @property
    def for_skills(self) -> int:
        return (2 * self.most_for_skills * self.worth + self.asked) // (2 * self.asked)  # rounded

    @property
    def for_interests(self) -> int:
        return min(self.most_for_interests, self.per_interest * len(self.interests))

    @property
    def score(self) -> int:
        return self.start + self.for_skills + self.for_interests

    def reasons_for(self) -> list[str]:
        known = self.skills + self.interests
        return [", ".join(known)] if known else []

    def reasons_against(self, text: Texts) -> list[str]:
        """Only what is required. These gaps lower the score, and never rule a listing out."""
        missing = [one.need for one in self.counted if not (one.need.yours or one.need.is_optional)]
        names = ", ".join("/".join(need.options) for need in missing[:_MOST_MISSING])
        return [text("skills_missing", names=names)] if names else []


def keywords(job: Job, profile: Profile) -> Keywords:
    skills = StudentSkills(profile.skills, profile.skill_levels)
    text = normalize(f"{job.title} {job.description}")
    return Keywords(
        skills.named_in(job),
        [interest for interest in profile.interests if _mentions(text, interest)],
        [_count(need) for need in skills.needs(job)],
    )


def _mentions(text: str, words: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(normalize(words))}(?!\w)", text))
