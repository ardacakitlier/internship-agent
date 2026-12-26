# Guide

What each part of InternOS does, and what it does not do. How to install and run it stands in
[Running InternOS](running.md), and how it is built in [Architecture](architecture.md).

- [Finding internships](#finding-internships)
- [The dashboard](#the-dashboard)
- [Preparing an application](#preparing-an-application)
- [After you applied](#after-you-applied)
- [Your calendar](#your-calendar)
- [Your CV](#your-cv)
- [Is it working?](#is-it-working)
- [Limits](#limits)

## Finding internships

**Sources.** The career pages of 52 companies with jobs in Warsaw or remote ones in Poland, the Adzuna API,
and the alert emails that LinkedIn, Pracuj.pl, OLX, Indeed and Just Join IT send you. It does not scrape
those sites or log in to them. [Where the listings come from](sources.md) names every company, what is left
out and why, and which titles count as an internship.

**When it searches.** Every day [by itself](running.md#every-day-by-itself), when you send `/search` on Telegram, and
whenever you press "Search for new listings" on the Overview or on Discover. All do the same search and differ in what
follows: the daily one writes a short summary on Telegram, `/search` sends the listings that fit with buttons to prepare
an application, and the button of the dashboard writes nothing. The button and the daily task of Windows never use the
paid AI, whatever `AI_MODE` says.

**Listings that ended.** When the last day to apply has passed, or the company's own page no longer shows a
listing, it is marked, moves below the others and is not suggested any more.

**Same opening or not.** An opening is known by the id its hiring system gives it, so two teams can
use one title and both are shown. A copy on another site is matched by company and title, and only
if the team, place, period and date do not disagree. When it is unclear, you see both.

**The model reads, Python decides.** Claude turns a listing into facts: weekly hours, required
languages, office address, how well the skills match. Ordinary, tested code compares those facts
with your profile, so the same facts always give the same decision, and every rejection comes with
its reason. Without Claude, a simpler keyword reader does the same job for free. Keywords can offer
you a listing, but they never drop one for good: what they do not recommend is kept as undecided.
A low score drops nothing either, whoever gave it.

**The technical match and whether you may apply are two answers.** The match says how well your skills
and interests fit, less a long trip. Eligibility compares what the listing demands with your profile, and
neither one changes the other. Skills are not part of eligibility, because an internship can teach them:

| | When |
|---|---|
| Eligible | you meet everything that the listing demands |
| Conditionally eligible | something is open, such as full-time work without dates, or a graduation in a part of your year |
| Not eligible | at least one requirement is clearly not met |
| Not enough information | the listing does not say how much you would work |

- **What is compared.** Weekly hours, full-time or part-time, summer or term, the length, being a student
  or a graduate, the year of studies, the date of graduation, languages with their level, and your limit
  for the trip. The rules know English and Polish.
- **Full-time counts as 40 hours a week.** In the summer that is fine. During the term, or for more than
  four months, it is compared with your free hours. When the listing gives no dates, it stays open.
- **A language without a level** counts as B2. With less than that, it stays open.
- **A wish is no requirement.** "German is a plus" is shown, but never counts against a listing.
- **In doubt, nothing is held against a listing.** What is missing or unclear is shown as a question to
  ask. Only a requirement that is clearly not met rules a listing out.
- **Nothing is hidden.** A listing that you may not apply to is never called a strong match and comes
  after the others in "Best match", however high its score is. It keeps that score, and its page names each
  requirement next to the sentence of the listing that says so.

**How the score is counted.** Without Claude, it starts at 30. Up to 55 points come from skills and up
to 15 from interests, five for each one that the listing mentions. A long trip takes points off.

| You know the skill | Required | Nice to have |
|---|---|---|
| advanced: you made a project alone | 10 | 4 |
| intermediate: you write a small program alone | 8 | 3 |
| beginner: seen in a course | 6 | 2 |
| not at all | 0 of 10 | 0 of 4 |

The points for skills are 55 × what you get ÷ the most that these skills could bring. So a gap lowers the
score, a required one more than one that is nice to have. An example: a listing requires Python, SQL and React,
and Docker is a plus. With Python as a beginner and SQL as intermediate, you get 6 + 8 of 34. That is 23 of 55
points.

- **Your levels** stand under `skill_levels` in your profile, and `internship-agent setup` asks for them. A skill
  without a level counts as intermediate, and the page says that your profile leaves it open.
- **Few skills say little.** A listing that names only one is counted out of 20, so one known tool is no
  perfect match. One that names none gets no points for skills.
- **The scale:** from 80 you have most of what is asked for, 60 is a realistic stretch, below 40 it is
  another field. Whoever has seen all that is required in a course, and shares three interests, gets 78.
- **With Claude**, the score is its own judgement of the whole listing on the same scale, and the page says so.

**Commute.** The program reads Warsaw's public transport timetable (about 168,000 stop-to-stop hops
on a weekday morning) and runs the
[Connection Scan Algorithm](https://arxiv.org/abs/1703.05997) from your home. That gives the travel
time to every stop in the city in about a second. Your home address is never sent to a maps
service.

![The commute page: remote, hybrid and office work compared, a map of travel times, and the trips](screenshots/commute.png)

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

![The skills page: technologies by the number of listings that ask for them, and what is worth learning next](screenshots/skills.png)

- **It reads lists, not only words.** "Java or Kotlin" is one wish that either one fulfils, and what
  stands under "Nice to have" is counted apart. "Go to our page" does not ask for Go. Whoever knows
  FastAPI knows Python, but not the other way round.
- **Only listings that a skill could open up count.** Where the language, the hours or the trip rule a
  listing out, one more technology would not help.
- **What is worth learning** is worked out step by step. Each time, the skill that the most listings
  still require comes first, and listings where nothing else is missing count twice. The steps before
  it count as learned, so of "Power BI or Tableau" it suggests one.
- **A score explains itself.** Every listing shows the points for skills and interests, what a long
  trip took off, and your own minimum. If the score comes from keywords, it lists every skill that the
  listing names, with its weight, your level and what it brought.
- **It only sees names.** A technology that a listing mentions in passing counts as well, and one that
  is not in the catalogue is found only if your profile names it.

**Hours.** Each day counts with its longest free stretch between 8:00 and 18:00, from four hours up
to eight. For one listing, the trip between classes and the office is taken off as well, so it can
show fewer hours than your profile. Then it names both: "The commute leaves 24 of your 25 free
hours".

## The dashboard

`internship-agent dashboard` shows your own data at `http://127.0.0.1:8765`. It works next to
`internship-agent start`, or without it. `--port` changes the port, and `--no-browser` only prints
the address.

| Page | What it shows |
|---|---|
| Overview | what waits for your answer, a search for new listings, what was found, the best matches, opportunities by state and the schedule |
| Discover | every listing, with its match, whether you may apply, its source and its last day, a search for new ones, filters, sorting and pages |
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
| ![The list of internships with match, place, commute, hours and status](screenshots/discover.png) | ![The overview in light mode](screenshots/overview-light.png) |

English and Turkish, dark and light. Ctrl+K searches and jumps, and everything works with the
keyboard.

A listing is **open to apply** when it is recommended, was shown by a source in the last 30 days, and
is neither answered nor in your Gmail as a draft. "Strong matches" counts those that reach the score without an unmet
requirement, and opens exactly that list. Everything else stays in Discover and Applications.

**Needs your attention** counts what only you can settle: drafts that Gmail did not confirm, answers of companies to
read, interviews without a time, drafts that wait in Gmail for you to send them, drafts that failed, letters to approve
and suggestions to decide on.
Every number opens its list. The answer itself is given in Telegram.

**Search for new listings.** While a search runs, the page shows how many sources have been read, and it goes
on when you close the page. After it, you see how many internships were found, how many of them are new, how
many were known already, and how many are suitable: open, without an unmet requirement and above your own
minimum. "Sources and history" lists every source that was read, the ones that failed with the reason, and
the earlier searches.

- Only one search runs at a time, also when the daily one is under way. After one, the button rests for 15 minutes,
  because the sites are not ours and listings do not change that fast.
- A source that fails does not stop the others. If none can be reached, the search does not count.
- In the demo the button does nothing, because the demo never uses the network.

**It finds, and never acts.** That search is the only thing a page can start. It reads public pages and
compares them on your computer. No button here applies, sends an email or a message, or asks the AI. Applying
stays in Telegram, with the preview and the approval described below. Opening or refreshing a page costs
nothing and searches nothing.

**It does not guess.** What a listing does not say is shown as "Not stated". A travel time that is
only an estimate says so. A history that began before this version recorded it is marked as
incomplete, and an assessment made for an older profile says that too. The settings page shows what
the agent's own records prove, such as "Worked 10 hours ago", and otherwise "Filled in, not checked".

<img src="screenshots/mobile.png" width="260" alt="The overview on a phone-sized screen">

## Preparing an application

**The program prepares, you send.** InternOS puts a finished email into your Gmail as a draft, if you ask for it.
It has no code that sends one. You open the draft in Gmail, read it, and press Send there yourself.
[Gmail drafts](gmail.md) shows how to connect your account. Without that, a draft is a file on your computer.

1. **Prepare application** on Telegram writes the letter and shows the whole email: recipient, subject, text and the name
   of the CV, with the link of the listing above it. Below the recipient stands the sentence of the listing that gives
   the address, in its own words and with the headings right above it, so you can check it at a glance. Your signature is left out of the chat. "Show the
   CV" opens the exact file that would go with it. To change the letter, reply to the message.
2. **Create Gmail draft** puts exactly that into Drafts. The program then reads the draft back and compares it with
   the preview. If it could not, or something differs, a warning stands beside the draft from then on, however often you
   open it. The answer has a button that opens it in Gmail: check there that the right account is open.
3. **You send it in Gmail**, and then press **I applied**. A draft counts nowhere as an application, not in the lists, the
   dashboard or the analytics, until you say so.

**When there is no draft.** The letter and the link of the listing come without a button for a draft, with the reason:

- **No address that could be verified.** A sentence of the company's own listing has to ask for applications at the
  address, as in "Send your CV to …" or "CV prosimy wysyłać na adres …", and the address has to be on a domain of that
  company. "Apply" and an address in one sentence are not enough: "Apply through our portal, for more information
  contact …" gives none. Addresses for information, support, questions, accessibility or privacy do not count, and
  listings from search engines or alert emails are not enough. Nothing is ever guessed.
- **The address is for something else.** "For the London office, send your CV to …", "for our sales team", "only for
  full-time roles", "if you live in Germany": every word about whom or what an address is for has to fit this
  listing. What the program does not understand counts as a doubt, and a doubt means no address.
- **It stands in the section of somebody else.** Below "London office" or "Sales team", no address counts, whatever
  stands between that heading and the address. A text does not show where a section ends, so this holds down to the
  end of the listing.
- **The company's page shows no text at the moment.** What is known about the listing stays, but the address in the
  old text does not count until the page has a text again.
- **The listing contradicts itself.** It gives two addresses for applications, takes no applications by email, or asks
  you to apply on a page in another sentence. Only when it offers the choice ("or send your CV to …", "you can also …") is
  the address used. Most companies take applications only on their own page, so the page is the usual case.
- **The listing has ended**, or its source has not shown it for a while.
- **Something does not belong together.** The letter names another company or another position from your listings, or
  the CV was made for another one.

**What a press can do, and what not**

- **One listing, one draft.** Pressing twice creates one, and pressing an old preview creates none. If you delete the
  draft in Gmail, the program still counts it as created.
- **One yes, one application.** Each has its own preview and its own approval, also in the same minute. No setting, score
  or time approves for you.
- **No answer means no.** A preview can wait for weeks. Nothing happens because of a new search or a new start.
- **Only you can press.** The bot listens to your account in your private chat with it. Messages and buttons from
  any other account or from a group are dropped without an answer.
- If the recipient, your CV or your details change after the preview, you get a new one to approve. The same
  happens when you connect Gmail in between: a preview for a file never creates a draft in Gmail.
- **If the company changes its listing, old previews end.** The next search brings the new text, and with it a new
  recipient or none. The score stays that of the old text, and the preview says so. A draft that is in Gmail already is
  left alone, with a warning beside it.
- **A lost answer is not repeated.** When Gmail takes the draft and its answer never arrives, or the program is closed in
  that second, the bot asks you to look in Drafts. Only your answer decides what happens next.
- **The CV has to be yours, as it was saved.** It has to be a PDF whose text can be read, with your name, your email
  address and your phone number as they stand in your profile, and no other email address. A version has to be the
  same file, byte for byte, that `cv build` made. Otherwise there is no preview and no draft, and you are told what is wrong.
- Skipping an internship closes its open preview too. A draft that is in Gmail already stays there, and you are told so.
- The program fills in no application form, accepts no interview and answers no email. It has no code for it.

## After you applied

`/applications` on Telegram lists what you applied to. One press records an interview, a job offer or
a rejection, and another press corrects it. The dashboard shows the stage and the whole history.

![Submitted applications: applied with an answer to read, interview, job offer and rejection](screenshots/applications.png)

Reading your inbox is switched off, and separate from the drafts: their permission cannot do it. If you want it, it
needs `READ_REPLIES=true` and a Gmail app password in `.env`. `start` then looks for answers in your inbox, every half
hour and only while an application is open. It then names the application on Telegram, says what the
email looks like, and asks you to read it in Gmail and press what is true.

- **It finds an answer** by the id of the email it answers, by the sender's address or company, or by
  the company's name in the sender or subject. Only then is the text of an email downloaded, at most
  its first 500 kB.
- **It guesses the meaning** with rules in [`replies.py`](../src/internship_agent/replies.py) that know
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

![One week with classes, imported events, two interviews, a clash, and the free hours](screenshots/calendar.png)

When you record an interview on Telegram, the bot asks when it is. Reply in your own words, such as
`14.01 15:30-16:30 Google Meet` or `tomorrow 10:00 Prosta 20`, in English or Turkish. It repeats what
it understood with the weekday, says what else takes place at that time, and offers a link that adds
the interview to Google Calendar. Another reply moves the interview. While `start` runs, it reminds you
a day and two hours before. When the place is the office from the listing, it also says when to leave
home.

Write the time on the 24-hour clock, as it is in Warsaw, and the place after it. `2:30 PM`, `15:00-17`
and `14:30 UTC` are not understood. Then nothing is saved, and the bot asks again with an example.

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

InternOS puts the file at `private/cv.pdf` into the drafts, and that can stay all you need. Or let the program make
your CV: copy [`cv.example.yaml`](../cv.example.yaml) to `private/cv.yaml`, add your jobs and
the details of your projects, and run:

```
internship-agent cv build --open      # the PDF for all listings
internship-agent cv use 1             # use version 1 from now on; "cv own" goes back to your file
internship-agent cv build 12 --open   # for listing 12, and only for it
internship-agent cv check 12          # what a program can read in it, and what the listing asks for
internship-agent cv letter 12         # the letter for listing 12 as a PDF, for a form
internship-agent cv                   # all versions, and which company got which
```

![The CV page: the CV in the order that a listing asks for, what the listing asks for, and the file for the drafts](screenshots/cv.png)

- **It invents nothing.** The PDF contains only what stands in your two files. For a listing, rules
  change the order: skills and projects that it asks for come first. If that takes more than one
  page, projects that show nothing of it are left out, and you are told which. No AI is asked, and it
  never gets `cv.yaml`.
- **It gives advice, and leaves the rest to you.** For each thing a listing asks for, it says whether
  your CV shows it in a job or project, only lists it, uses another word for it, or does not have it.
  A letter that names a technology missing from your profile gets a warning above its preview.
- **It checks what programs need.** Employers read CVs with programs (ATS). None of them publishes its
  score, so InternOS does not make one up. It opens the file that goes into the draft and looks at what can go
  wrong in any of them: text that cannot be read, missing contact details, unusual headings, too many
  pages, skills that are not named.
- **Every version is kept.** A new one is a new file and goes into no draft by itself, unless you made it for
  that listing. The preview on Telegram names the version, and the approval holds for exactly that
  file. What is in a draft can neither be overwritten nor removed with the program. If your own file goes
  into a draft, a copy of it is kept as well. If the file of a version gets lost or changed, `cv build` makes a
  new version and leaves the old one as it is.
- **Versions from before this check** cannot be used until you run `internship-agent cv build` once. It draws the CV
  again and compares: if the old file is the same, the old version is confirmed, and if not, you get a new one.

## Is it working?

The Analytics page looks back: from the listings that were found to the job offer, week by week, and
by company, position and source.

![Analytics: submitted applications, how many were answered, led to an interview or a job offer, how long answers take, and the steps from a listing to an application](screenshots/analytics.png)

- **An answer counts once you have noted it.** What the rules guess about an email changes no number.
  Such answers wait on their own line until you say on Telegram what they mean.
- **No percentage below ten.** One interview after two applications is not a success rate of 50%. Until
  there are ten, the page shows only the counts.
- **What was not recorded is not filled in.** Weeks and months that an older version recorded only in
  part are left out, and the current one is marked as unfinished. An answer that you noted without an
  email counts from the day of your note.
- **Companies and positions are grouped by rules.** "Acme sp. z o.o." and "ACME" are one company.
  Positions are read from the title in [`positions.py`](../src/internship_agent/dashboard/positions.py),
  and an unclear title goes to "Other". The AI is not asked.
- **The cost is an estimate** from the prices in your `.env`, like everywhere in InternOS. The cost per
  application includes the listings that led to nothing, and the page says when a price is missing.

## Limits

- The dashboard is for one person on one computer. It has no accounts.
- The program does not see what you do in Gmail. It does not know whether you sent a draft, changed it or attached another
  file, until you press "I applied", and it records the CV that it put into the draft.
- An answer is noticed only in the inbox of your Gmail address, and only if you switched that on. An email
  in Spam, a call, or a message on a company's site is not. Record those with `/applications`.
- The rules can misread an answer or miss one, and an answer in a language other than English and
  Polish is only reported, not understood. They were tested on made-up emails, not on real ones.
- The program guesses no time of an interview from an email. You enter it, because the email's text is
  not kept, and a wrong time would cost more than one message.
- Reminders need `start` to run, and so does reading a linked calendar again. The daily task of Windows uses the copy
  that `start` made last. That copy can be hours old, because Google itself refreshes the iCal address only now and
  then.
- The daily task needs a computer that is on, and somebody who is signed in. It does not wake the computer up.
- If the connection breaks in the moment in which Telegram takes a summary, the same summary can come twice.
- The reasons for and against a listing are shown as they were written during the search, in the
  language of your Telegram messages. Listings stay in their own language.
- The rules for requirements know the usual sentences, not every one. Before you apply, read the listing
  itself: its page shows which sentences were understood.
- Listings that were judged by an earlier version name no eligibility of their own until they are judged
  again. An unmet requirement that was found then still counts.
- The pages are built once after the installation, and again after an update.
- Whether a heading speaks of another office is read from words, because a listing has no reliable layout. Unusual
  headings can hide a correct address, and you get the page instead. A single word in small letters in the middle of
  a list is taken for a line of that list. The preview shows the headings, so look at them.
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
- Large Polish job sites and some large companies do not allow programs to read them. Their listings arrive
  only through the alerts that you set up there. [The list](sources.md#what-is-not-read-and-why) names them.
- The last day to apply is known only when the source states it, or when the text says it in clear words.
