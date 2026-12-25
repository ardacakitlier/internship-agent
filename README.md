# InternOS

**Your personal AI-powered internship operating system.**

[![CI](https://github.com/ardacakitlier/internship-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ardacakitlier/internship-agent/actions/workflows/ci.yml)

InternOS looks for internships in Warsaw every morning, drops the ones that do not fit your
timetable or commute, and tells you about the rest on Telegram. If you press **Prepare application**, it writes the
email, shows you exactly what will be sent, and sends it only after you press **Send**. A dashboard
on your own computer shows what was found, why it fits, and what happened to every application.

It is made for students, who have to fit an internship around classes: hours per week, required
Polish and the trip from the university matter as much as the job itself.

![The overview in dark mode: what waits for an answer, the button that searches for new listings, 45 internships found and the best matches](docs/screenshots/overview-dark.png)

*Every picture here is the running demo. The student, the companies and the listings are made up.*

## Try it with one command

You need no accounts and no keys. Get the code:

```
git clone https://github.com/ardacakitlier/internship-agent.git
cd internship-agent
```

With [Docker](https://docs.docker.com/get-started/get-docker/), run this and open
<http://127.0.0.1:8765>:

```
docker compose up --build
```

Or with Python 3.12 and [Node.js](https://nodejs.org/) 22.22.2, or newer ones. This opens the page
by itself:

```
python install.py --demo        # Windows: py install.py --demo
```

The first start takes a few minutes, because it downloads packages and builds the pages. The demo
builds a made-up student, 45 listings and a month of history in a temporary folder and deletes it
when you press Ctrl+C. It never opens your own profile, database or `.env`.

## What it does

| | |
|---|---|
| **Finds** | [52 companies' career pages](docs/sources.md), Adzuna and your job alert emails, every day or when you press a button, without duplicates |
| **Judges** | hours per week against your classes, required languages, the trip from home and from the university, skills, and a score that explains itself |
| **Applies with you** | a letter, an exact preview, and nothing leaves before you press Send. It can notice answers, and asks you what they mean |
| **Calendar** | classes from an `.ics` file, interviews, clashes, reminders, and when to leave home |
| **Commute** | travel times to every stop in Warsaw, and remote, hybrid and office work side by side |
| **Skills** | which technologies the listings ask for, and which of them would open the most for you |
| **CV** | a PDF in the order that a listing asks for, a check of what programs can read in it, and which version each company got. It invents nothing |
| **Analytics** | how many applications were answered, how long that took, weeks, companies and positions, and what the AI cost |

| | |
|---|---|
| ![One internship: how it fits the week, the commute, the languages and the skills, and how its score came about](docs/screenshots/internship.png) | ![One week with classes, imported events, two interviews, a clash, and the free hours](docs/screenshots/calendar.png) |
| ![The commute page: remote, hybrid and office work compared, a map of travel times, and the trips](docs/screenshots/commute.png) | ![Analytics: submitted applications, how many were answered, how long answers take, and the steps from a listing to an application](docs/screenshots/analytics.png) |

English and Turkish, dark and light, and everything works with the keyboard. The
[guide](docs/guide.md) shows the other pages and explains each part.

## How it works

```mermaid
flowchart LR
    S[Career pages, Adzuna,<br>job alert emails] --> P
    subgraph pc [Your computer]
        P[Search: rules read,<br>rank and decide] <--> D[(SQLite)]
        B[Bot: preview, approve,<br>track answers] <--> D
        D -->|read only| W[Dashboard:<br>FastAPI and React]
        W -->|search now| P
    end
    P <-.->|optional, counted first| K[Claude API]
    B <-->|you decide| T[Telegram]
    B -->|only after Send| G[Gmail]
```

Python, SQLite, Pydantic and FastAPI. React, TypeScript, Vite, Tailwind CSS, TanStack Query and
Recharts. The [architecture](docs/architecture.md) has the details and the reasons.

**Worth a look**

- **The model reads, Python decides.** Claude turns a listing into facts, and ordinary, tested code
  compares them with your profile ([`scoring.py`](src/internship_agent/scoring.py)). Without a key,
  rules do the reading for free.
- **A good match is not the same as being allowed to apply.** Missing skills lower the score, and the
  page shows every point of it, but they never stop you: an internship can teach them. Hours, graduation,
  year of studies and languages are read from English and Polish listings and compared one by one, next to
  the sentence that says so ([`eligibility.py`](src/internship_agent/eligibility.py)).
- **No email is sent twice by itself.** One `UPDATE` claims it with every condition in it. If the answer
  of the mail server is lost, the program does not guess and does not send again: it asks you to look
  ([`claim_draft` in `store.py`](src/internship_agent/store.py)).
- **A route planner without a map service.** The
  [Connection Scan Algorithm](https://arxiv.org/abs/1703.05997) runs over about 168,000 hops of
  Warsaw's timetable and gives the time to every stop in about a second
  ([`transit.py`](src/internship_agent/transit.py)).
- **AI costs have a limit before they happen.** Every request is counted before it leaves, and nothing
  is asked twice ([`budget.py`](src/internship_agent/budget.py)).
- **Searching and acting are separate permissions.** The dashboard can start a search, and that is all it can
  start. The web client of a search refuses every request that could send something, and a test checks that
  neither of them even loads the code for emails, Telegram or the paid AI
  ([`discovery.py`](src/internship_agent/discovery.py)).
- **A daily run without a server.** Windows starts a small program every half hour. It looks whether today in
  Poland is still to be done, and nearly always ends within a second. Sleep, a crash, no internet, a clock change
  or a second copy lead to one search and one message a day ([`daily.py`](src/internship_agent/daily.py)).
- **It asks before it reads.** Only public job APIs, and career pages that `robots.txt` leaves open. Sites that
  do not want programs are [left out, with the reason](docs/sources.md#what-is-not-read-and-why).
- **Tested without the internet.** More than 1,800 Python tests, 180 tests of the pages and 67 in a real
  browser, accessibility included. Claude, Telegram and Gmail are replaced by pretend ones. CI runs
  them on Windows and Linux, and starts the Docker image.

## Safety

- **You have the last word on every application.** An email leaves only after a button press on a preview of
  that same email, and a yes to one application is no yes to another. The CV can be opened from the preview. If
  the recipient, your CV or your details change in between, you get a new preview. No answer means no email.
- Searching sends nothing about you: no name, no CV, no address. It applies nowhere and fills in no form.
- The daily run can only search and write one summary to you. Its way out leads to `sendMessage` of Telegram and
  nowhere else, and the summary holds what the listing says and how well it fits, but nothing about you.
- Test mode is the default. Emails are saved as files until `SEND_EMAILS=true`. Every preview says
  which of the two Send does, and a preview from test mode never sends a real email.
- The AI is off by default. If you use it, it never gets your surname, contact details, timetable, or
  where your home and university are.
- The recipient is taken from the listing by a regular expression, never from the model, because a
  listing is text from strangers and could contain instructions.
- The bot listens to one Telegram account: the one that sent the code from your own terminal. Everybody else gets
  no answer. The dashboard answers this computer only, and no other website
  can press its button.
- `private/` and `.env` are ignored by git and stay out of the Docker image. This repository contains
  only a made-up profile.

## Set it up for yourself

After `python install.py`, activate the environment and answer some questions:

```
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
internship-agent setup          # asks about you, your week and your keys
internship-agent preview        # real listings in the terminal, nothing is sent
internship-agent check          # tests every connection
internship-agent demo --telegram   # made-up listings in your own bot, to try the buttons
internship-agent start          # talks on Telegram: search, prepare, approve, track
internship-agent dashboard      # in a second terminal: your data in the browser
internship-agent daily on       # Windows: a search and a short summary every morning, without a window
```

Put your CV at `private/cv.pdf`, or let the program [make one](docs/guide.md#your-cv). A Telegram bot
is needed, and everything else is optional and free, except the Claude API.
[Running InternOS](docs/running.md) has the accounts, the same steps with Docker, updates, and
**backup and restore**.

## Limits

- It is for one person on one computer, for internships in Warsaw. The dashboard has no login.
- Many companies accept applications only through a form on their site. For those, the bot writes the
  letter and gives the link, and you fill in the form.
- Without Claude, matching is by keywords, so expect some odd scores.
- It notices answers only in the Gmail inbox that sends your applications. The rules were tested on
  made-up emails, not on real ones.
- CI runs the Docker setup on Linux. It was not tried with Docker Desktop on Windows or macOS.

The guide has [all of them](docs/guide.md#limits).

## Documentation

| | |
|---|---|
| [Guide](docs/guide.md) | what each part does, with pictures |
| [Sources](docs/sources.md) | which companies and sites are read, which are not and why, and how to add one |
| [Running InternOS](docs/running.md) | installation, Docker, accounts, updates, backup and restore, problems |
| [AI modes and limits](docs/ai-modes.md) | what the paid API is used for, limits, settings, and a benchmark |
| [Architecture](docs/architecture.md) | design, API, privacy and security, and what each file does |

The repository, the Python package and the command keep their first name, `internship-agent`.

## Development

```
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check . && mypy
```

For the pages, in `frontend/`:

```
npm ci
npm run dev             # with "internship-agent dashboard" running, reloads while you edit
npm run lint && npm run format:check && npm run typecheck
npm test                # components, with a pretend API
npm run build
npx playwright install chromium
npm run e2e             # a real browser against the real demo
npm run screenshots     # takes the pictures in docs/screenshots again
```

After a change to the API, run `python -m internship_agent.dashboard.contract` and then
`npm run api:types`.

## Data

Timetable: Miasto Stołeczne Warszawa (ZTM), as a
[GTFS feed by Mikołaj Kuranowski](https://mkuran.pl/gtfs/). Address search: ©
[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, through Nominatim. Listings:
the companies' public career pages and Adzuna.

The PDFs use [Source Sans 3](https://github.com/adobe-fonts/source-sans) by Adobe, under the
[SIL Open Font License](src/internship_agent/fonts/OFL.txt). They are written with
[fpdf2](https://py-pdf.github.io/fpdf2/) (LGPL-3.0) and read with
[pypdf](https://pypdf.readthedocs.io/) (BSD).
