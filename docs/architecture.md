# Architecture

One Python program with one SQLite file. `internship-agent start` searches, talks on Telegram and
prepares applications. `internship-agent dashboard` shows what is in the file, and can start a search. A task of Windows searches
once a day and writes a summary. They share the modules that find and decide, but they run apart, and each works
without the others.

## From a listing to an answer

```mermaid
flowchart LR
    A[52 career pages] --> D[Internships only, no duplicates]
    B[Adzuna] --> D
    C[Job alert emails] --> D
    D --> R[Free rules read every listing and rank them]
    R -->|best first, within your limits| E[Claude reads the listing]
    R -->|free mode, or no AI left today| F
    E --> F[Python decides: language, hours, commute, score]
    F --> G[Telegram: daily summary,<br>and Prepare or Skip after /search]
    G --> H[Exact email preview]
    H -->|button pressed| I[Draft in Gmail,<br>without a recipient]
    H -->|the company takes them<br>only on its page| O[The company's own page]
    I -->|you type in the address,<br>send it, then say so| L[Applied]
    O -->|you apply, then say so| L
    L -->|off by default| J[Rules notice an answer]
    J --> K[Telegram: you say what it means]
```

## Decisions behind it

| Decision | Why |
|---|---|
| The model reads, Python decides | The same facts always give the same decision, every rejection has a reason, and the rules can be tested without paying for a request |
| Rules alone are enough | The program is useful without a key. The AI improves the reading, within limits that are counted before a request leaves |
| SQLite, one file, no server | One person uses it. A backup is one file, and there is nothing to administer |
| The program prepares, the student sends | A wrong application cannot be taken back. A draft can be read, changed and deleted, so the last step is a person's |
| Sending is impossible, not only forbidden | The permission of Google would allow it. So there is no code that sends, and the one web client that reaches Gmail refuses every request that is not in its list |
| Four calls to Google with `httpx`, and not Google's library | That library brings every method of Gmail along, also the ones that send. Four calls are easy to read, to limit and to test |
| States change in one `UPDATE` with all its conditions | Two presses, or two programs at once, cannot create two drafts for one listing |
| An unknown outcome stays unknown | Trying again could make a second draft, and assuming success could lose an application. Only the student can look |
| "Draft created" and "applied" are two states | The program does not see what happens in Gmail. Only the student knows whether an application was sent |
| Searching and acting are apart | `discovery.py` can find, judge and store. Emails, messages and the paid AI are in modules that it does not import, so a mistake in a search cannot apply anywhere |
| The daily run is a short program that is started often, not a service | Between two starts, nothing runs that could hang, leak or need a restart. The program decides what is due, so the time in Poland, sleep, restarts and a crash are ordinary code with ordinary tests, and not settings of the Task Scheduler |
| How far a day is stands in the database, and is saved before each step | A program that ends anywhere goes on from there. A search that breaks is tried six times a day at most |
| Told twice is better than never | A listing is noted after Telegram has taken it. Only a crash in between, or a lost answer, can repeat a message |
| Applying only on Telegram | There is one way to a draft, with one approval for each application, and nothing on a web page can start it |
| Only sites that allow programs | A source that has to be tricked breaks often and can end in a block. [Which ones, and why not the others](sources.md) |
| Every company is a source of its own | One that fails is named and holds up nobody. Only a page that was read completely can say that a listing is gone |
| Travel times are computed here | No map service learns where the student lives or looks for work |
| A draft has no recipient | An address in a listing can be of another office, for questions, or of a stranger, and a CV that was sent cannot be taken back. [More below](#why-a-draft-has-no-recipient) |
| How to apply is said, and not decided | A listing that takes applications only on a page gets no draft, because that would lead to the wrong way. In every other case the student looks, and "not stated" is an answer |

## From a press to a draft

```mermaid
flowchart LR
    P[Button pressed] --> C{Listing open, company,<br>position, letter and CV<br>belong together?}
    C -->|no| N[The reason, and the<br>company's own page]
    C -->|yes| U{Same email as in<br>the preview, first press?}
    U -->|no| V[A new preview,<br>or already done]
    U -->|claimed in one UPDATE| W{Is it the Gmail account<br>of the profile?}
    W -->|no, or no answer| F
    W -->|yes, with the same key| G[One request to Gmail]
    G -->|refused| F[Failed: a new press may try again]
    G -->|answer lost| Q[Unclear: the student<br>looks in Drafts]
    G -->|created| R[Read back and compared]
    R --> S[Draft created, no recipient,<br>not an application]
    S -->|you address and send it,<br>and press I applied| A[Applied]
```

Five modules share this, and each has one job. `application_method.py` reads from the words of a listing whether the company
takes applications by email, only on its page, or does not say. `message.py` builds the email. `draft_check.py` compares
listing, letter and CV. `google_account.py` signs in with OAuth 2.0
for desktop programs, with PKCE and an answer on 127.0.0.1, and keeps one key. `gmail.py` creates the draft and reads it again.
Both of the last two get their web client from `drafting_client` in `web.py`, which knows five requests: exchange a code, take the
permission back, see whose account it is, create a draft, and read one draft. It follows no redirects.

An approval names the listing, a digest of its text, and a digest of the whole email. The search that brings a new text of the
company voids it in the same transaction, and the `UPDATE` that claims the draft asks once more whether the listing is
open and unchanged. So it does not matter which program is faster. Once the company's own page is known, only that page may
change a listing, close it or open it again, and copies elsewhere cannot (`_note_listed`, `_close_missing` and
`_replace_text` in `store.py`).

### Why a draft has no recipient

This is a decision about the product, and not a missing feature. Until December 2026, the program read the address for
applications out of the listing. The rules were strict: only the company's own listing, only its own domain, and every
word of the request had to be understood. Independent tests still found listings whose address belonged to another
office, because a heading further up said so. Each correction made the rules longer, more than 900 lines in the end, and none could prove that
the next listing has no new way of saying it. The mistake would have been a CV in the wrong hands, and the gain was one
line of typing. So the feature was removed together with its rules.

What holds now, in the program and not only on the screen:

1. `build_message` takes no recipient, and nothing else in the program writes one into an email.
2. `as_bytes` in `drafts.py` refuses an email that has To, Cc, Bcc or one of their `Resent-` forms, for Gmail and for files.
3. `drafting_client` in `web.py` decodes each draft that is about to leave. The request may hold the email and nothing
   beside it, and its headers may only be From, Subject, Message-ID, MIME-Version and Content-Type. This is a list of what is allowed,
   so an unusual way of writing "To" is refused without a rule for it.
4. After Gmail has taken the draft, it is read back. A recipient there, wherever it came from, is a warning that stays.

The column `drafts.recipient` stays empty. It is kept because applications from older versions have one, and answers to
those are recognized by it. `test_no_recipient.py` tries all of this with one address, several, the wrong one and none, and the
pretend Gmail of the tests fails as soon as a recipient arrives.

## The daily run

```mermaid
flowchart LR
    T[Windows: every 30 minutes,<br>and after signing in] --> Q{Past 08:00 in Poland,<br>today not done,<br>break over?}
    Q -->|no| E[Ends after a second]
    Q -->|yes| L{Lock free?}
    L -->|no| E
    L -->|yes| S[Search: GET only,<br>rules only]
    S -->|nothing could be read| R[Noted, tried again<br>after a longer break]
    S --> M[Summary: sendMessage only]
    M -->|Telegram is down| R
    M --> D[Listings and day<br>noted as done]
```

`start` makes the same step in its loop, with the same lock and the same notes. The lock is one of the operating
system, which lets go of it when a program ends, however it ends.

## The dashboard

```mermaid
flowchart LR
    subgraph agent [internship-agent start]
        P[Search] --> W[(private/agent.db)]
        T[Telegram: approve, draft, track] --> W
    end
    subgraph daily [Windows task]
        X[Daily search and summary] --> W
    end
    subgraph dashboard [internship-agent dashboard]
        W -->|read-only connection| V[Views: what may be shown]
        V --> A[FastAPI]
        A --> B[React pages, same address]
        B -->|the one button| S[Search: reads the web,<br>rules only] --> W
    end
```

- **Python decides, the pages only show.** Scores, "strong match", free hours, commute, limits and
  costs come from the modules that the agent itself uses. The browser does no such calculation.
- **One contract.** The types of the pages are generated from the API's OpenAPI description. A test
  fails when the two differ.
- **Safe next to the bot.** Every page opens SQLite in read-only mode, reads one consistent
  snapshot and closes it.
- **One search at a time.** A search claims its turn with one `UPDATE` in the database, so the button and the
  daily run cannot start together, also from two programs. Every step says that it goes on. If the program is
  closed in between, the way is free again after five minutes. The page asks for the progress once a second,
  and only while a search runs.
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
| `/api/v1/search` | the sources, the progress and the history. With POST, it starts a search: the only address that starts anything |

## Privacy and security

- It listens on `127.0.0.1` only. The one exception is a container, where that address would be the
  container itself: there, Docker opens the port for this computer only. It has no login, so do not
  put it behind a proxy or a tunnel.
- Requests from other websites and for other host names are refused. A request that starts something also needs a
  header of our own, which another website cannot send without asking first, and the answer to that is no.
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
| A listing that tries to give the model instructions | The model only fills in facts. Decisions and limits come from code, and a recipient comes only from the student |
| A search that does more than search | Its web client refuses everything but GET, it runs without the paid AI from the dashboard, and tests check that it loads no code for messages or drafts |
| An email that the program sends | No module can: a test looks through all of them for mail protocols and for Gmail's addresses for sending. The web client for Gmail refuses every other request, and a pretend Gmail fails the tests as soon as anything asks it to send |
| A CV that goes to a stranger or to another office | No draft has a recipient, whatever the listing says. The student takes the address from the official listing. The preview says whether its link leads there or to a copy |
| An application that takes the wrong way | A listing that takes applications only on a page gets no draft. Where the way is not stated, the preview says so and asks the student to look first |
| A letter or CV for another company | Both are compared with the other listings before the preview, and again at the press |
| The key for Gmail | It stands in `private/gmail` on this computer, readable only for its owner on Linux and macOS, and is left out of backups. It works for one permission. A sign-in with a wider one, or with another account, is refused and taken back |
| Somebody else's answer to the sign-in | The program listens on 127.0.0.1 for a few minutes only, and takes one answer that carries its own random `state`. The code in it is useless without the secret half of PKCE |
| A daily run that does more than tell | It has two web clients: one refuses everything but GET, the other everything but `sendMessage` of Telegram. It loads neither the code for drafts nor the bot nor the paid AI, and a test checks that. The summary has no buttons |
| Something personal in the daily summary | It is built from company, position, eligibility, score and link. Travel times and reasons are left out, because they tell where the student lives and when there are classes |
| Two programs at once | A lock for the daily run, one for the bot, and one turn for every search in the database |
| A calendar from somebody else | Its size and the number of its events are limited, and events that make no sense are left out |
| A backup that is damaged or not ours | Checked as a whole first: names of files, content, database, and whether every version of the CV has its file. Nothing can land outside `private/`, and nothing is replaced |
| An old button on Telegram | It names one listing by number, and it only holds for the email, the CV and the place (Gmail or a file) in its own preview. After a restore, new numbers start at a random place |
| Somebody else who writes to the bot | The owner is the account that sent the code from the student's own terminal. The number of the sender and of the chat both have to be the owner's, so a group never counts. Others get no answer |
| A CV that is not the one that was approved | "Show the CV" takes the file out of the finished email. If that is not the email of the preview, it shows a new preview instead. A version is compared with the SHA-256 of the file that was saved |
| An old address in the CV, the signature or Gmail | The text and the links of the attached PDF have to name the address of the profile and no other one. Google is asked whose account it is with the same key that creates the draft |
| A listing that the company has changed or emptied | A new text on its page replaces the old one and ends every approval. While the page has no text at all, there is no draft |
| An update while the program runs | `install.py` opens each program file for writing before it changes anything, and stops when Windows refuses |
| Folders of the computer in a chat | Messages name files without their folders, which often contain the student's name |
| A trial that touches real data | `demo --telegram` has its own person, database in memory and numbers, and saves drafts only as files |
| A key in a log | Addresses with keys are not logged, and errors are described without them. An unexpected problem is logged with its type and place, never its text |
| Files that other accounts could read | On Linux and macOS, `setup`, `backup` and `restore` close `.env`, `private/` and the backup to them |
| Something personal in the Docker image | `.dockerignore` lets in only the source files that are named there, and CI checks it with decoy files |
| A container that is open to the network | The port is opened for this computer only. `--container` is refused outside a container |

## Files

| File | What it does |
|---|---|
| `sources/` | one module per kind of source, the list of companies, and `robots.txt` |
| `discovery.py` | one search from start to end: its turn, progress, history, and what is closed |
| `daily.py`, `windows_task.py` | the daily run with its summary, and the task with which Windows starts it |
| `locks.py`, `startup.py` | one program at a time, and what each one needs before it starts |
| `web.py` | the web clients: an ordinary one, one that can only read, one that can only write to the owner, and one that can only make drafts |
| `assistant.py` | reads listings and writes letters, with Claude or with rules |
| `budget.py` | limits, usage log and `/usage` |
| `settings.py` | `.env`, AI modes and their default limits |
| `identity.py` | whether two listings are the same opening |
| `filters.py`, `deadline.py` | which titles and places count, and the last day to apply |
| `requirements.py` | what a listing demands in its own words: hours, period, studies, graduation, languages |
| `eligibility.py` | those demands compared with the profile, one by one |
| `scoring.py`, `schedule.py` | the score and the decision, and the free hours |
| `transit.py` | timetable and travel times |
| `workplace.py` | remote, hybrid or in the office |
| `skills.py` | which technologies a listing names, which of them you have and how well, and the score by keywords |
| `cv.py` | the words of the CV, their order for a listing, and the advice |
| `cv_pdf.py`, `cv_check.py` | writes the PDF, and reads one like the program of an employer |
| `cv_files.py`, `cv_commands.py` | versions on the disk, and `internship-agent cv` |
| `pipeline.py` | the steps inside a search, from sources to offers |
| `bot.py`, `telegram.py` | the conversation |
| `message.py`, `drafts.py` | the email without a recipient, and where a draft goes: into Gmail or into a file |
| `application_method.py`, `draft_check.py` | how a company takes applications, and whether listing, letter and CV belong together |
| `google_account.py`, `gmail.py` | the sign-in at Google, and the draft in Gmail |
| `agenda.py` | clashes, free time, usual week and reminders |
| `ics.py`, `when.py`, `planner.py` | calendar files, times written by hand, and the calendar on Telegram |
| `inbox.py`, `replies.py` | reading the inbox, and what an answer seems to mean |
| `store.py` | SQLite: what was seen, offered, sent and answered, and every AI request |
| `cli.py`, `app.py`, `wizard.py` | the commands, the loop of `start`, and the questions of `setup` and `telegram` |
| `demo.py` | the made-up student and listings, in the terminal or in the student's own bot |
| `backup.py`, `private_files.py` | backup and restore, and files that only their owner may read |
| `dashboard/api.py`, `security.py`, `server.py` | addresses, protection and the local server |
| `dashboard/search.py` | the search that a page can start, and what it shows of it |
| `dashboard/queries.py`, `views.py`, `schemas.py` | reading SQLite, choosing what may be shown, and its shape |
| `dashboard/calendar.py`, `commute.py`, `skills.py`, `cv.py` | one week, the city, the skills and the CV, as their pages draw them |
| `dashboard/analytics.py`, `positions.py` | rates, trends and groups, and what kind of job a title names |
| `dashboard/demo.py` | the made-up student and a month of history |
| `frontend/src/pages`, `search`, `job`, `layout`, `components` | the pages and their parts |
| `install.py`, `Dockerfile`, `compose.yaml` | the two ways to install and start it |
