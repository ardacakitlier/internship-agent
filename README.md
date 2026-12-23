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
➕ Python, SQL, backend, data
➕ Needs 12 h a week, you have 14 h free
[ ✅ Apply ]   [ ⏭ Skip ]

--- Filtered out ---
Staż w dziale IT: Needs PL B2, you have A2; Weekly hours not stated
```

## How it works

```mermaid
flowchart LR
    A[Company career pages] --> D[Internships only, no duplicates]
    B[Adzuna] --> D
    C[Job alert emails] --> D
    D --> E[Claude or rules read the listing]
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
its reason. Without Claude, a simpler keyword reader does the same job for free.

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

To use Claude, sign in and set `USE_CLAUDE=true` in `.env`:

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Listings are read by `claude-haiku-5-5` and letters are written by `claude-opus-5-6`, which needs
30-day data retention. Both can be changed in `.env`.

## Limits

- Many companies accept applications only through a form on their site. For those, the bot writes
  the letter and gives the link, and you fill in the form.
- Many listings do not give the office address. The bot then shows the time to the city centre,
  says so, and does not reject the listing because of that estimate.
- Travel times are typical for leaving home between 7:30 and 8:10 on a normal weekday.
- Without Claude, matching is by keywords, so expect some odd scores.

## Development

```
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check . && mypy
```

The tests use no network and no keys.

A database from an older version is updated when the program starts. The old file is kept next to it
as `agent.db.v0.bak`.

| File | What it does |
|---|---|
| `sources/` | one module per kind of source |
| `assistant.py` | reads listings and writes letters, with Claude or with rules |
| `identity.py` | whether two listings are the same opening |
| `scoring.py`, `schedule.py` | the decisions |
| `transit.py` | timetable and travel times |
| `pipeline.py` | one search, from sources to offers |
| `bot.py`, `telegram.py` | the conversation |
| `store.py` | SQLite: what was seen, offered and sent |

## Data

Timetable: Miasto Stołeczne Warszawa (ZTM), as a
[GTFS feed by Mikołaj Kuranowski](https://mkuran.pl/gtfs/). Address search: ©
[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, through Nominatim. Listings:
the companies' public career pages and Adzuna.
