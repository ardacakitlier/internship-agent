"""Made-up listings for `internship-agent dashboard --demo`.

No company, person or opening here is real. The numbers are only facts, as an assistant would read
them from a listing. Scores and reasons are worked out from them by the agent's own rules.
"""

from dataclasses import dataclass
from typing import Literal

from ..models import Cefr, ReplyKind

# 'manual' was filled in on the company's page, 'by_draft' sent by hand from a draft in Gmail.
Outcome = Literal[
    "new", "rejected", "offered", "draft", "unclear", "failed", "created", "cancelled", "by_draft",
    "manual", "skipped",
]  # fmt: skip

DEMO_PROFILE: dict[str, object] = {
    "name": "Mira Halden",
    "email": "mira@example.com",
    "links": {"portfolio": "https://example.com/mira"},
    "education": {
        "university": "Northbridge University of Technology",
        "degree": "Computer Engineering",
        "year": 3,
        "graduation": "2028",
    },
    "skills": ["Python", "SQL", "TypeScript", "Git", "Linux", "Docker"],
    "skill_levels": {
        "Python": "advanced",
        "SQL": "intermediate",
        "TypeScript": "beginner",
        "Git": "intermediate",
        "Linux": "beginner",
    },
    "interests": ["backend", "data engineering", "developer tools"],
    "projects": [
        {"name": "Trailmark", "description": "a web app that plans walks along the Vistula."}
    ],
    "languages": {"en": "C1", "pl": "B1", "de": "A2"},
    "home": {"lat": 52.2206, "lon": 21.0110},
    "campus": {"lat": 52.2560, "lon": 20.9890},
    "max_commute_minutes": 45,
    "weekly_busy": {
        "mon": ["08:00-12:00 lectures"],
        "tue": ["13:00-17:00 labs"],
        "wed": ["09:00-13:00 lectures", "14:00-16:00 project"],
        "thu": ["08:00-12:00 seminar"],
    },
    "message_language": "en",
}

# What only the CV needs. The profile does not list FastAPI and PostgreSQL, so the demo has advice.
DEMO_CV: dict[str, object] = {
    "title": "Computer Engineering student, backend and data",
    "summary": "Third-year student who likes small tools that do one thing well. I plan, build and "
    "run my own projects, and I write down why something works.",
    "education": ["Databases, algorithms, operating systems, computer networks"],
    "experience": [
        {
            "role": "Teaching assistant, first steps in programming",
            "organisation": "Northbridge University of Technology",
            "when": "Feb 2026 – Jun 2026",
            "points": [
                "Helped a group of 24 first-year students with their weekly exercises",
                "Wrote a script that runs their homework and explains the first mistake",
            ],
            "skills": ["Python", "Git"],
        },
        {
            "role": "Volunteer, lending desk",
            "organisation": "Riverside Tool Library",
            "when": "2025",
            "points": ["Moved the paper list of 300 tools into a small database"],
            "skills": ["SQL"],
        },
    ],
    "projects": [
        {
            "name": "Trailmark",
            "when": "2026",
            "points": [
                "Finds a walk for the time that is left, from 180 places and their opening hours",
                "Runs in containers on a small server that I look after myself",
            ],
            "skills": ["TypeScript", "FastAPI", "PostgreSQL", "Docker"],
        },
        {
            "name": "Quiet Hours",
            "description": "a command-line tool that mutes a computer during lectures.",
            "when": "2025",
            "skills": ["Python", "Linux"],
        },
        {
            "name": "Paper Boats",
            "description": "a puzzle game for the browser, with 40 levels.",
            "when": "2024",
            "skills": ["TypeScript"],
        },
    ],
    "certificates": ["English C1, 2025"],
}

# A calendar that the student imported: (weekday, start, end, title). It stands in this week and in
# the next one. Without times it is there the whole day.
EVENTS: tuple[tuple[int, str, str, str], ...] = (
    (0, "14:00", "15:30", "Study group"),
    (1, "10:00", "11:00", "Dentist"),
    (2, "12:30", "14:30", "Career fair"),
    (3, "18:00", "19:30", "Volleyball"),
    (4, "", "", "Databases report due"),
    (5, "11:00", "13:00", "Open day at the city library"),
)

