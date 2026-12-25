# Where the listings come from

A search reads 52 companies through 8 kinds of career page, and two optional sources of your own. It
uses only what a company or service offers to programs: a documented job API, or a page that its
`robots.txt` leaves open and its terms do not forbid. It needs no key for the companies, never logs in,
and does not work around a CAPTCHA or a block.

- [What is read](#what-is-read)
- [What is not read, and why](#what-is-not-read-and-why)
- [How a search treats a site](#how-a-search-treats-a-site)
- [Which internships count](#which-internships-count)
- [Listings that ended](#listings-that-ended)
- [Add a company](#add-a-company)

Looked at in December 2026. Sites change, so this can be out of date.

## What is read

| Kind | Companies | How |
|---|---|---|
| [Greenhouse](https://developers.greenhouse.io/job-board.html) | AppsFlyer, Asana, Box, Datadog, Elastic, GitLab, Graphcore, HelloFresh, Lyft, MongoDB, Nebius, Okta, OKX, Point72, Pure Storage, Qualtrics, RTB House, Squarepoint Capital, Stripe, SumUp, Tenstorrent, Wolt | public job board API |
| [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) | Brainly, Docplanner, ElevenLabs, Hostinger, ICEYE, n8n, OpenAI, Snowflake, Zowie | public job posting API |
| [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api) | AECOM, Bosch, CD PROJEKT RED, Delivery Hero, Devoteam, Endava, H&M Group, InPost, Nagarro, Netcompany, NielsenIQ, People Can Fly, SGS, Sigma Software | public posting API |
| [Lever](https://github.com/lever/postings-api) | Palantir, Veeva | public postings API |
| [Workable](https://help.workable.com/hc/en-us/articles/115012771647) | Netguru | public jobs endpoint |
| SAP SuccessFactors | Allegro, EY | the sitemap of their career site, then the pages of internships |
| Own site | Amazon, Microsoft | the search that their career site itself uses, where `robots.txt` allows it |
| Adzuna, optional | many | [official API](https://developer.adzuna.com/) with your own free key |
| Job alert emails, optional | LinkedIn, Pracuj.pl, OLX, Indeed, Just Join IT | the alerts that these sites send to your own inbox |

The list stands in [`companies.py`](../src/internship_agent/sources/companies.py). Each company had jobs in
Warsaw, or remote ones in Poland, when it was added. That says nothing about internships: most companies
have none on most days.

## What is not read, and why

| Site | Reason |
|---|---|
| Just Join IT, Rocket Jobs | `robots.txt` closes the API, and the terms forbid automatic extraction without written consent |
| No Fluff Jobs | `robots.txt` closes the API and the pages of the listings |
| Pracuj.pl, theprotocol.it, Bulldogjob | programs are stopped by a bot check, and there is no public API |
| solid.jobs | the terms forbid copying the listings |
| Google | `robots.txt` closes the job results |
| NVIDIA, Intel, Visa | their Workday sites refuse automatic requests |
| IBM | the career site answers programs with a challenge |
| Cisco, Mastercard, Oracle, PwC | the terms of the site forbid robots |
| Revolut | `robots.txt` closes the listings, and programs are refused |
| Spotify | its public board is empty, and `robots.txt` closes the site's own API |
| Goldman Sachs | `robots.txt` allows single jobs, but no list of them |
| JPMorgan | no documented permission for programs |
| Accenture, Barclays, Deloitte, KPMG, SAP | no public API, and the sitemap names no jobs, or none in Poland |
| Samsung | no open way to read the jobs was found |

For the job sites, the alerts are the way that the sites themselves offer: create an alert there, let it
come to your inbox, and set `READ_JOB_ALERTS=true`. For the companies, open their career pages yourself
now and then.

## How a search treats a site

- **It only reads.** The client of a search refuses every request that is not GET. No profile,
  name, CV or address is in any of them, and a site sees a program that calls itself `internship-agent`.
- **It asks `robots.txt` first** on the career sites that are no documented API, and reads nothing that
  is closed there.
- **It reads each company once** per search, few at a time, with pauses where a site asks for them. The
  button on the dashboard can start a search every 15 minutes at most.
- **One site that fails stops nothing.** The others go on, and the dashboard names the one that failed with
  the reason: not reachable, refused, unknown address, an answer that was not understood, or your settings.

## Which internships count

- **The title** has to say internship, working student, trainee or student program, in English or Polish:
  *intern*, *summer internship*, *staż*, *stażysta*, *praktyki*, *praktykant*, *student* and similar words.
- **The field does not matter for being found:** software, Python, Java, frontend, backend, testing, IT and
  technical support, data, SQL, BI, security, cloud and more. The page "Discover" can filter by field, and
  the score says how well a listing fits you.
- **The place** is Warsaw, remote work that is possible from Poland, or all of Poland without a city.
- **First year of studies.** When a listing says in its own words that first-year students or people without
  experience are welcome, it is marked. The mark changes no score.
- **Once, not twice.** The same opening from two sources is one listing. The company's own page wins over a
  copy. When it is unclear whether two are the same, you see both.

## Listings that ended

- **Last day to apply:** taken from the field of the source, or from clear words in the text, such as "apply
  by 15 January 2027" or "aplikuj do 15.01.2027". After that day, the listing is marked as expired.
- **Closed:** a listing that is missing from the company's own page, when that page was read completely. When
  it comes back there, it is open again. A search engine or an email never closes anything, and never opens again what
  the company has closed.
- **Not seen for 30 days:** treated as closed. For a listing that was found on the company's own page, only that page counts,
  because copies elsewhere often stay for months.
- **Changed:** when the company's own page has a new text, the new one counts, also for a listing that was suggested to
  you before. Copies elsewhere change nothing.

Such listings stay in the lists, below the others, and are not suggested any more. Not every company states
when it published a listing or until when it can be answered. Then the page says so and guesses nothing.

## Add a company

If a company uses one of the kinds above, add it to `private/profile.yaml`:

```yaml
extra_boards:
  - {provider: greenhouse, token: examplecompany, company: Example Company}
```

The token says which company it is:

| Provider | Token | Example of an address |
|---|---|---|
| `greenhouse` | name in the address | `job-boards.greenhouse.io/`**`examplecompany`** |
| `ashby` | name in the address | `jobs.ashbyhq.com/`**`examplecompany`** |
| `lever` | name in the address | `jobs.lever.co/`**`examplecompany`** |
| `smartrecruiters` | name in the address, with its capital letters | `careers.smartrecruiters.com/`**`ExampleCompany`** |
| `workable` | name in the address | `apply.workable.com/`**`examplecompany`** |
| `successfactors` | host of the career site | **`careers.example.com`** |

`amazon` and `microsoft` are the companies themselves, with a country as the token. Before you add a
`successfactors` site, look at its terms: the program checks `robots.txt`, but it cannot read terms.
