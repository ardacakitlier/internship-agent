"""Whether a sentence of a listing asks for applications at an email address, in English or Polish.

'Apply' and an address in one sentence prove nothing: 'Apply through our portal, for more
information contact …'. So a sentence is not searched for bad words. It is read backwards from the
address, and every word up to the request has to belong to it: 'send | your CV | to our team at'.
The first word that is not known here ends the attempt, and the address is not one for applications.

A company can have an address for each office, team or kind of job: 'For the London office, send …'.
So what stands in front of the request has to be understood as well, and so does what limits it
afterwards. The names of this opening are neutral words by then (`_neutral` in `recipient.py`). With
any other word it stays open whom the request is for.

All patterns read text from `plain`, with '@' in place of every address.
"""

import re
from typing import Literal

from .text import normalize

# 'asked_too': next to another way, as in 'apply on our website or send your CV to …'
# 'contact': for information, which says nothing against applications to the same address
# 'maybe': about applications, but not clearly about this one
Verdict = Literal["asked", "asked_too", "contact", "something_else", "maybe", "unclear"]

_SIGNS = str.maketrans({"’": "'", "‘": "'", "`": "'", "“": '"', "”": '"', "„": '"'})
_DASHES = re.compile(r"[\u2010-\u2015\u2212\u2192]")  # and an arrow
_QUOTED = re.compile(r'"[^"@]{1,80}"')  # 'with the subject "Intern 2027"'


def plain(text: str) -> str:
    return normalize(_DASHES.sub("-", text.translate(_SIGNS)))


def _any(words: str) -> str:
    """Any of these words, as a whole word. '_' stands for a space."""
    return rf"\b(?:{'|'.join(words.split())})\b".replace("_", " ")


def any_of(words: str) -> re.Pattern[str]:
    return re.compile(_any(words))


_GAP = r"[^\w@?!]+"  # between two words of one request. It never crosses an address


def _some(*groups: str) -> str:
    return rf"(?:(?:{'|'.join(groups)}){_GAP})*"