# Real districts, so that travel times look right. (latitude, longitude)
PLACES: dict[str, tuple[float, float]] = {
    "Śródmieście": (52.2310, 21.0100),
    "Wola": (52.2360, 20.9580),
    "Mokotów": (52.1920, 21.0180),
    "Ochota": (52.2120, 20.9720),
    "Praga-Północ": (52.2540, 21.0350),
    "Żoliborz": (52.2680, 20.9830),
    "Włochy": (52.1900, 20.9300),
    "Wilanów": (52.1640, 21.0900),
    "Bielany": (52.2910, 20.9350),
    "Piaseczno": (52.0810, 21.0240),
}


# Roughly the city limits, for the stops of the map.
CITY_LIMITS: tuple[tuple[float, float], ...] = (
    (52.366, 20.960), (52.360, 21.060), (52.325, 21.100), (52.300, 21.115), (52.285, 21.215),
    (52.245, 21.270), (52.195, 21.255), (52.150, 21.245), (52.105, 21.200), (52.115, 21.140),
    (52.098, 21.060), (52.120, 20.980), (52.155, 20.940), (52.175, 20.860), (52.225, 20.862),
    (52.262, 20.870), (52.300, 20.855), (52.335, 20.890),
)  # fmt: skip


@dataclass(frozen=True)
class Role:
    summary: str
    tasks: tuple[str, ...]
    wanted: tuple[str, ...]
    reasons_for: tuple[str, ...]
    reasons_against: tuple[str, ...] = ()
    bonus: tuple[str, ...] = ()  # nice to have


