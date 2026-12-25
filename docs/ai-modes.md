# AI modes and limits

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
- A search that you start in the dashboard uses rules only, in every mode. It sends no paid request.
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
not change. A listing that Claude has read and Python then rejected, because a requirement is clearly not
met, stays rejected, unless the company edits it. One with a low score is kept: missing skills can be learned,
and your profile can change. Looking at it again costs nothing until then. After that, Claude reads it again,
within your limits, and the most promising listings come first.

**What Claude is not asked.** Its instructions and the format of its answers did not change, so stored
answers stay valid. With `skill_levels` in your profile, Claude sees them too, and reads open listings once
more. Graduation, the year of studies and wishes about languages are read by the rules in
every mode. Where both read the same thing, such as weekly hours, Claude's answer counts. Rules alone
never drop a listing for good, also not one that Claude has read.

**When the AI cannot be used**, because the limit is reached, credentials are missing or Claude cannot
be reached, the search goes on with rules and says so. Good listings are still offered, with a note
on the card. Unclear ones wait for the next search. You get a template letter with a warning above
it, and a change that fails leaves your letter as it was. After a lasting problem, or three failures
in a row, that search sends no more requests.

![AI usage: limits, tokens and requests per day](screenshots/ai-usage.png)

**See what was used**: `/usage` on Telegram, or `internship-agent usage`. Both show the mode, what is
left today and this month, tokens, answers taken from the cache and whether rules are standing in for
the AI. The cost is an estimate from prices that you enter in `AI_PRICES`, never a bill. The program
contains no prices, because they change.

The log holds the time, model, kind, result, tokens and estimated cost of each request. It never
holds the prompt, the listing, your CV or a key. Claude's answers, letters included, are kept in a
separate table so that they can be reused. Both are in `private/agent.db`, which Git ignores.

## Settings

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

## Updating from an older version

- `USE_CLAUDE=true` without `AI_MODE` now means `economy`. `USE_CLAUDE=false`, or nothing, means
  `free`. A key alone never starts paid requests. When both are set, `AI_MODE` counts.
- `agent.db` is brought up to date when a command first opens it. The old file is kept next to it,
  for example as `agent.db.v5.bak`, with the number of the version it came from. Offers, drafts and
  applications stay as they are.
- Listings that rules rejected in the past stay rejected, unless the company edits them.
- Good listings that were still waiting to be offered are read once more, within your limits, because
  older versions did not keep the answers.

## How much less is that?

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