_PAPER = _any(
    r"cvs? c\.v\. resumes? curriculum_vitae applications? (?:cover|motivation(?:al)?)_letters? "
    r"zgloszen\w* aplikacj\w* zyciorys\w* list\w*_motywacyjn\w* kandydatur\w* dokument\w*"
)
# What may stand around the papers: 'your current CV in English as a PDF, with a link to GitHub'
_AROUND = _any(
    r"your their you a an the my our this these any all both and or & with plus including along "
    r"together well as of in for from to on about us me here now today directly just simply also "
    r"either up-to-date updated current latest recent short brief full complete completed filled "
    r"attached english polish language pdf docx? word format files? copy scan form letters? note "
    r"message few words lines sentences yourself transcripts? grades certificates? portfolio "
    r"github gitlab links? profile documents? references? ref id number subject line title "
    r"position role job internship placement traineeship vacancy offer opening availability "
    r"start date salary expectations by until before than later no end day \d+(?:st|nd|rd|th)? "
    r"january february march april may june july august september october november december "
    r"swoj\w* twoj\w* sw[ae] nam nas nasz\w* aktualn\w* w we z ze i oraz lub wraz jezyk\w* "
    r"angielsk\w* polsk\w* po formacie plik\w* krotk\w* kilk\w* slow\w* zdan\w* o sobie "
    r"portfolio link\w* dopisk\w* tytul\w* temacie temat\w* numer\w* referencyjn\w* nr "
    r"stanowisk\w* ofert\w* staz\w* praktyk\w* klauzul\w* zgod\w* (?:klauzul\w*|zgod\w*)_rodo "
    r"if_any przetwarzani\w* danych osobowych na do dnia stycznia lutego marca kwietnia maja "
    r"czerwca lipca sierpnia wrzesnia pazdziernika listopada grudnia juz dzis teraz smialo "
    r"aplikacyjn\w* rekrutacyjn\w*"
)
# When and for what: 'apply now for this position by 30 June'
_WHEN = _any(
    r"now today here directly for this the a an our position role job internship placement "
    r"traineeship vacancy offer opening in english polish by until before no later than end of "
    r"day \d+(?:st|nd|rd|th)? january february march april may june july august september "
    r"october november december juz dzis teraz smialo na to staz\w* praktyk\w* stanowisk\w* "
    r"ofert\w* do dnia"
)
# What may stand before the request: 'Interested candidates should please send …'
_LEAD = _any(
    r"please kindly simply just directly also always still now today you you're your candidates "
    r"applicants students all anyone everyone interested in if would like want wish are is ready "
    r"to apply applying join us our team this the for position role internship job should can "
    r"may must could need have asked invited encouraged welcome feel free by either first be "
    r"part of we_(?:invite|encourage|ask)_(?:you|candidates|students)_to prosimy prosze o aby "
    r"zeby by jesli jezeli jestes zainteresowan\w* osoby osob wszystkich kandydat\w* chcesz "
    r"chetnych chetnie aplikowac dolaczyc do nas naszego zespolu mozna mozesz mozecie nalezy "
    r"trzeba warto tez rowniez takze smialo juz dzis teraz student\w* ofert\w* staz\w* "
    r"praktyk\w* w_celu_aplikowania aplikuj(?:cie)? przez poprzez zapraszamy zachecamy sie"
)
_HAND_IN = _any(
    r"send submit e-?mail mail forward share drop address direct deliver sending emailing "
    r"we_(?:only_|also_|gladly_)?(?:accept|welcome|collect) "
    r"(?:we_|we're_)?look(?:ing)?_forward_to(?:_receiving|_reading|_getting)? "
    r"(?:wy|prze|pode|na)?slij(?:cie)? (?:wy|prze|na)sla[cn]\w* (?:wy|prze|nad)syla[cjn]\w* "
    r"wysylajac przesylajac (?:s|z)klada[cjn]\w* zloz\w* kier(?:uj|owa[cn])\w* dostarcz\w* "
    r"przyjmujemy czekamy(?:_na)? zostaw(?:cie)?"
)
# 'Applications are forwarded to …' says what the company does. 'should be sent to' is a request.
_HANDED_IN = (
    rf"(?:{_any('should must can may could to please')}{_GAP}be{_GAP}(?:only{_GAP})?"
    rf"{_any('sent submitted e-?mailed addressed directed delivered forwarded')}|"
    rf"{_any('are is')}{_GAP}(?:also{_GAP})?{_any('accepted welcome')})"
)
_BETWEEN = _any(
    r"should must can may could to be please only also and then prosze prosimy o mozna nalezy "
    r"trzeba warto przyjmujemy"
)
_APPLY = _any(r"apply aplikuj(?:cie)? aplikowac")
_TO_APPLY = _any(
    r"(?:in_order_|how_|where_)?to_apply for_applications? (?:aby|zeby|by|jak|chcesz)_aplikowac "
    r"w_celu_aplikowania"
)
_WRITE = _any(
    r"e-?mail mail write contact message emailing writing send_(?:us_)?an?_(?:e-?mail|message) "
    r"sending_(?:us_)?an?_(?:e-?mail|message) (?:na)?pisz(?:cie)? wyslij(?:_nam)?_(?:e-?)?maila? "
    r"skontaktuj_sie(?:_z_nami)? prosimy_o_kontakt prosze_o_kontakt"
)
_TO = _any(r"to at via by through using on into na pod do poprzez przez droga mailem mailowo")
# Who or what may stand between 'to' and the address: 'to our recruitment team at the address'
_PLACE = _any(
    r"to at via by the our this following given below us nas or and e-?mail address mailbox "
    r"inbox mailto hr recruitment recruiting recruiters? talent acquisition people hiring "
    r"manager team department adres\w* e-?mail\w* mail\w* poczt\w* droga elektroniczn\w* "
    r"podan\w* ponizsz\w* nastepujac\w* nasz\w* dzial\w* rekrutacj\w* zespol\w* na pod do"
)
_LINK = rf"(?:{_GAP}{_TO}(?:{_GAP}{_PLACE})*[^\w@?!]*|[^\w@?!]*[:-][^\w@?!]*)$"
_OR = _any("or lub albo badz")
_START = (
    r"(?:^|[,:;()?!*•·|>\"]|(?<!\S)-(?!\S)|\b(?:so|then|wiec|zatem)\b|"
    r"(?P<joined>\b(?:and|or|i|oraz|lub|albo|badz)\b))"
    rf"[^\w@]*{_some(_LEAD)}"
)
_ELSEWHERE = _any(
    r"portals? web_?sites? sites? web_?pages? pages? forms? platforms? ats workday linkedin "
    r"online on-line https?\S* www\S* stron\w* formularz\w* serwis\w* system\w* platform\w* "
    r"przycisk\w* internet\w* buttons? (?:this|the|following|below)_link ponizsz\w*_link\w*"
)
_ITEMS = rf"{_some(_AROUND, _PAPER)}"