ROLES: dict[str, Role] = {
    "backend": Role(
        "You will join a small backend team and build services that other teams rely on.",
        (
            "Write and test Python services, from the first idea to production",
            "Design tables and queries together with a senior engineer",
            "Take part in code reviews from your first week",
        ),
        ("Good basics in Python and SQL", "Comfort with Git", "Curiosity about how systems fail"),
        ("Python and SQL are the main tools", "Code review from the first week"),
        bonus=("Django or FastAPI", "PostgreSQL", "Docker"),
    ),
    "data": Role(
        "You will help turn raw events into tables that people can trust.",
        (
            "Build and monitor data pipelines in Python and SQL",
            "Write checks that notice bad data before a dashboard does",
            "Document data sets for analysts",
        ),
        ("SQL beyond simple joins", "Some Python", "An eye for detail"),
        ("Data pipelines match your interests", "SQL is used every day"),
        bonus=("Airflow or dbt", "Apache Spark"),
    ),
    "tools": Role(
        "You will work on the tools that our own engineers use every day.",
        (
            "Improve the command-line tool that starts our test environments",
            "Shorten build times and show where they go",
            "Collect feedback from the teams that use your work",
        ),
        (
            "Python or TypeScript",
            "Linux and Docker on a daily basis",
            "Interest in developer tools",
        ),
        ("Developer tools are one of your interests", "Linux and Docker are used daily"),
        bonus=("Go or Rust", "GitHub Actions"),
    ),
    "frontend": Role(
        "You will build parts of a web application that thousands of people use for work.",
        (
            "Turn designs into accessible React components",
            "Write tests for the parts that must not break",
            "Measure and improve loading times",
        ),
        ("TypeScript and React", "HTML and CSS without a framework", "Care for details"),
        ("TypeScript is the main language",),
        ("Mostly interface work, little backend",),
        bonus=("Next.js", "Playwright"),
    ),
    "fullstack": Role(
        "You will own small features from the database to the screen.",
        (
            "Build features in TypeScript and Python",
            "Watch how people use them, and improve them",
            "Fix real bugs with a mentor next to you",
        ),
        ("One of TypeScript or Python", "SQL basics", "First steps with React"),
        ("Python and TypeScript are both used", "A mentor for the whole internship"),
        bonus=("Node.js", "PostgreSQL"),
    ),
    "ml": Role(
        "You will support the team that trains and evaluates our models.",
        (
            "Prepare training data and describe its limits",
            "Run experiments and write down what they show",
            "Move one model from a notebook into a tested service",
        ),
        ("Python and PyTorch", "Statistics at university level", "Clear writing"),
        ("Python is the main language",),
        ("Expects experience with PyTorch",),
        bonus=("Docker", "scikit-learn"),
    ),
    "devops": Role(
        "You will learn how a platform with many services is kept running.",
        (
            "Automate routine work with Python and shell scripts",
            "Improve alerts so that they are fewer and more useful",
            "Join the team that reviews incidents",
        ),
        ("Linux and basic networking", "Docker and Kubernetes", "Calm under pressure"),
        ("Linux and Docker are on your list",),
        bonus=("Terraform or Ansible", "AWS, Azure or Google Cloud"),
    ),
    "qa": Role(
        "You will make sure that releases do not surprise anybody.",
        (
            "Write automated tests in Python",
            "Describe problems so clearly that they can be fixed the same day",
            "Plan tests together with developers",
        ),
        ("Python basics", "Patience", "Clear written English"),
        ("Tests are written in Python",),
        ("Testing is not one of your interests",),
        bonus=("pytest", "Selenium or Playwright"),
    ),
    "embedded": Role(
        "You will write software for small devices that measure air, light and movement.",
        (
            "Write drivers in C for new sensors",
            "Test devices in our lab",
            "Build small Python tools for measurements",
        ),
        ("C or C++", "Basics of electronics", "Laboratory work on site"),
        (),
        ("C is the main language and not on your list",),
    ),
    "analytics": Role(
        "You will answer questions with data and explain the answers to people without SQL.",
        (
            "Write queries and build reports",
            "Check whether a number means what everybody thinks it means",
            "Present findings to a product team",
        ),
        ("SQL", "Power BI or Tableau", "Clear communication"),
        ("SQL is the main tool",),
        ("Little programming beyond queries",),
    ),
    "security": Role(
        "You will help find weak points before somebody else does.",
        (
            "Review configurations and write small scanners in Python",
            "Help teams fix what you find",
            "Keep the list of known risks up to date",
        ),
        ("Networking and Linux", "Python scripting", "Discretion"),
        ("Python and Linux are used daily",),
        bonus=("AWS, Azure or Google Cloud",),
    ),
    "marketing": Role(
        "You will support campaigns and keep our channels up to date.",
        ("Prepare posts and newsletters", "Follow campaign results", "Coordinate with designers"),
        ("Good writing", "Basics of analytics", "Fluent Polish"),
        (),
        ("Not a technical position",),
    ),
}


@dataclass(frozen=True)
class Meeting:
    """`days` leads there from today: to the next of these weekdays, then to the next of those.

    So the demo looks the same on every day of the week.
    """

    days: tuple[tuple[int, ...], ...]
    start: str
    end: str
    place: str = ""


@dataclass(frozen=True)
class Listing:
    title: str
    company: str
    place: str  # a district, or 'remote'
    role: str
    source: str
    days_ago: int
    skill_match: int
    hours: int | None
    outcome: Outcome
    needs: tuple[tuple[str, Cefr], ...] = (("en", "B2"),)
    is_summer: bool = False
    by_rules: bool = False
    has_address: bool = True
    also_on: str = ""
    # What the company wrote, and how many days after the listing was found.
    answers: tuple[tuple[ReplyKind, int], ...] = ()
    is_judged: bool = True  # The student has said what the last answer means.
    office_days: int | None = None  # Hybrid work. 0: the listing does not say how many.
    has_own_cv: bool = False  # The student made a version of the CV for it.
    interview: Meeting | None = None
    asks: str = ""  # One more requirement, in the words of the listing.
    closes_in: int | None = None  # days from today
    is_closed: bool = False  # The company's page does not show it any more.


_WITH_CLASSES = ((0, 2, 3),)  # in the morning, so that the first interview clashes
_FRIDAY = (4,)
_PL: tuple[tuple[str, Cefr], ...] = (("pl", "C1"),)
_BOTH: tuple[tuple[str, Cefr], ...] = (("en", "B2"), ("pl", "B1"))

