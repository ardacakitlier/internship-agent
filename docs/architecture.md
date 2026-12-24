# Architecture

One Python program with one SQLite file. `internship-agent start` searches, talks on Telegram and
sends. `internship-agent dashboard` shows what is in the file. They share the modules that decide, but
they run apart, and either works without the other.

## From a listing to an answer

```mermaid
flowchart LR
    A[Company career pages] --> D[Internships only, no duplicates]
    B[Adzuna] --> D
    C[Job alert emails] --> D
    D --> R[Free rules read every listing and rank them]
    R -->|best first, within your limits| E[Claude reads the listing]
    R -->|free mode, or no AI left today| F
    E --> F[Python decides: language, hours, commute, score]
    F --> G[Telegram: Apply or Skip]
    G --> H[Exact email preview]
    H -->|Send pressed| I[Gmail]
    I -->|off by default| J[Rules notice an answer]
    J --> K[Telegram: you say what it means]
```

## Decisions behind it

| Decision | Why |
|---|---|
| The model reads, Python decides | The same facts always give the same decision, every rejection has a reason, and the rules can be tested without paying for a request |
| Rules alone are enough | The program is useful without a key. The AI improves the reading, within limits that are counted before a request leaves |
| SQLite, one file, no server | One person uses it. A backup is one file, and there is nothing to administer |
| States change in one `UPDATE` with all its conditions | Two presses, or two programs at once, cannot send an email twice |
| An unknown delivery stays unknown | Sending again could apply twice, and assuming success could lose an application. Only the student can look |
| Applying only on Telegram, the pages only read | There is one way to send, with one approval, and nothing on a web page can start it |
| Travel times are computed here | No map service learns where the student lives or looks for work |
| The recipient of an email comes from a regular expression | A listing is text from strangers and could contain instructions for a model |

## The dashboard

```mermaid
flowchart LR
    subgraph agent [internship-agent start]
        P[Search and decisions] --> W[(private/agent.db)]
        T[Telegram: approve, send, track] --> W
    end
    subgraph dashboard [internship-agent dashboard]
        W -->|read-only connection| V[Views: what may be shown]
        V --> A[FastAPI, GET only]
        A --> B[React pages, same address]
    end
```

- **Python decides, the pages only show.** Scores, "strong match", free hours, commute, limits and
  costs come from the modules that the agent itself uses. The browser does no such calculation.
- **One contract.** The types of the pages are generated from the API's OpenAPI description. A test
  fails when the two differ.
- **Safe next to the bot.** Every request opens SQLite in read-only mode, reads one consistent
  snapshot and closes it.
- **Another language** is one more file next to [`en.json`](../frontend/src/i18n/en.json) and
  [`tr.json`](../frontend/src/i18n/tr.json), named in `i18n/index.ts` and `lib/preferences.ts`. A test
  checks that every text and plural form is there.

Python, FastAPI, Pydantic, Uvicorn and SQLite. React, TypeScript, Vite, Tailwind CSS, Radix
primitives in the style of shadcn/ui, TanStack Query, React Router, Recharts and react-i18next.

## The API

While the dashboard runs, its API is described at `http://127.0.0.1:8765/api-docs/index.html`, and
as OpenAPI at `/api/v1/openapi.json`. The documentation is served from your computer too.

| Address | Answer |
|---|---|
| `/api/v1/health` | version, and whether this is the demo |
| `/api/v1/overview` | the numbers and lists of the first page |
| `/api/v1/jobs`, `/api/v1/jobs/{id}`, `/api/v1/jobs/filters` | listings, one listing, what can be filtered |
| `/api/v1/applications` | states of applications, without letters or recipients |
| `/api/v1/calendar`, `/api/v1/calendar/interviews.ics` | one week, and the interviews to come as a calendar file |
| `/api/v1/cv` | the CV without contact details, what a program finds in the file, and its versions |
| `/api/v1/analytics` | the course of the applications, answers, weeks and months, groups and AI cost |
| `/api/v1/usage` | limits, tokens and estimated cost |
| `/api/v1/profile`, `/api/v1/settings` | what is safe to show of both |

## Privacy and security