_REQUESTS = [
    re.compile(pattern)
    for pattern in (
        # 'Send your CV and cover letter to …'
        rf"{_START}{_HAND_IN}{_GAP}{_some(_AROUND)}{_PAPER}(?:{_GAP}(?:{_AROUND}|{_PAPER}))*{_LINK}",
        # 'Applications should be sent to …', 'CV prosimy wyslac na adres …'
        rf"{_START}{_some(_AROUND)}{_PAPER}{_GAP}{_ITEMS}{_some(_BETWEEN)}"
        rf"(?:{_HAND_IN}|{_HANDED_IN})(?:{_GAP}{_AROUND})*{_LINK}",
        # 'Prepare your CV and send it to …'
        rf"{_PAPER}{_GAP}{_ITEMS}{_START}{_HAND_IN}{_GAP}{_any('it them je ja go')}"
        rf"(?:{_GAP}{_AROUND})*{_LINK}",
        # 'Apply by email: …'
        rf"{_START}{_APPLY}(?:{_GAP}{_WHEN})*"
        rf"(?:{_GAP}{_any('with z')}(?:{_GAP}(?:{_AROUND}|{_PAPER}))*)?{_LINK}",
        # 'How to apply: …', 'To apply, write to …'
        rf"{_START}{_TO_APPLY}(?:{_GAP}{_WHEN})*{_LINK}",
        rf"{_START}{_TO_APPLY}(?:{_GAP}{_WHEN})*[^\w@]*{_some(_LEAD)}{_WRITE}"
        rf"(?:{_GAP}(?:{_TO}|{_PLACE}))*[^\w@?!]*$",
        # A label: 'Applications: …', 'Email address for applications: …'
        rf"^[^\w@]*{_some(_AROUND, _PLACE)}{_PAPER}"
        rf"(?:{_GAP}(?:{_AROUND}|{_PAPER}|{_HAND_IN}))*{_LINK}",
    )
]
# 'Apply on our website or by email to …'
_EITHER = re.compile(
    rf"{_START}{_APPLY}(?:{_GAP}(?:{_AROUND}|{_TO}|{_ELSEWHERE}))*{_GAP}{_OR}{_GAP}"
    rf"(?:{_TO}|\bdirectly\b)(?:{_GAP}{_PLACE})*[^\w@?!]*$"
)
# 'Email … with your CV', 'Email … to apply'
_WRITE_TO = re.compile(rf"{_START}{_WRITE}(?:{_GAP}(?:{_TO}|{_PLACE}))*[^\w@?!]*$")
_WITH_PAPERS = re.compile(
    rf"^[^\w@]*{_any('with including attaching enclosing and_(?:attach|include) z wraz_z')}"
    rf"{_GAP}{_some(_AROUND)}{_PAPER}"
    rf"|^[^\w@]*{_any('(?:i_)?(?:za|do)lacz(?:ajac)?')}{_GAP}{_some(_AROUND)}{_PAPER}"
    rf"|^[^\w@]*{_any('(?:in_order_)?to_apply (?:aby|zeby|by)_aplikowac')}(?:{_GAP}{_WHEN})*"
    rf"[^\w@]*$"
)
# 'We read your CV and send it to …': somebody else does it, and nobody is asked to
_SOMEBODY = re.compile(_any("we they he she who which recruiters?"))
_IF_YOU_DO = re.compile(
    rf"\b(?:if|when|once|after|before|unless|until) (?:you|they|candidates|applicants) "
    rf"(?:(?:already|do|will|only|still|first|have) )?(?:{_HAND_IN}|{_APPLY} (?:to|at|via|by)|sent)"
)