LISTINGS: tuple[Listing, ...] = (
    # Found by the newest search
    Listing("Backend Engineering Intern (Python)", "Tramline Labs", "Śródmieście", "backend",
            "greenhouse", 0, 94, 20, "offered", also_on="linkedin.com alert", office_days=2,
            has_own_cv=True),
    Listing("Data Platform Intern", "Lumenleaf", "Wola", "data", "ashby", 0, 89, 20, "offered",
            closes_in=9, asks="Open to students of every year of studies"),
    Listing("Developer Tools Intern", "Quillstack", "remote", "tools", "lever", 0, 91, 16, "new"),
    Listing("Stażysta / Stażystka ds. testów", "Oakthread", "Ochota", "qa", "adzuna", 0, 58, None,
            "new", _BOTH, by_rules=True),
    Listing("Embedded Software Intern", "Bursztyn Robotics", "Włochy", "embedded", "adzuna", 0, 41,
            40, "rejected"),
    Listing("Marketing Intern", "Copperpine", "Mokotów", "marketing", "pracuj.pl alert", 0, 18,
            None, "rejected", _PL),
    # This week
    Listing("Software Engineering Intern, Payments", "Amberline Payments", "Wola", "backend",
            "greenhouse", 1, 87, 20, "offered", also_on="adzuna", office_days=3),
    Listing("Full-stack Intern", "Paperkite Software", "Mokotów", "fullstack", "ashby", 1, 85, 20,
            "draft", has_own_cv=True),
    Listing("Site Reliability Intern", "Northlight Grid", "Wola", "devops", "smartrecruiters", 1,
            88, 32, "rejected"),
    Listing("Junior Data Analyst Internship", "Blue Samovar Analytics", "Śródmieście", "analytics",
            "linkedin.com alert", 1, 69, 16, "offered", has_address=False),
    Listing("Machine Learning Intern", "Nimbrook Health", "Mokotów", "ml", "greenhouse", 2, 78, 20,
            "offered", office_days=0, asks="Graduation between June 2028 and June 2029"),
    Listing("Platform Tools Intern", "Mazurka Cloud", "Śródmieście", "tools", "lever", 2, 88, 20,
            "failed"),
    Listing("Praktyki: administracja systemami", "Tindergrove", "Praga-Północ", "devops",
            "olx.pl alert", 2, 63, 30, "rejected", _PL),
    Listing("Frontend Intern (React)", "Fernweh Mobility", "Żoliborz", "frontend", "adzuna", 2, 74,
            20, "skipped", closes_in=-1),
    Listing("Security Engineering Intern", "Owlgate Security", "Wola", "security", "ashby", 3, 82,
            20, "by_draft", answers=(("received", 1), ("interview", 2)), has_own_cv=True),
    Listing("Data Engineering Intern", "Kestrelway", "Śródmieście", "data", "greenhouse", 3, 92, 20,
            "unclear"),
    Listing("QA Automation Intern", "Vistulane", "Ochota", "qa", "smartrecruiters", 3, 66, 20,
            "skipped", is_closed=True),
    Listing("Warehouse Systems Intern", "Oakthread", "Piaseczno", "backend", "adzuna", 3, 77, 20,
            "rejected"),
    Listing("Python Automation Intern", "Zapiekanka Studio", "Praga-Północ", "devops",
            "justjoin.it alert", 4, 80, None, "offered", has_address=False, office_days=2),
    Listing("Business Intelligence Trainee", "Amberline Payments", "Wola", "analytics",
            "greenhouse", 4, 64, 20, "cancelled"),
    Listing("Firmware Intern", "Northlight Grid", "Bielany", "embedded", "smartrecruiters", 4, 38,
            32, "rejected"),
    Listing("Web Platform Intern", "Quillstack", "remote", "frontend", "lever", 5, 73, 16,
            "manual"),
    Listing("Backend Intern, Search", "Paperkite Software", "Mokotów", "backend", "ashby", 5, 90,
            20, "by_draft", also_on="linkedin.com alert", answers=(("interview", 4),),
            is_judged=False, office_days=2),
    Listing("Stażysta w dziale analiz", "Blue Samovar Analytics", "Śródmieście", "analytics",
            "pracuj.pl alert", 5, 61, 40, "rejected", _PL),
    # Last week
    Listing("Cloud Infrastructure Intern", "Mazurka Cloud", "Śródmieście", "devops", "lever", 7, 81,
            20, "by_draft", answers=(("rejection", 4),)),
    Listing("Summer Internship: Data and Tools", "Lumenleaf", "Wola", "data", "ashby", 7, 86, 40,
            "created", is_summer=True),
    Listing("Mobile QA Intern", "Fernweh Mobility", "Żoliborz", "qa", "adzuna", 8, 59, 20, "new",
            by_rules=True),
    Listing("Research Engineering Intern", "Nimbrook Health", "Mokotów", "ml", "greenhouse", 8, 71,
            32, "rejected"),
    Listing("Internal Tools Intern", "Kestrelway", "Śródmieście", "tools", "greenhouse", 9, 88, 16,
            "by_draft", answers=(("received", 1), ("interview", 6)),
            interview=Meeting(_WITH_CLASSES, "11:00", "12:00", "ul. Przykładowa 20, Śródmieście"),
            has_own_cv=True),
    Listing("Junior SOC Intern", "Owlgate Security", "Wola", "security", "ashby", 9, 68, 30,
            "rejected", _BOTH),
    Listing("React Developer Intern", "Copperpine", "Mokotów", "frontend", "justjoin.it alert", 10,
            70, 20, "skipped"),
    Listing("Data Quality Intern", "Vistulane", "Ochota", "data", "smartrecruiters", 11, 84, 20,
            "manual", also_on="indeed.com alert", answers=(("interview", 8),),
            interview=Meeting((*_WITH_CLASSES, _FRIDAY), "14:00", "14:45",
                              "https://meet.example.com/demo")),
    Listing("Robotics Software Intern", "Bursztyn Robotics", "Włochy", "embedded", "adzuna", 12, 52,
            None, "new", by_rules=True),
    Listing("Growth Marketing Intern", "Zapiekanka Studio", "Praga-Północ", "marketing",
            "olx.pl alert", 12, 15, 20, "rejected", _PL),
    # Earlier
    Listing("API Engineering Intern", "Tramline Labs", "Śródmieście", "backend", "greenhouse", 15,
            89, 20, "by_draft", answers=(("rejection", 9),)),
    Listing("Analytics Engineering Intern", "Lumenleaf", "Wola", "data", "ashby", 17, 83, 20,
            "skipped"),
    Listing("Test Engineering Trainee", "Northlight Grid", "Wilanów", "qa", "smartrecruiters", 19,
            74, 20, "cancelled"),
    Listing("Full-stack Trainee", "Tindergrove", "Wilanów", "fullstack", "adzuna", 21, 79, 20,
            "skipped"),
    Listing("Computer Vision Intern", "Bursztyn Robotics", "Włochy", "ml", "adzuna", 24, 57, 40,
            "rejected"),
    Listing("Platform Engineering Intern", "Amberline Payments", "Wola", "backend", "greenhouse",
            27, 86, 20, "by_draft", answers=(("interview", 6), ("job_offer", 16))),
    Listing("Open Source Tooling Intern", "Quillstack", "remote", "tools", "lever", 31, 90, 16,
            "manual", answers=(("rejection", 12),)),
    Listing("Backend Intern, Bookings", "Fernweh Mobility", "Żoliborz", "backend", "adzuna", 34,
            82, 20, "manual"),
    Listing("Data Migration Intern", "Oakthread", "Ochota", "data", "adzuna", 36, 75, 20,
            "skipped"),
    Listing("Python Developer Intern", "Vistulane", "Ochota", "backend", "smartrecruiters", 39, 84,
            20, "manual"),
    Listing("Data Analyst Intern", "Blue Samovar Analytics", "Śródmieście", "analytics",
            "linkedin.com alert", 41, 72, 20, "manual", answers=(("rejection", 19),)),
)  # fmt: skip
