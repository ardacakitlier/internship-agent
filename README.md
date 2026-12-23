# Internship Agent

A personal assistant that looks for internships in Warsaw every morning, drops the ones that do not
fit your timetable or commute, and sends you the rest on Telegram. If you press **Apply**, it writes
the email, shows you exactly what will be sent, and sends it only after you press **Send**.

It is made for students, who have to fit an internship around classes: hours per week, required
Polish and the trip from the university matter as much as the job itself.

## Try it in a minute

No accounts, no keys, no network. The student and the listings are made up.

```
pip install -e .
internship-agent demo
```

```
Backend Internship (Python)
Made-up Maps
Match: 80/100
Commute: 18 min
🔎 Judged by keywords, not read by the AI
➕ Python, SQL, backend, data
➕ Needs 12 h a week, you have 14 h free
[ ✅ Apply ]   [ ⏭ Skip ]

--- Kararsız, saklandı / Undecided, kept for later ---
Staż w dziale IT (Zmyślona Firma): Needs PL B2, you have A2; Needs 30 h a week, your classes leave 22 h
```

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

**Hours.** Free time is what is left of the week after classes, training and the trip from
university to the office. Gaps under four hours do not count.

## Safety

- An email leaves only after a button press on a preview of that same email. Pressing twice sends
  it once, and pressing an old preview sends nothing.
- Skipping an internship closes its open preview too.
- If your CV or your details change after the preview, that preview cannot be sent. You get a new
  one to approve.
- If the program is closed in the middle of sending, it says so and does not send again.
- Test mode is the default. Emails are saved as files until `SEND_EMAILS=true`.
- The recipient is taken from the listing by a regular expression, never from the model, because a
  listing is text from strangers and could contain instructions.
- The bot answers one Telegram chat: yours.
- The model never gets your surname, contact details, home location or timetable.
- `private/` and `.env` are ignored by git. This repository contains only a made-up profile.

## Set it up for yourself

Needs Python 3.12 or newer. On Windows, use a short folder such as `C:\code\internship-agent`.

```
python -m venv .venv            # Windows: py -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -e .
internship-agent setup          # asks about you, your week and your keys
internship-agent preview        # real listings in the terminal, nothing is sent
internship-agent check          # tests every connection
internship-agent start          # runs every day, talks on Telegram
```

Put your CV at `private/cv.pdf`. `start` must keep running. If the computer was off at the search
time, the search runs when you start it again.

| Service | Needed for | Cost |
|---|---|---|
| [Telegram bot](https://core.telegram.org/bots#how-do-i-create-a-bot) | `start` | free |
| [Adzuna API](https://developer.adzuna.com/) | more listings | free key |
| [Gmail app password](https://myaccount.google.com/apppasswords) | sending, job alerts | free, needs 2-Step Verification |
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
- `agent.db` gets two new tables when a command first opens it. The old file is kept as `agent.db.v1.bak`, or
  `agent.db.v0.bak` for the first release. Offers, drafts and applications stay as they are.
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

- Many companies accept applications only through a form on their site. For those, the bot writes
  the letter and gives the link, and you fill in the form.
- Many listings do not give the office address. The bot then shows the time to the city centre,
  says so, and does not reject the listing because of that estimate.
- Travel times are typical for leaving home between 7:30 and 8:10 on a normal weekday.
- Without Claude, matching is by keywords, so expect some odd scores. `preview` lists the undecided
  listings with the reasons, and `/status` counts them.
- A listing that no source has shown for 30 days is treated as closed and is not read anymore.

## Development

```
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check . && mypy
```

The tests use no network and no keys: Claude, Telegram and Gmail are replaced by pretend ones.

| File | What it does |
|---|---|
| `sources/` | one module per kind of source |
| `assistant.py` | reads listings and writes letters, with Claude or with rules |
| `budget.py` | limits, usage log and `/usage` |
| `settings.py` | `.env`, AI modes and their default limits |
| `identity.py` | whether two listings are the same opening |
| `scoring.py`, `schedule.py` | the decisions |
| `transit.py` | timetable and travel times |
| `pipeline.py` | one search, from sources to offers |
| `bot.py`, `telegram.py` | the conversation |
| `store.py` | SQLite: what was seen, offered and sent, and every AI request |

## Data

Timetable: Miasto Stołeczne Warszawa (ZTM), as a
[GTFS feed by Mikołaj Kuranowski](https://mkuran.pl/gtfs/). Address search: ©
[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, through Nominatim. Listings:
the companies' public career pages and Adzuna.