_REFUSES = re.compile(
    r"\b(?:not|never|no longer|cannot|dont|wont|unable|avoid|refrain|neither|nor|nie|ani)\b|n't\b|"
    r"\b(?:ignor\w*|delet\w*|discard\w*|disregard\w*|reject\w*|instead|usuwa\w*|zamiast)\b|"
    r"\b(?:from|z adres\w*)(?:\W+\w+){0,2}\W*@"  # 'our recruiters only write from …'
)
# These hold nobody back: 'don't hesitate to send', 'a cover letter is not required'
_ENCOURAGES = re.compile(
    r"\b(?:do not|don't|dont|nie) (?:hesitate|wait|worry|be shy|be afraid|delay|czekaj\w*|"
    r"zwlekaj\w*|wahaj\w*(?: sie)?|boj\w* sie)(?: to\b)?|\bbez wahania\b"
)
_NOT_REQUIRED = re.compile(
    r"\b(?:is|are|jest|sa)? ?(?:not|nie) (?:jest |sa )?(?:strictly )?(?:required|necessary|needed|"
    r"mandatory|obligatory|wymagan\w*|konieczn\w*|potrzebn\w*|obowiazkow\w*)"
)
# For somebody else, or for another purpose
_SOMETHING_ELSE = re.compile(
    r"\b(?:accommodat\w*|adjustment\w*|disabilit\w*|disabled|accessib\w*|niepelnosprawn\w*|"
    r"udogodnien\w*|dostepnosc\w*|referr\w*|referral\w*|employees?|pracowni\w*|polecen\w*|"
    r"privacy|data protection|ochron\w* danych|fraud\w*|scam\w*|phishing|oszust\w*|"
    r"agenc(?:y|ies)|agencj\w*|headhunt\w*|unsolicited|hired|onboarding|zatrudnieni\w*|"
    r"problem\w*|troubl\w*|difficult\w*|issues?|errors?|trudnosc\w*|klopot\w*|"
    r"(?:cannot|can't|unable|could not|does not|doesn't|not working)|"
    r"nie (?:dziala|mozesz|udalo)|"
    r"complain\w*|skarg\w*|reklamac\w*|applications? (?:status|numbers?|id|fees?)|status\w*|"
    r"(?:terms|rules|conditions|restrictions) (?:may )?apply)\b"
)
# 'For data roles, send your CV to …' leaves open whether this listing is one of them
_SOME_ROLES = re.compile(
    r"\bfor (?!(?:this|the|our|an?|all|any|both|your|intern\w*|student\w*|trainee\w*|"
    r"position|here) )[\w-]+ "
    r"(?:[\w-]+ ){0,2}(?:roles?|positions?|jobs|vacancies|candidates|applicants)\b"
)
_QUESTIONS = re.compile(
    r"\b(?:questions?|pytan\w*|enquir\w*|inquir\w*|doubts?|watpliwosc\w*|feedback|"
    r"(?:need|for|any) (?:help|support|assistance)|help ?desk|technical (?:help|support)|"
    r"support team|pomoc\w*|wsparci\w*)\b"
)
_INFORMATION = re.compile(
    r"\b(?:info|information\w*|details?|learn more|find out|informacj\w*|szczegol\w*|"
    r"contact\w*|kontakt\w*)\b"
)
# What may stand in front of a request without saying for whom it is: 'Sounds like you? Send …'
# Longer phrases come first, because the first one that fits is taken.
_OPENING = _any(
    r"(?:to|and)_work_with_us work_for_us (?:you|we|they|it|that|what)'(?:re|d|ll|s|ve) "
    r"here_offices? offices?_(?:in_)?here biur\w*_(?:w_)?here here_biur\w* w_here here \d+ i we "
    r"they it that what how where and or so then please interns? internships trainees? does "
    r"sounds? seems like love great good right perfect interesting excit(?:ed|ing) curious "
    r"motivated think fit meet joining about hear from with considered consideration "
    r"prepare look looking forward learn more info information details? any questions? "
    r"email e-mail write contact alternatively "
    r"next steps? process recruitment hiring cvs? resumes? applications? cover letters? "
    r"jak dla a i oraz lub wiec zatem ci cie ciebie tobie wam was z_nami rozwijac spelniasz "
    r"wymagania oczekiwania ofert\w* przygotuj\w* nasz\w* brzmi dobrze ciekaw\w* podoba pasuje "
    r"kontakt\w* pytan\w* w_razie wiecej informacj\w* proces\w* rekrutacj\w* cv aplikacj\w* "
    r"aplikuj\w* zgloszen\w* alternatywnie ewentualnie"
)
_IN_FRONT = re.compile(rf"{_OPENING}|{_TO_APPLY}|{_LEAD}|{_APPLY}|{_ELSEWHERE}|{_TO}")
_IN_FRONT_OR_WHEN = re.compile(rf"{_IN_FRONT.pattern}|{_WHEN}")
_AFTERWARDS = re.compile(
    rf"{_IN_FRONT.pattern}|{_AROUND}|{_PAPER}|{_WHEN}|{_PLACE}|"
    + _any(
        r"not nie required necessary needed mandatory optional obligatory wymagan\w* konieczn\w* "
        r"potrzebn\w* opcjonaln\w* is are be will let know get back soon possible latest advance "
        r"attachments? zalacznik\w* answer reply respond response within one two three few "
        r"weeks? (?:working_)?days? hours? early odpowie\w* odpowiad\w* ciagu tygodni\w* dni "
        r"najpozniej najszybciej r roku nazw\w* wpisujac wpisz podajac tresci wiadomosci"
    )
)
# After these words stands for whom or for what. There are few of them in a language.
_LIMITS = re.compile(
    _any(
        r"for if in from at as only who whose when unless based regarding concerning outside "
        r"(?:applies|apply|refers?|relates?)_to "
        r"dla jesli jezeli gdy tylko wylacznie w we(?=_(?:wr|wl|ws|fr|fl)) z ze do na przy spoza "
        r"dotyczy"  # The English 'we' is another word than the Polish one in 'we Wroclawiu'.
    )
    + r"(?P<whom>[^,;:()@?!]*)"
)
# 'jobs@… (London office)', 'jobs@… - London', 'jobs@…, London office.'
_ADDED = re.compile(
    r"^[^\w@]*?(?:[(\[](?P<inside>[^)\]@]*)|(?<!\S)-(?!\S)(?P<label>[^,;()@]*)|"
    r",\s*(?P<name>[\w-]+(?: [\w-]+){0,2})\s*(?:[.!;]|$))"
)
_CLAUSE_END = re.compile(r"[,;()]|(?<!\S)-(?!\S)|\b(?:and|or|but|if|i|oraz|lub|albo|ale|jesli)\b")

