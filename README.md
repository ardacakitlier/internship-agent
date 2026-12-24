# InternOS

**Your personal AI-powered internship operating system.**

InternOS looks for internships in Warsaw every morning, drops the ones that do not fit your
timetable or commute, and sends you the rest on Telegram. If you press **Apply**, it writes the
email, shows you exactly what will be sent, and sends it only after you press **Send**. A dashboard
on your own computer shows what was found, why it fits, and what happened to every application. If
you want, it also notices when a company answers. Interviews go into a calendar with your classes, so
you see at once when the two collide. It also counts which technologies the listings ask for, and
which of them would help you most. Your CV becomes a PDF in the order that a listing asks for, with
nothing in it that you did not write. And it shows how many of your applications were answered, how
long that took and what the AI cost.

It is made for students, who have to fit an internship around classes: hours per week, required
Polish and the trip from the university matter as much as the job itself.

![The overview in dark mode: 45 internships found, the best matches, applications by state and the last search](docs/screenshots/overview-dark.png)

*Every picture here is the running demo. The student, the companies and the listings are made up.*

The repository, the Python package and the command keep their first name, `internship-agent`.

## Try it in a minute

No accounts, no keys. After the installation, no network either. Needs Python 3.12 or newer and
[Node.js](https://nodejs.org/) 22.22 or newer, which is used only to build the pages.

```
git clone https://github.com/ardacakitlier/internship-agent.git
cd internship-agent
python -m venv .venv            # Windows: py -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -e .
npm --prefix frontend ci
npm --prefix frontend run build
```

From then on, one command starts the dashboard and opens it in your browser:

```
internship-agent dashboard --demo
```

On Windows, use a short folder such as `C:\code\internship-agent`. If PowerShell refuses to run
scripts, use the Command Prompt.

The demo builds a made-up student, 45 listings and a month of history in a temporary folder and
deletes it when you press Ctrl+C. It never opens your own profile, database or `.env`.

There is also a demo of the search itself, in the terminal. It needs only Python:

```
internship-agent demo
```

```
Backend Internship (Python)
Made-up Maps
Match: 80/100
Commute: 18 min
🔎 Judged by keywords, not read by the AI
➕ Python, SQL, backend, data
➕ Needs 12 h a week. The commute leaves 14 of your 22 free hours
[ ✅ Apply ]   [ ⏭ Skip ]

--- Kararsız, saklandı / Undecided, kept for later ---
Staż w dziale IT (Zmyślona Firma): Needs PL B2, you have A2; Needs 30 h a week, your classes leave 22 h
```

## The dashboard

`internship-agent dashboard` shows your own data at `http://127.0.0.1:8765`. It works next to
`internship-agent start`, or without it. `--port` changes the port, and `--no-browser` only prints
the address.

| Page | What it shows |
|---|---|
| Overview | what waits for your answer, what was found, the best matches, opportunities by state, the last search and the schedule |
| Discover | every listing, with search, filters, sorting and pages |
| Applications | every listing that was suggested to you, from the draft to the interview, job offer or rejection, each with its history |
| Calendar | one week with classes, imported events, interviews, what collides and what stays free |
| Commute | a map of Warsaw in travel times, the trip to every open listing, and remote, hybrid and office work side by side |
| Skills | which technologies open listings ask for, which of them you have, and what is worth learning next |
| CV | your CV as a listing asks for it, what a program can read in the file, and which version each company got |
| Analytics | how many applications were answered, how long that took, weeks and months, companies, positions and sources, and what the AI cost |
| AI usage | what is left today and this month, tokens, cached answers, estimated cost, daily charts |
| Profile | your week with its free and counted hours, skills, languages and commute limit |
| Settings | theme and language, a read-only view of the configuration, and when each service last worked |

| | |
|---|---|
| ![The list of internships with match, place, commute, hours and status](docs/screenshots/discover.png) | ![One internship: how it fits the week, the commute, the languages and the skills, and how its score came about](docs/screenshots/internship.png) |
| ![AI usage: limits, tokens and requests per day](docs/screenshots/ai-usage.png) | ![The overview in light mode](docs/screenshots/overview-light.png) |

<img src="docs/screenshots/mobile.png" width="260" alt="The overview on a phone-sized screen">

English and Turkish, dark and light. Ctrl+K searches and jumps, and everything works with the
keyboard.

A listing is **open to apply** when it is recommended, was shown by a source in the last 30 days, and
is neither answered nor being sent. "Strong matches" counts those that reach the score, and opens
exactly that list. Everything else stays in Discover and Applications.

**Needs your attention** counts what only you can settle: emails whose delivery is unconfirmed,
answers of companies to read, interviews without a time, emails that failed, letters to approve and
suggestions to decide on.
Every number opens its list. The answer itself is given in Telegram.

**It only looks.** The dashboard has no button that searches, sends, or asks the AI. Applying stays
in Telegram, with the preview and the approval described below. Opening or refreshing a page costs
nothing.

**It does not guess.** What a listing does not say is shown as "Not stated". A travel time that is
only an estimate says so. A history that began before this version recorded it is marked as
incomplete, and an assessment made for an older profile says that too. The settings page shows what
the agent's own records prove, such as "Worked 10 hours ago", and otherwise "Filled in, not checked".

### How it is built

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
- **Another language** is one more file next to [`en.json`](frontend/src/i18n/en.json) and
  [`tr.json`](frontend/src/i18n/tr.json), named in `i18n/index.ts` and `lib/preferences.ts`. A test
  checks that every text and plural form is there.

Python, FastAPI, Pydantic, Uvicorn and SQLite. React, TypeScript, Vite, Tailwind CSS, Radix
primitives in the style of shadcn/ui, TanStack Query, React Router, Recharts and react-i18next.

### The API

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

### Privacy

- It listens on `127.0.0.1` only, and there is no option to change that. It has no login, so do not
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

## How it works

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

**Sources.** Public job APIs of 20 companies with Warsaw offices (Greenhouse, Ashby, Lever,
SmartRecruiters), the Adzuna API, and the alert emails that LinkedIn, Pracuj.pl, OLX, Indeed and
Just Join IT send you. It does not scrape those sites or log in to them.

**Same opening or not.** An opening is known by the id its hiring system gives it, so two teams can
use one title and both are shown. A copy on another site is matched by company and title, and only
if the team, place, period and date do not disagree. When it is unclear, you see both.

**The model reads, Python decides.** Claude turns a listing into facts: weekly hours, required
languages, office address, how well the skills match. Ordinary, tested code compares those facts
with your profile, so the same facts always give the same decision, and every rejection comes with
its reason. Without Claude, a simpler keyword reader does the same job for free. Keywords can offer
you a listing, but they never drop one for good: what they do not recommend is kept as undecided.

**Commute.** The program reads Warsaw's public transport timetable (about 168,000 stop-to-stop hops
on a weekday morning) and runs the
[Connection Scan Algorithm](https://arxiv.org/abs/1703.05997) from your home. That gives the travel
time to every stop in the city in about a second. Your home address is never sent to a maps
service.

![The commute page: remote, hybrid and office work compared, a map of travel times, and the trips](docs/screenshots/commute.png)

- **From home and from university.** With the optional `campus` in your profile, the program also
  works out the trip from there, because that is where you start after classes.
- **Remote, hybrid or in the office.** Some companies' pages state it. Otherwise, rules look for
  clear words in English and Polish, such as "hybrid work, 2 days a week in the office". "Hybrid
  cloud" does not count.
- **What it costs.** Every minute over 30 takes half a point off the score, at most 15 points. Two
  office days a week cost two fifths of that. Hybrid work that does not say how many days counts
  like five. A trip over your own limit rules a listing out, however rare it is.
- **The map** is drawn on your computer from the same travel times, so no map service learns where
  you look. In the demo, times are only estimated from the distance. With your own data, metro and
  tram lines show. Its darkest squares show which part of the city you live in, so think of that
  before you share a picture of it.

**Skills.** A fixed catalogue of about 120 technologies finds their names in every listing. It is free,
gives the same answer every time, and needs no AI.

![The skills page: technologies by the number of listings that ask for them, and what is worth learning next](docs/screenshots/skills.png)

- **It reads lists, not only words.** "Java or Kotlin" is one wish that either one fulfils, and what
  stands under "Nice to have" is counted apart. "Go to our page" does not ask for Go. Whoever knows
  FastAPI knows Python, but not the other way round.
- **Only listings that a skill could open up count.** Where the language, the hours or the trip rule a
  listing out, one more technology would not help.
- **What is worth learning** is worked out step by step. Each time, the skill that the most listings
  still require comes first, and listings where nothing else is missing count twice. The steps before
  it count as learned, so of "Power BI or Tableau" it suggests one.
- **A score explains itself.** Every listing shows the points for skills and interests, what a long
  trip took off, and your own minimum. If the score comes from keywords, it names the words that
  counted.
- **It only sees names.** A technology that a listing mentions in passing counts as well, and one that
  is not in the catalogue is found only if your profile names it.

**Hours.** Each day counts with its longest free stretch between 8:00 and 18:00, from four hours up
to eight. For one listing, the trip between classes and the office is taken off as well, so it can
show fewer hours than your profile. Then it names both: "The commute leaves 24 of your 25 free
hours".

## After you applied

`/applications` on Telegram lists what you applied to. One press records an interview, a job offer or
a rejection, and another press corrects it. The dashboard shows the stage and the whole history.

![Submitted applications: applied with an answer to read, interview, job offer and rejection](docs/screenshots/applications.png)

With `READ_REPLIES=true` in `.env`, `start` also looks for answers in your Gmail inbox, every half
hour and only while an application is open. It then names the application on Telegram, says what the
email looks like, and asks you to read it in Gmail and press what is true.

- **It finds an answer** by the id of the email it answers, by the sender's address or company, or by
  the company's name in the sender or subject. Only then is the text of an email downloaded, at most
  its first 500 kB.
- **It guesses the meaning** with rules in [`replies.py`](src/internship_agent/replies.py) that know
  English and Polish. They leave out quoted text and sentences about what may happen, such as "if
  your profile matches, we will invite you".
- **It never decides.** A guess changes no stage, because a missed interview costs more than one
  press. When a mail fits two applications, it asks which one is meant. Later emails about an
  interview that you have recorded are announced, but ask nothing.
- **It keeps nothing of the email.** The inbox is opened read-only. The text goes to no AI and no
  other service, and not to Telegram either. The database keeps the time, the guess and a
  fingerprint of the email's id. Errors are described in fixed words, never in the server's.
- **It rather tells you twice than never.** An answer counts as reported only when Telegram has
  accepted the message, and a scan that Gmail refused is repeated from the same day.

## Your calendar

![One week with classes, imported events, two interviews, a clash, and the free hours](docs/screenshots/calendar.png)

When you record an interview on Telegram, the bot asks when it is. Reply in your own words, such as
`14.01 15:30-16:30 Google Meet` or `tomorrow 10:00 Prosta 20`, in English or Turkish. It repeats what
it understood with the weekday, says what else takes place at that time, and offers a link that adds
the interview to Google Calendar. Another reply moves the interview. While `start` runs, it reminds you
a day and two hours before. When the place is the office from the listing, it also says when to leave
home.

`/calendar` lists the next seven days on Telegram. The dashboard shows any week, and has all interviews
to come as an `.ics` file.

**Your timetable** can come from an `.ics` file, which USOS and most calendars can save:

```
internship-agent calendar import timetable.ics   # again later: replaces the first copy
internship-agent calendar list
internship-agent calendar remove timetable
internship-agent calendar export interviews.ics  # your interviews, for another calendar
```

Or set `CALENDAR_ICS_URL` in `.env` to the secret iCal address of a calendar, for example of Google
Calendar. `start` then reads it every three hours. If that fails, it says so once and keeps the last
copy.

- **A class is what repeats.** An event on the same weekday at the same time, at least three times
  around today, counts as a class of your usual week, like those in your profile. From then on it takes
  hours away from listings too, and the dashboard shows it in your profile. Everything else blocks
  only its own day.
- **Free time** is what stays of your working hours from Monday to Friday, in pieces of half an hour or
  more. All-day events and events marked as free block nothing, and cancelled ones are left out.
- **A calendar can contain anything,** also invitations from strangers. Events that make no sense are
  left out. A file with nothing but such events, more than 5,000 events or a redirect to an address
  without encryption is refused, and the last copy stays.
- **All times are in Warsaw.** Files with other time zones are converted, and the days when the clock
  changes are tested.
- **It stays on your computer.** Imported events are copied into `private/agent.db`. The AI never
  gets them, and they are not in the exported file. Without the link, no calendar service is contacted.
  "Add to Google Calendar" sends only that interview, and only when you press it.
- **It writes to no calendar by itself.** There is no Google sign-in, on purpose: reading an iCal address
  needs no permission to change anything.

## Your CV

InternOS sends the file at `private/cv.pdf`, and that can stay all you need. Or let the program make
your CV: copy [`cv.example.yaml`](cv.example.yaml) to `private/cv.yaml`, add your jobs and
the details of your projects, and run:

```
internship-agent cv build --open      # the PDF for all listings
internship-agent cv use 1             # send version 1 from now on; "cv own" goes back to your file
internship-agent cv build 12 --open   # for listing 12, and only for it
internship-agent cv check 12          # what a program can read in it, and what the listing asks for
internship-agent cv letter 12         # the letter for listing 12 as a PDF, for a form
internship-agent cv                   # all versions, and which company got which
```

![The CV page: the CV in the order that a listing asks for, what the listing asks for, and the file that is sent](docs/screenshots/cv.png)

- **It invents nothing.** The PDF contains only what stands in your two files. For a listing, rules
  change the order: skills and projects that it asks for come first. If that takes more than one
  page, projects that show nothing of it are left out, and you are told which. No AI is asked, and it
  never gets `cv.yaml`.
- **It gives advice, and leaves the rest to you.** For each thing a listing asks for, it says whether
  your CV shows it in a job or project, only lists it, uses another word for it, or does not have it.
  A letter that names a technology missing from your profile gets a warning above its preview.
- **It checks what programs need.** Employers read CVs with programs (ATS). None of them publishes its
  score, so InternOS does not make one up. It opens the file that will be sent and looks at what can go
  wrong in any of them: text that cannot be read, missing contact details, unusual headings, too many
  pages, skills that are not named.
- **Every version is kept.** A new one is a new file and is not sent by itself, unless you made it for
  that listing. The preview on Telegram names the version, and the approval holds for exactly that
  file. What a company got can neither be overwritten nor removed with the program. If you send your own
  file, a copy of it is kept as well.

## Is it working?

The Analytics page looks back: from the listings that were found to the job offer, week by week, and
by company, position and source.

![Analytics: submitted applications, how many were answered, led to an interview or a job offer, how long answers take, and the steps from a listing to an application](docs/screenshots/analytics.png)

- **An answer counts once you have noted it.** What the rules guess about an email changes no number.
  Such answers wait on their own line until you say on Telegram what they mean.
- **No percentage below ten.** One interview after two applications is not a success rate of 50%. Until
  there are ten, the page shows only the counts.
- **What was not recorded is not filled in.** Weeks and months that an older version recorded only in
  part are left out, and the current one is marked as unfinished. An answer that you noted without an
  email counts from the day of your note.
- **Companies and positions are grouped by rules.** "Acme sp. z o.o." and "ACME" are one company.
  Positions are read from the title in [`positions.py`](src/internship_agent/dashboard/positions.py),
  and an unclear title goes to "Other". The AI is not asked.
- **The cost is an estimate** from the prices in your `.env`, like everywhere in InternOS. The cost per
  application includes the listings that led to nothing, and the page says when a price is missing.

## Safety

- An email leaves only after a button press on a preview of that same email. Pressing twice sends
  it once, and pressing an old preview sends nothing.
- Skipping an internship closes its open preview too.
- If your CV or your details change after the preview, that preview cannot be sent. You get a new
  one to approve.
- An email whose fate is unknown is never sent again by itself. That happens when the program is
  closed in the middle of sending, or when Gmail takes the text and the answer never arrives. The bot
  asks you to look in Sent, and only your answer decides what happens next.
- Test mode is the default. Emails are saved as files until `SEND_EMAILS=true`.
- The recipient is taken from the listing by a regular expression, never from the model, because a
  listing is text from strangers and could contain instructions.
- The bot answers one Telegram chat: yours.
- The model never gets your surname, contact details, timetable, or where your home and university
  are.
- `private/` and `.env` are ignored by git. This repository contains only a made-up profile.

## Set it up for yourself

Install it as described in [Try it in a minute](#try-it-in-a-minute). Only the dashboard needs
Node.js. Then:

```
internship-agent setup          # asks about you, your week and your keys
internship-agent preview        # real listings in the terminal, nothing is sent
internship-agent check          # tests every connection
internship-agent start          # runs every day, talks on Telegram
internship-agent dashboard      # in a second terminal: your data in the browser
```

Put your CV at `private/cv.pdf`, or let the program [make one](#your-cv). `start` must keep running. If the computer was off at the search
time, the search runs when you start it again.

| Service | Needed for | Cost |
|---|---|---|
| [Telegram bot](https://core.telegram.org/bots#how-do-i-create-a-bot) | `start` | free |
| [Adzuna API](https://developer.adzuna.com/) | more listings | free key |
| [Gmail app password](https://myaccount.google.com/apppasswords) | sending, job alerts, noticing answers | free, needs 2-Step Verification |
| Claude API | better reading and letters | paid, [prices](https://claude.com/pricing#api) |

The Claude API is optional. Without it, everything above works in free mode.

## AI modes and limits

`AI_MODE` in `.env` decides how much the paid API may be used.

| | `free` (default) | `economy` | `quality` |
|---|---|---|---|
| Listings are read by | rules | rules, then Claude for up to 10 a day | rules, then Claude for up to 30 a day |
| Listings with a clear conflict, such as fluent Polish | kept as undecided, not sent to Claude | the same | read by Claude last |
| Effort of the model per listing | none | low | medium |
| Letters | a template | up to 3 letters or changes a day | up to 10 a day |
| Requests per month, listings / letters | 0 / 0 | 200 / 60 | 600 / 200 |

To use Claude, sign in and set `AI_MODE=economy`:

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Listings are read by `claude-haiku-5-5` and letters are written by `claude-opus-5-6`, which needs
30-day data retention. Both can be changed in `.env`.

**Three things that are easy to mix up**

- *Free rules*: ordinary Python on your computer. No account, no key, no cost.
- *Anthropic API*: what `economy` and `quality` use. It is billed for every request, to the
  organization in the [Claude Console](https://platform.claude.com/).
- *A Claude subscription or Claude Code*: for your own work with Claude. This program does not use
  it, and having one does not make the program's requests part of it. Some plans include monthly API
  credits that have to be claimed separately.

**What the limits guarantee**

- A request is counted in SQLite before it is sent, in one step, so two commands running at the
  same time cannot both take the last one.
- `start`, `/search`, `preview`, letters and changes to letters share one count. Restarting or
  searching again does not start it anew. Days and months begin at midnight in Warsaw.
- A failed or interrupted request counts, because it is unknown whether it was billed. A request
  that could not be sent, for example without credentials, does not.
- The library's automatic retries are off, so one counted request is one request. The API itself may
  let a second model answer when the first one declines a letter. That is one request from your
  limit, and the tokens of both are added up.
- Limits count requests, not money. For a limit in money, use the spend limits of the Claude Console.

**Nothing is asked twice.** An answer is kept under a hash of the whole request: the listing, your
profile, the model, the instructions and the answer's format. If one of them changes, the listing is
read again. Your timetable, commute and minimum score are not part of it, because Python applies them
afterwards, in every search.

This includes good listings that wait because a day already had enough offers. Before one is offered,
the same check is made. If its answer is outdated and the limit is reached, the rules judge it and the
card says so, and Claude reads it as soon as a request is left. Offers that you have already seen do
not change. A listing that Claude has read and Python then rejected stays rejected, unless the company
edits it.

**When the AI cannot be used**, because the limit is reached, credentials are missing or Claude cannot
be reached, the search goes on with rules and says so. Good listings are still offered, with a note
on the card. Unclear ones wait for the next search. You get a template letter with a warning above
it, and a change that fails leaves your letter as it was. After a lasting problem, or three failures
in a row, that search sends no more requests.

**See what was used**: `/usage` on Telegram, or `internship-agent usage`. Both show the mode, what is
left today and this month, tokens, answers taken from the cache and whether rules are standing in for
the AI. The cost is an estimate from prices that you enter in `AI_PRICES`, never a bill. The program
contains no prices, because they change.

The log holds the time, model, kind, result, tokens and estimated cost of each request. It never
holds the prompt, the listing, your CV or a key. Claude's answers, letters included, are kept in a
separate table so that they can be reused. Both are in `private/agent.db`, which Git ignores.

### Settings

| Name in `.env` | Default | Meaning |
|---|---|---|
| `AI_MODE` | `free` | `free`, `economy` or `quality`. Anything else stops the program |
| `AI_ASSESSMENTS_PER_DAY` | 10 or 30, by mode | listings read by Claude per day |
| `AI_ASSESSMENTS_PER_MONTH` | 20 × per day | the same per month |
| `AI_LETTERS_PER_DAY` | 3 or 10, by mode | letters and changes to letters per day |
| `AI_LETTERS_PER_MONTH` | 20 × per day | the same per month |
| `AI_BUDGET_TIMEZONE` | `Europe/Warsaw` | where midnight is |
| `ASSESS_MAX_TOKENS` | 4000 | longest answer about a listing, with the model's thinking |
| `LETTER_MAX_TOKENS` | 8000 | longest answer for a letter, with the model's thinking |
| `AI_PRICES` | empty | `model:input/output`, US dollars per million tokens |

The two token limits were 8000 and 16000 before. A long answer is about 1,000 characters for a
listing and about 1,500 for a letter, so most of the room is for thinking. A lower limit does
not make a normal answer cheaper, because only used tokens are billed. It halves what a single
runaway answer can cost. If an answer is cut off, the program says so and names the setting.

### Updating from an older version

- `USE_CLAUDE=true` without `AI_MODE` now means `economy`. `USE_CLAUDE=false`, or nothing, means
  `free`. A key alone never starts paid requests. When both are set, `AI_MODE` counts.
- `agent.db` is brought up to date when a command first opens it. The old file is kept next to it,
  for example as `agent.db.v5.bak`, with the number of the version it came from. Offers, drafts and
  applications stay as they are.
- Listings that rules rejected in the past stay rejected, unless the company edits them.
- Good listings that were still waiting to be offered are read once more, within your limits, because
  older versions did not keep the answers.

### How much less is that?

`python benchmarks/ai_usage.py` runs made-up months with a pretend client, with the program as it was
before these limits and as it is now. Requests per month, listings and letters together:

| | before | `economy` | `quality` | `free` |
|---|---|---|---|---|
| Quiet: 90 listings, 1 search a day, no `preview` | 139 | 106 (−24%) | 123 (−12%) | 0 |
| Ordinary: 90 listings, 2 searches a day, 12 previews | 466 | 108 (−77%) | 125 (−73%) | 0 |
| Heavy: 450 listings, 3 searches a day, 30 previews | 2176 | 233 (−89%) | 487 (−78%) | 0 |

Most of the difference comes from `preview`, which used to read every listing again. No suitable
listing was dropped in any mode. In `free` mode 8 of 29 stayed undecided in the quiet and ordinary
months, and in the heavy month `economy` left 42 of 179 undecided when its monthly limit was reached.
These are synthetic requests, not measured savings: no real API usage was measured.

## Limits

- The dashboard is for one person on one computer. It has no accounts.
- An answer is noticed only in the inbox of the Gmail address that sends your applications. An email
  in Spam, a call, or a message on a company's site is not. Record those with `/applications`.
- The rules can misread an answer or miss one, and an answer in a language other than English and
  Polish is only reported, not understood. They were tested on made-up emails, not on real ones.
- The program guesses no time of an interview from an email. You enter it, because the email's text is
  not kept, and a wrong time would cost more than one message.
- Reminders need `start` to run. A linked calendar can be hours old, because Google itself refreshes
  the iCal address only now and then.
- The reasons for and against a listing are shown as they were written during the search, in the
  language of your Telegram messages. Listings stay in their own language.
- The pages are built once after the installation, and again after an update.
- Many companies accept applications only through a form on their site. For those, the bot writes
  the letter and gives the link, and you fill in the form.
- Many listings do not give the office address. The bot then shows the time to the city centre,
  says so, and does not reject the listing because of that estimate.
- Travel times are typical for leaving between 7:30 and 8:10 on a normal weekday. The way from
  university in the afternoon can take a little longer or shorter.
- Listings that were judged by an earlier version show no trip from university, no hybrid work and no
  points for the trip, until they are judged again.
- The CV has one layout and English headings. A letter as a PDF has the language of the letter. Which
  version went out is recorded from now on, and not for applications from before.
- The checks of a CV find what makes it unreadable. They do not say how well it is written.
- Without Claude, matching is by keywords, so expect some odd scores. `preview` lists the undecided
  listings with the reasons, and `/status` counts them.
- A listing that no source has shown for 30 days is treated as closed. It is not read or recommended
  anymore, but stays in the lists. When any source shows it again, it is open again.

## Development

```
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check . && mypy
```

The tests use no network and no keys: Claude, Telegram and Gmail are replaced by pretend ones.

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

| File | What it does |
|---|---|
| `sources/` | one module per kind of source |
| `assistant.py` | reads listings and writes letters, with Claude or with rules |
| `budget.py` | limits, usage log and `/usage` |
| `settings.py` | `.env`, AI modes and their default limits |
| `identity.py` | whether two listings are the same opening |
| `scoring.py`, `schedule.py` | the decisions |
| `transit.py` | timetable and travel times |
| `workplace.py` | remote, hybrid or in the office |
| `skills.py` | which technologies a listing names, which of them you have, and the score by keywords |
| `cv.py` | the words of the CV, their order for a listing, and the advice |
| `cv_pdf.py`, `cv_check.py` | writes the PDF, and reads one like the program of an employer |
| `cv_files.py`, `cv_commands.py` | versions on the disk, and `internship-agent cv` |
| `pipeline.py` | one search, from sources to offers |
| `bot.py`, `telegram.py` | the conversation |
| `agenda.py` | clashes, free time, usual week and reminders |
| `ics.py`, `when.py`, `planner.py` | calendar files, times written by hand, and the calendar on Telegram |
| `inbox.py`, `replies.py` | reading the inbox, and what an answer seems to mean |
| `store.py` | SQLite: what was seen, offered, sent and answered, and every AI request |
| `dashboard/api.py`, `security.py`, `server.py` | addresses, protection and the local server |
| `dashboard/queries.py`, `views.py`, `schemas.py` | reading SQLite, choosing what may be shown, and its shape |
| `dashboard/calendar.py`, `commute.py`, `skills.py`, `cv.py` | one week, the city, the skills and the CV, as their pages draw them |
| `dashboard/analytics.py`, `positions.py` | rates, trends and groups, and what kind of job a title names |
| `dashboard/demo.py` | the made-up student and a month of history |
| `frontend/src/pages`, `job`, `layout`, `components` | the pages and their parts |

## Data

Timetable: Miasto Stołeczne Warszawa (ZTM), as a
[GTFS feed by Mikołaj Kuranowski](https://mkuran.pl/gtfs/). Address search: ©
[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, through Nominatim. Listings:
the companies' public career pages and Adzuna.

The PDFs use [Source Sans 3](https://github.com/adobe-fonts/source-sans) by Adobe, under the
[SIL Open Font License](src/internship_agent/fonts/OFL.txt). They are written with
[fpdf2](https://py-pdf.github.io/fpdf2/) (LGPL-3.0) and read with
[pypdf](https://pypdf.readthedocs.io/) (BSD).