- It listens on `127.0.0.1` only. The one exception is a container, where that address would be the
  container itself: there, Docker opens the port for this computer only. It has no login, so do not
  put it behind a proxy or a tunnel.
- Requests from other websites and for other host names are refused.
- Every answer is built from a list of allowed fields. Keys, passwords, tokens, your email address,
  phone number, home location, letters, recipients and the address of a linked calendar are on
  none of them. A test fills all of them in and searches every answer for them.
- The CV page shows the words of your CV, but not your contact details, and never the PDF itself.
- Listings are text from strangers. They are shown as plain text, only `http` and `https` links can
  be opened, and the page runs no script but its own.
- Fonts, icons and documentation are part of the build. The pages load nothing from the internet,
  and nothing is measured or reported.

What else is guarded, and where:

| Risk | Answer |
|---|---|
| A listing that tries to give the model instructions | The model only fills in facts. Decisions, limits and recipients come from code |
| A calendar from somebody else | Its size and the number of its events are limited, and events that make no sense are left out |
| A backup that is damaged or not ours | Checked as a whole first: names of files, content, database, and whether every version of the CV has its file. Nothing can land outside `private/`, and nothing is replaced |
| An old button on Telegram | It names one listing by number, and Send only holds for the email, the CV and the way of sending (test or real) in its own preview. After a restore, new numbers start at a random place |
| A key in a log | Addresses with keys are not logged, and errors are described without them. An unexpected problem is logged with its type and place, never its text |
| Files that other accounts could read | On Linux and macOS, `setup`, `backup` and `restore` close `.env`, `private/` and the backup to them |
| Something personal in the Docker image | `.dockerignore` lets in only the source files that are named there, and CI checks it with decoy files |
| A container that is open to the network | The port is opened for this computer only. `--container` is refused outside a container |

## Files

| File | What it does |
|---|---|
| `sources/` | one module per kind of source |
| `assistant.py` | reads listings and writes letters, with Claude or with rules |
| `budget.py` | limits, usage log and `/usage` |
| `settings.py` | `.env`, AI modes and their default limits |
| `identity.py` | whether two listings are the same opening |
| `requirements.py` | what a listing demands in its own words: hours, period, studies, graduation, languages |
| `eligibility.py` | those demands compared with the profile, one by one |
| `scoring.py`, `schedule.py` | the score and the decision, and the free hours |
| `transit.py` | timetable and travel times |
| `workplace.py` | remote, hybrid or in the office |
| `skills.py` | which technologies a listing names, which of them you have and how well, and the score by keywords |
| `cv.py` | the words of the CV, their order for a listing, and the advice |
| `cv_pdf.py`, `cv_check.py` | writes the PDF, and reads one like the program of an employer |
| `cv_files.py`, `cv_commands.py` | versions on the disk, and `internship-agent cv` |
| `pipeline.py` | one search, from sources to offers |
| `bot.py`, `telegram.py` | the conversation |
| `agenda.py` | clashes, free time, usual week and reminders |
| `ics.py`, `when.py`, `planner.py` | calendar files, times written by hand, and the calendar on Telegram |
| `inbox.py`, `replies.py` | reading the inbox, and what an answer seems to mean |
| `store.py` | SQLite: what was seen, offered, sent and answered, and every AI request |
| `cli.py`, `app.py`, `wizard.py` | the commands, the loop of `start`, and the questions of `setup` |
| `backup.py`, `private_files.py` | backup and restore, and files that only their owner may read |
| `dashboard/api.py`, `security.py`, `server.py` | addresses, protection and the local server |
| `dashboard/queries.py`, `views.py`, `schemas.py` | reading SQLite, choosing what may be shown, and its shape |
| `dashboard/calendar.py`, `commute.py`, `skills.py`, `cv.py` | one week, the city, the skills and the CV, as their pages draw them |
| `dashboard/analytics.py`, `positions.py` | rates, trends and groups, and what kind of job a title names |
| `dashboard/demo.py` | the made-up student and a month of history |
| `frontend/src/pages`, `job`, `layout`, `components` | the pages and their parts |
| `install.py`, `Dockerfile`, `compose.yaml` | the two ways to install and start it |