_ASKS_FOR_PAPERS = re.compile(rf"{_APPLY}|{_PAPER}|{_any('submit upload')}")
# With a refusal in the same sentence: 'We cannot accept applications by email'
_BY_EMAIL = re.compile(
    r"\b(?:by|via|through|per|droga|przez) (?:\w+ (?:or|and|nor|lub|ani|i) )?"
    r"(?:(?:e-?)?mail\w*|elektroniczn\w*)|"
    r"\b(?:(?:e-?)?mail(?:ed|em|owo|ow[aey]\w*)|e-?mail (?:applications?|cvs?|resumes?))\b"
)
_THIS_MAILBOX = re.compile(
    r"\b(?:this|the above|ten|tego|tym) (?:e-?mail|address|mailbox|inbox|adres\w*|mail\w*|"
    r"skrzynk\w*)\b"
)
# 'These instructions are for the London office', 'Only for the London office'
_THIS_PART = re.compile(
    r"\b(?:(?:this|these|the|ta|te|ten|to) (?:(?:above|following|next|previous) )?"
    r"(?:sections?|parts?|paragraphs?|instructions?|contacts?|steps|czesc|sekcja|instrukcj\w*)|"
    r"the (?:above|following)|(?:powyzsz|ponizsz)\w*(?: \w+)?) "
    r"(?:is|are|appl(?:y|ies)|refers?|relates?|jest|sa|dotycz\w*)\b|"
    r"^\W*(?:only|tylko|wylacznie) (?:for|in|from|if|dla|w|z|jesli|jezeli)\b"
)
_FOR_THEM_ONLY = re.compile(
    r"\b(?:applicants|candidates|applications|offices?|teams?|roles|positions|kandydat\w*) only\W*$"
)
_NO_EMAILS = re.compile(
    r"\b(?:do not|don't|dont|never) (?:\w+ ){0,2}e-?mails?\b|"
    r"\bno longer (?:\w+ )?(?:accept|tak|review|consider)\w*"
)
_NEAR = r"(?:[^\w@]+\w[\w'-]*){0,6}?[^\w@]+"
_BY = _any("through via on using at in by over przez poprzez na w za_pomoca za_posrednictwem")
_ONLINE = _any("online on-line https?")
_HOW = _any(  # 'exclusively', 'wylacznie'
    r"only just please also tylko jedynie mozna nalezy trzeba prosimy (?!apply)\w+ly \w+nie"
)
_HANDING_IN = _any(
    r"submit(?:ted)? send sent upload(?:ed)? complete accept(?:ed)? consider(?:ed)? received? "
    r"przyjmuj\w* rozpatr\w* (?:s|z)klada\w* zloz\w* (?:wy|prze|na)syl\w* (?:wy|prze)sl\w* slij\w*"
)
# Listings for software say 'build applications on our platform' and 'apply what you learn in real
# systems' as well. So 'apply' has to stand alone or before 'for', and papers need a verb.
_ON_A_PAGE = re.compile(
    rf"{_APPLY}(?:(?:{_GAP}(?:{_WHEN}|{_HOW})){{0,6}}{_GAP}|{_GAP}(?:for|to|na|do|with|z)\b{_NEAR})"
    rf"(?:{_BY}{_NEAR}{_ELSEWHERE}|{_ONLINE}|www\.)|"
    rf"{_HANDING_IN}{_NEAR}{_PAPER}{_NEAR}(?:{_BY}{_NEAR}{_ELSEWHERE}|{_ONLINE})|"
    rf"{_PAPER}{_NEAR}{_HANDING_IN}{_NEAR}(?:{_BY}{_NEAR}{_ELSEWHERE}|{_ONLINE})|"
    rf"^[^\w@]*{_PAPER}{_GAP}{_any('through via przez poprzez')}{_NEAR}{_ELSEWHERE}|"
    rf"{_ONLINE} {_PAPER}{_NEAR}{_HANDING_IN}|"
    rf"\b(?:click|press|hit|klik\w*)\b{_NEAR}{_any('apply aplikuj button przycisk\\w*')}|"
    rf"{_any('fill complete wypeln\\w*')}{_NEAR}{_any('form formularz\\w*')}"
)
_ONLY = re.compile(_any("only exclusively solely must tylko wylacznie jedynie musi musza"))
# 'You can also …'. A bare 'also' can mean 'you have to do that as well'.
_OR_ELSE = re.compile(
    r"\b(?:alternatively|(?:can|may|could) also|moz(?:na|esz|ecie) (?:tez|takze|rowniez)|"
    r"ewentualnie|alternatywnie)\b"
)


