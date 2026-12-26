# Running InternOS

- [With Python](#with-python)
- [With Docker](#with-docker)
- [Accounts](#accounts)
- [Telegram](#telegram)
- [Every day by itself](#every-day-by-itself)
- [While `start` runs](#while-start-runs)
- [Backup and restore](#backup-and-restore)
- [Updating](#updating)
- [When something goes wrong](#when-something-goes-wrong)

## With Python

You need Python 3.12 or newer. The web pages also need [Node.js](https://nodejs.org/) 22.22.2 or
newer, which is used only to build them.

```
python install.py               # Windows: py install.py
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
internship-agent setup          # asks about you, your week and your keys
internship-agent preview        # real listings in the terminal, nothing is sent
internship-agent check          # tests every connection
internship-agent start          # talks on Telegram: search, prepare, approve, track
internship-agent dashboard      # in a second terminal: your data in the browser
internship-agent daily on       # Windows: a search and a short summary every morning
internship-agent gmail on       # optional: drafts in your Gmail, see gmail.md
```

`install.py` writes only into this folder: the environment `.venv`, `frontend/node_modules` and the
built pages. It installs the versions in [`constraints.txt`](../constraints.txt), so that it does the
same on every computer. Your data is in `private/`, and your keys are in `.env`. Put your CV at
`private/cv.pdf`, or let the program [make one](guide.md#your-cv).

On Windows, use a short folder such as `C:\code\internship-agent`. If PowerShell refuses to run
scripts, use the Command Prompt.

There is also a demo of the search itself, in the terminal. It needs only Python:

```
internship-agent demo                # in the terminal
internship-agent demo --telegram     # the same in your own bot, see "Telegram" below
```

```
Backend Internship (Python)
Made-up Maps
Technical match: 84/100
✅ You can apply
Commute: 18 min
🔎 Judged by keywords, not read by the AI
➕ Python, SQL, backend, data
➕ Needs 12 h a week. The commute leaves 13.7 of your 22 free hours
[ 📝 Prepare application ]   [ ⏭ Skip ]

--- Kararsız, saklandı / Undecided, kept for later ---
Staż w dziale IT (Zmyślona Firma): Needs 30 h a week, your classes leave 22 h; Needs Polish B2, you have A2
```

## With Docker

`docker compose up --build` shows the demo and nothing else. Your own agent and dashboard start only
when you name them:

```
docker compose run --rm agent setup
docker compose run --rm agent preview
docker compose up --build --detach agent dashboard
docker compose logs --follow agent
docker compose stop agent dashboard
```

Every other command works in the same way, for example `docker compose run --rm agent check`. The
dashboard is at <http://127.0.0.1:8765>. Stop the demo first, because both use that address.

- **Your data stays on your disk**, in `data/`: the keys in `data/.env`, everything else in
  `data/private/`. Git ignores that folder. If you used the program without Docker before, copy `.env` and
  `private/` into it. [`.env.example`](../.env.example) explains every setting.
- **Use one of the two ways at a time.** A program on the computer and one in a container must not
  open the same database together, because the lock between them is not reliable.
- **The containers can do little.** They run without root and without special rights, can write only to
  `data/` and a temporary folder, and open their port for this computer only.
- **Restarts.** The agent comes back after a restart of the computer, until you stop it. The clock in the
  container shows Warsaw time.

| Variable | Default | Meaning |
|---|---|---|
| `INTERNOS_PORT` | `8765` | the port on this computer |
| `INTERNOS_DATA` | `./data` | the folder with your data |
| `INTERNOS_UID`, `INTERNOS_GID` | `1000` | on Linux, who owns the files: `id -u` and `id -g` |

CI builds the image and runs these steps on Linux after every change. They were not tried with Docker
Desktop on Windows or macOS.

## Accounts

| Service | Needed for | Cost |
|---|---|---|
| [Telegram bot](#telegram) | `start` | free |
| [Adzuna API](https://developer.adzuna.com/) | more listings | free key |
| [Gmail drafts](gmail.md) | finished applications in your own Drafts | free, no password for InternOS |
| [Gmail app password](https://myaccount.google.com/apppasswords) | only for reading the inbox: job alerts, noticing answers. Off by default | free, needs 2-Step Verification |
| Claude API | better reading and letters | paid, [prices](https://claude.com/pricing#api) |

The Claude API is optional. Without it, everything works in free mode. See
[AI modes and limits](ai-modes.md). `setup` asks for the keys and writes them to `.env`, where
[`.env.example`](../.env.example) explains all settings.

InternOS never sends an email and never fills in a recipient. It creates a draft in your Gmail once you have [connected it](gmail.md), and until then it
saves drafts as files in `private/outbox/`. The setting `SEND_EMAILS` of older versions has no effect any more.

## Telegram

1. In Telegram, open [@BotFather](https://t.me/BotFather), the one with the blue check mark, and send `/newbot`.
   Choose any name, and then a username that ends in `bot`.
2. BotFather answers with a token. **Whoever has it controls the bot**, so treat it like a password: not in a
   chat, not in a screenshot. If it ever gets out, let BotFather revoke it: `/mybots`, your bot, API Token.
3. Send `/setjoingroups` to BotFather, choose the bot and press Disable. Your bot has no business in groups.
4. Run `internship-agent telegram` and paste the token. It stays invisible and is written only to `.env` on this
   computer. The program then shows a code. Send it to your bot: the account that knows the code becomes the
   owner. Anybody can find a bot and write to it, so the first person who writes is not enough.
5. Run `internship-agent demo --telegram`. It sends made-up listings to your bot, with a made-up person and CV, and
   has no way to reach Gmail. Stop it with Ctrl+C.
6. Run `internship-agent start` when you are ready for your own listings.

**What Telegram gets.** The bot writes to you through Telegram's servers, and chats with bots are not end-to-end
encrypted. The daily summary holds the company, the position, whether you may apply, the score and the link, and
nothing about you. A listing that you ask for with `/search` also shows your travel time and the reasons, which can
name your free hours. A preview shows the email without your signature, so your surname, address and phone number
stay out of it. Your CV goes there only when you press "Show the CV". You can also look at it on this
computer, on the CV page of the dashboard. The trial in step 5 sends nothing about you.

**Without a search of its own.** With `RUN_AT=off` in `.env`, `start` only talks to you, and searches when you send
`/search`.

## Every day by itself

On Windows, one command switches the daily search on. No window has to stay open, and neither `start` nor the
dashboard has to run:

```
internship-agent daily on
internship-agent daily              # is it on, and what happened today?
internship-agent daily off          # also ends a search that runs right now
```

Every day at `RUN_AT`, which is 08:00 in Poland if you do not change it, it searches and writes one summary on
Telegram:

```
📋 Daily summary, 28.12.2026
New internship listings in today's search: 4.
Listings that fit you and that I have not told you about yet: 1

Backend Internship (Python)
Made-up Maps
✅ You can apply
Technical match: 84/100
Open listing
```

- **It only tells.** The summary has no buttons. Nothing is prepared, sent or filled in by itself. To prepare an
  application, run `start` and send `/search`: that brings the same listings with their buttons.
- **Each listing once.** What was in a summary is not in the next one, also when another site shows it. At most
  `max_offers_per_day` of your profile are named, the best first. The others follow on the next days, and the
  dashboard has all of them.
- **The computer was off or asleep.** The search is made up for once, soon after you sign in or wake it up. Days
  that were missed completely are not repeated, because a listing that is still open is found today too.
- **No internet.** It tries six times at most: at once, and after half an hour, 1, 2, 3 and 4 more hours. Then the
  next day begins. If only Telegram fails, the search is not repeated: the summary comes later, or the next day.
- **It never runs twice.** Restarts, a second copy, `start` and the button of the dashboard share one database, which
  knows what was done today.
- **It is free.** Only the rules read the listings, whatever `AI_MODE` says.

**How it works.** The command makes a task called `InternOS daily search` in the Task Scheduler of Windows, for your
account, without administrator rights and without a password. It starts a small program every half hour and after you
sign in. That program looks whether today is done and ends, which takes about a second. It does not wake the computer up.
You can pause the task in the Task Scheduler, too.

**When something is wrong,** `internship-agent daily` says how far today is, and `private/run/daily.log` says why. The
log names no listing, no key and nothing about you. If the search cannot run at all, for example because of a mistake in
the profile, you get one short message a day on Telegram, without the reason. The Overview page says it too when no
daily run has finished for more than a day. After you moved the folder of the program or changed `RUN_AT`, run
`daily on` again. Run `daily off` before you delete the program.

**On Linux and macOS,** let `cron` do the same, in the folder of the program:

```
*/30 * * * * cd /home/you/internship-agent && .venv/bin/python -m internship_agent.daily
```

With Docker, the service `agent` does it as long as it runs.

You can also search without any of this: press "Search for new listings" in the dashboard. That needs only a
profile, no Telegram and no key.

## While `start` runs

`start` talks to you: `/search`, preparing and approving applications, answers and reminders. It has to keep running for
that, and only one can run at a time. It also makes the daily search with its summary when that is due, unless
`RUN_AT=off`. Only this one uses the paid AI, if you have switched that on with `AI_MODE`.

- If a connection fails, it tries again.
- After a problem that it does not know, it goes on and tells you so on Telegram, at most once a day. The
  window in which it runs then shows the kind of problem and the place in the program, but never the
  text of an email or a listing.
- If it was stopped while a draft was being created, it does not try again. It asks you to look in Drafts.

## Backup and restore

```
internship-agent backup             # into private/backups/
internship-agent backup D:\         # or into another folder, best on another disk
internship-agent restore D:\internos-2026-12-24-180000.zip
```

With Docker, `backup` writes into `data/private/backups/`. For `restore`, put the file into `data/`:

```
docker compose run --rm agent backup
docker compose run --rm agent restore internos-2026-12-24-180000.zip
```

**What is in it.** Everything in `private/`: your profile, the database, every version of your CV and the
drafts that were saved as files. You can make a backup while `start` runs.

**Do not share it.** It is not encrypted, and holds personal data: your CV, letters and calendar. Keep
it on this computer or on your own disk, and do not upload it.

**It is complete, or it is an error.** The database names every version of your CV. If the file of one is
missing or empty, neither `backup` nor `restore` goes on: they name it and change nothing. If the file
is lost for good, add `--allow-missing` to go on without it.

**What is not in it.** Your keys in `.env` and the sign-in to Gmail in `private/gmail`, because whoever finds the file
could use them. The
timetable, which is downloaded again. And a CV that `cv_path` in your profile names outside
`private/`: `backup` says so.

**Restoring never replaces anything.** It checks the whole file first and fills only an empty place. If
`private/` has data, it refuses. Rename that folder to `private-old` first, a name that Git ignores
too. A backup from an older version is
brought up to date. If restoring is interrupted, there is no profile yet, and the agent does not
start: rename the folder and restore again.

**Afterwards, the program knows nothing that happened later than the backup.** Before you apply again,
look in Drafts and in Sent. Open letters have to be approved again. New listings, interviews and versions of the CV
get long numbers from a place that each restore leaves to chance, so that an old button on Telegram
cannot decide about a new listing, however often you restore. If the keys are gone too, run
`internship-agent setup`. It keeps the profile unless you want to fill it in again. Gmail is connected again with
`internship-agent gmail on`, and needs the file from Google again.

## Updating

1. Close the dashboard and the window of `internship-agent start`: press Ctrl+C in each.
2. Then:

```
git pull
python install.py               # with Docker: docker compose up --build --detach agent dashboard
```

On Windows, a running program keeps its files, and an update could not replace them. So `install.py` looks first: if
something of InternOS still runs, it says so, stops, and changes nothing. The daily search needs no switching off. If it
runs at that moment, wait half a minute. `python install.py` also repairs an installation that was interrupted, and it
never touches `private/` or `.env`.

The database is brought up to date when a command first opens it. The old file is kept next to it, for
example as `agent.db.v5.bak`, with the number of the version it came from. What changed for the AI
settings stands in [AI modes and limits](ai-modes.md#updating-from-an-older-version).

## When something goes wrong

| Message | What to do |
|---|---|
| `Port 8765 … is in use` | The dashboard or the demo is already open. Or add `--port 8766` |
| `… sources could not be read completely` in the dashboard | "Sources and history" names them with the reason. The others were read, and the next search tries again |
| `InternOS is still open` during `install.py` | Close the dashboard and `start`, wait half a minute, and run it again. Nothing was changed |
| `No module named 'internship_agent'` | An update was interrupted. Close everything of InternOS and run `python install.py` again |
| `The pages are not built yet` | Install Node.js, or a newer one, and run `python install.py` again |
| `The database cannot be used` | Stop the program and look at the reason. If the file is damaged, rename `private/` to `private-old` and restore the newest backup |
| `was written by a newer version` | Update the program |
| `save this file as UTF-8` | Your editor saved `.env` or the profile in an older encoding. Save it again as UTF-8 |
| `RUN_AT=…: use a time from 00:00 to 23:59, or off` | For example `RUN_AT=08:30` |
| `Telegram … is not set up` or `is not a person` | Run `internship-agent telegram`. The owner is one person, never a group |
| `Ignored from another Telegram account or chat` | Somebody else wrote to your bot and got no answer. Nothing to do |
| `InternOS … is running already` | `start` or the trial is open in another window. Use that one, or stop it |
| `Conflict: terminated by other getUpdates request` | The bot runs twice, for example on two computers. Stop one of them |
| `Windows … did not take the task` | The reason of Windows stands behind it. Run the command as yourself, not as another user |
| The daily summary does not come, or `The daily search could not run` | `internship-agent daily` says whether it is on, how far today is, and whether the profile is broken. The reason is in `private/run/daily.log` |
| `not found. First: internship-agent setup` | There is no profile in this folder. Run the command in the folder of the program |
