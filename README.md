# InternOS

**Your personal AI-powered internship operating system.**

[![CI](https://github.com/ardacakitlier/internship-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ardacakitlier/internship-agent/actions/workflows/ci.yml)

InternOS looks for internships in Warsaw every morning, drops the ones that do not fit your
timetable or commute, and tells you about the rest on Telegram. If you press **Prepare application**, it writes the
letter, shows you the whole email, and puts it into your Gmail as a draft if you want that. **You type in the
recipient and send it yourself. The program does neither.** A dashboard on your own computer shows what was found, why it fits, and what
happened to every application.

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
| **Applies with you** | a letter, an exact preview, and a [draft in your Gmail](docs/gmail.md) that you send yourself. It can notice answers, and asks you what they mean |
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
    B -->|a draft, if you ask| G[Gmail]
    G -->|you add the address<br>and send it| C[Company]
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
- **It cannot send an email, although Google would let it.** Google has no permission for drafts alone. So the
  only web client that reaches Gmail has a list of the few requests that may leave, and tests check that nothing
  else gets through ([`drafting_client` in `web.py`](src/internship_agent/web.py)).
- **One listing, one draft.** One `UPDATE` claims it with every condition in it. If the answer of Gmail is lost, the
  program does not guess and does not try again: it asks you to look
  ([`claim_draft` in `store.py`](src/internship_agent/store.py)).
- **A draft has no recipient, on purpose.** An earlier version read the address out of the listing. Its rules became
  long, and independent tests still found an address of another office that got through. So the feature was taken out: the
  fields stay empty, and you type the address in from the official listing. Four layers check this, each for itself, and
  one of them looks at the bytes that would leave for Google
  ([the decision](docs/architecture.md#why-a-draft-has-no-recipient)).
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
- **Tested without the internet.** More than 2,700 Python tests, 190 tests of the pages and 67 in a real
  browser, accessibility included. Claude, Telegram and Gmail are replaced by pretend ones. CI runs
  them on Windows and Linux, and starts the Docker image.

## Safety

- **You send every application yourself.** InternOS has no code that sends an email. A draft is created only after a
  button press on a preview of that same email, and a yes to one application is no yes to another. If the
  letter, your CV, your details or the listing change in between, you get a new preview.
- **You type in every recipient yourself.** To, Cc and Bcc are always empty in a draft, also when the listing names
  an address. The program shows the link of the listing and how the company takes applications.
- **A draft is not an application.** The two are kept apart everywhere, and only you say "I applied".
- Company, position, letter and CV have to belong to the same listing, and a listing that has ended
  gets no draft. Neither does a CV with other contact details than your profile, or another Gmail account.
- Searching sends nothing about you: no name, no CV, no address. It applies nowhere and fills in no form.
- The daily run can only search and write one summary to you. Its way out leads to `sendMessage` of Telegram and
  nowhere else, and the summary holds what the listing says and how well it fits, but nothing about you.
- Without a connected Gmail account, a draft is only a file. Connecting it needs no password and no app password,
  and the permission cannot read your inbox. You can take it back at any time.
- The AI is off by default. If you use it, it never gets your surname, contact details, timetable, or
  where your home and university are.
- A listing is text from strangers and could contain instructions. Nothing in it can choose a recipient, start a
  draft or change a limit.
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
internship-agent gmail on       # optional: drafts in your Gmail, see docs/gmail.md
```

Put your CV at `private/cv.pdf`, or let the program [make one](docs/guide.md#your-cv). A Telegram bot
is needed, and everything else is optional and free, except the Claude API.
[Running InternOS](docs/running.md) has the accounts, the same steps with Docker, updates, and
**backup and restore**.

## Limits

- It is for one person on one computer, for internships in Warsaw. The dashboard has no login.
- Most companies accept applications only through a form on their site. For those, the bot writes the
  letter and gives the link, and you fill in the form. How a company takes applications is read from words, so
  look at the official listing before you use a draft.
- Without Claude, matching is by keywords, so expect some odd scores.
- It notices answers only in your Gmail inbox, and only if you allow it. The rules were tested on
  made-up emails, not on real ones.
- CI runs the Docker setup on Linux. It was not tried with Docker Desktop on Windows or macOS.

The guide has [all of them](docs/guide.md#limits).

## Documentation

| | |
|---|---|
| [Guide](docs/guide.md) | what each part does, with pictures |
| [Sources](docs/sources.md) | which companies and sites are read, which are not and why, and how to add one |
| [Running InternOS](docs/running.md) | installation, Docker, accounts, updates, backup and restore, problems |
| [Gmail drafts](docs/gmail.md) | what the permission means, how to connect your account step by step, and how to take it back |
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