# A request is short. Text without an end could keep the patterns busy for minutes.
_LONGEST_REQUEST = 300


def rules_out_email(words: str) -> bool:
    """The whole listing takes no applications by email, whatever another sentence says."""
    words = _ENCOURAGES.sub(" ", words)
    if _NO_EMAILS.search(words) or (_ONLY.search(words) and _ON_A_PAGE.search(words)):
        return True
    if not _REFUSES.search(words):
        return False
    is_by_email = _BY_EMAIL.search(words) and _ASKS_FOR_PAPERS.search(words)
    return bool(is_by_email or _THIS_MAILBOX.search(words))


def refuses(words: str) -> bool:
    """'Do not send …'. But 'don't hesitate' and 'a cover letter is not required' refuse nothing."""
    return bool(_REFUSES.search(_NOT_REQUIRED.sub(" ", _ENCOURAGES.sub(" ", words))))


def offers_a_choice(words: str) -> bool:
    return bool(_OR_ELSE.search(words))


def asks_elsewhere(words: str) -> bool:
    """It asks for applications on a page. An email could then be wrong, or only a part of it."""
    return bool(_ON_A_PAGE.search(words)) and not offers_a_choice(words)


def _is_understood(words: str, known: re.Pattern[str]) -> bool:
    """Not one word is left when the known ones are taken out."""
    return not re.search(r"\w", known.sub(" ", words))


def is_about_this_opening(words: str, or_when: bool = False) -> bool:
    """What stands in front of a request names nothing that is unknown here."""
    return _is_understood(words, _IN_FRONT_OR_WHEN if or_when else _IN_FRONT)


def limits(words: str) -> bool:
    """It is for an office, a team, a place or a kind of person that is not known here."""
    return bool(_SOME_ROLES.search(words)) or any(
        not _is_understood(match["whom"], _AFTERWARDS) for match in _LIMITS.finditer(words)
    )


def is_kept_for_others(words: str) -> bool:
    """'This mailbox is for the London office only', in a sentence of its own."""
    if _THIS_MAILBOX.search(words) or _THIS_PART.search(words):
        return limits(words)
    return bool(_FOR_THEM_ONLY.search(words)) and not _is_understood(words, _AFTERWARDS)


def _is_for_this_opening(in_front: str, after: str) -> bool:
    if not is_about_this_opening(in_front) or limits(after):
        return False
    added = _ADDED.match(after)
    return not added or _is_understood(" ".join(filter(None, added.groups())), _AFTERWARDS)


def judge(before: str, after: str, has_next: bool, earlier: str = "") -> Verdict:
    """What the address between `before` and `after` is for.

    Both end at the addresses next to this one, if there are any. `before` can begin with a question
    or a heading that stood in front: 'Need an adjustment? Write to …'. `earlier` is what stands
    before the address in front of this one.
    """
    before = _ENCOURAGES.sub("please", _QUOTED.sub(" ", before))
    after = _QUOTED.sub(" ", after)
    nearby = _CLAUSE_END.split(after, maxsplit=1)[0]
    around = f"{before} @ {nearby if has_next else after}"
    if (
        _SOMETHING_ELSE.search(_NOT_REQUIRED.sub(" ", around))
        or _QUESTIONS.search(f"{before} @ {nearby}")
        or _IF_YOU_DO.search(before)
    ):
        return "something_else"
    if _SOME_ROLES.search(before):
        return "maybe"
    if found := _request(before, after):
        if limits(earlier) or not _is_for_this_opening(found.string[: found.start()], after):
            return "maybe"
        is_other_way = re.search(_OR, found.groupdict().get("joined") or "")
        if is_other_way or found.re is _EITHER or re.match(rf"[^\w@]*{_OR}", after):
            return "asked_too"
        return "asked"
    if _INFORMATION.search(f"{before} @ {nearby}"):
        return "contact"
    return "maybe" if re.search(rf"{_PAPER}|{_APPLY}", before) else "unclear"


def _request(before: str, after: str) -> re.Match[str] | None:
    if len(before) > _LONGEST_REQUEST:
        # Nobody looked at the rest, so this word, which is in no list, keeps the doubt.
        before = f"cut {before[-_LONGEST_REQUEST:]}"
    found = _EITHER.search(before)
    if not found:
        found = next((match for one in _REQUESTS if (match := one.search(before))), None)
    if not found and _WITH_PAPERS.search(after[:_LONGEST_REQUEST]):
        found = _WRITE_TO.search(before)
    if found and found.groupdict().get("joined"):
        return None if _SOMEBODY.search(before[: found.start("joined")]) else found
    return found
