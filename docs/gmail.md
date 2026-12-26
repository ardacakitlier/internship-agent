# Gmail drafts

InternOS can put an application into your Gmail as a draft: subject, letter, signature and CV. **The recipient is
always empty.** You open the draft in Gmail, look the address up in the official listing, type it in, read everything
once more, and send it yourself. The program never sends an email. Without this setup everything works too, and a
draft is then a file in `private/outbox/`.

- [What the permission says, and what the program does](#what-the-permission-says-and-what-the-program-does)
- [Before you start](#before-you-start)
- [Step by step](#step-by-step)
- [Switching it off](#switching-it-off)
- [When something goes wrong](#when-something-goes-wrong)

## What the permission says, and what the program does

You sign in on Google's own page. InternOS never sees your password and asks for no app password.

Google has no permission for drafts alone. The narrowest one that can create a draft is
[`gmail.compose`](https://developers.google.com/workspace/gmail/api/auth/scopes), and Google's page calls it
**"Manage drafts and send emails"**. It cannot read your inbox. That it could send is why the program itself
makes sending impossible:

- There is no code that sends: no mail protocol, and no address of the Gmail API for sending. A test looks for
  both in every file.
- The only way to Google is a web client with [a short list](../src/internship_agent/web.py) of what may leave:
  sign in, sign out, see whose account it is, create a draft, and read that one draft again. Everything else is
  refused before it leaves your computer.
- The same client looks into each draft before it leaves. Only an email whose headers are the sender, the subject and
  three technical ones gets through. With To, Cc, Bcc or any other header it is refused, however that is written.
- The draft is then read back. If Gmail shows a recipient, or anything else than the preview, a warning stands beside
  the draft from then on.
- Right before each draft, Google is asked whose account this is. If that is not the address in your profile, there is
  no draft.
- `SEND_EMAILS` of older versions has no effect, whatever it says.

What is kept is one key for drafts, in `private/gmail/token.json` on this computer. It never goes to a log, to
Telegram or into a backup. Treat both files in that folder like a password.

## Before you start

- It takes about ten minutes, once.
- **It is free.** Every new project is on Google's
  [Standard Tier](https://developers.google.com/workspace/guides/quota-usage-tiers), which never leads to a bill and allows
  5,000 requests a day. A draft needs four. Link no billing account and do not switch to the "Scaled Tier": both are
  for programs with many users.
- **One address for everything.** The Gmail address in your profile (`email` in `private/profile.yaml`) is the account
  that is connected, the sender of the draft, and the address in your signature and in your CV. Any other account is
  refused. Leave `GMAIL_ADDRESS` in `.env` empty, or write the same address there: two different ones are refused too.
- If you change the address in your profile later, run `internship-agent gmail on` with the new account, start
  `internship-agent start` again, and make a new CV with `internship-agent cv build`.

## Step by step

Google renames buttons now and then. The words below are from
[its help page](https://support.google.com/cloud/answer/15544987) in December 2026.

1. Sign in at <https://console.cloud.google.com/> with that same Gmail account. If it is your first visit, Google asks you
   to accept its terms.
2. Open the page for personal use: <https://console.cloud.google.com/auth/overview/personal>. It creates a project, sets it to
   the user type **Personal** and makes the client in one step.
   [Personal](https://support.google.com/cloud/answer/15549945) means that only your own account can sign in. Google asks for
   no review of such an app, and your sign-in does not end after seven days.
3. Choose the application type **Desktop app**. Leave "Use this client for an AI-powered agent" empty: no AI model gets
   access to your Gmail here. Accept the terms and press **Continue**.
4. Press **Download JSON** in the window "OAuth client created", before you close it. Google shows the secret only
   there. If you missed it, create another client.
5. Switch the Gmail API on for the same project, whose name stands at the top of the page:
   <https://console.cloud.google.com/apis/library/gmail.googleapis.com>, then **Enable**.
6. Move the file into the folder `private/gmail` of InternOS, make that folder if it is not there, and name the file
   `client.json`.
7. Connect:

   ```
   internship-agent gmail on
   ```

   Your browser opens Google's page. Sign in, look at the permission, and allow it. The page then says that you
   can close it, and the terminal shows `Connected, drafts can be created`.
8. If `internship-agent start` is running, start it again. From now on the button in a preview says
   **Create Gmail draft**. A preview from before says **Save as a trial file** and never creates a draft in Gmail.

Never put the file, the secret or a code from Google into a chat, a screenshot or an issue.

**If the page for personal use is not there,** set the project up under **Google Auth Platform**: user type
**External**, your own address as a **test user**, and under **Clients** a client of the type **Desktop app**.
Leave the project in "Testing". Google then warns that it has not checked the app, which is true, because the app is
yours. In this mode [a sign-in ends after seven days](https://support.google.com/cloud/answer/15549945), and you run
`internship-agent gmail on` again. A project that was set up as External cannot become Personal later: make a new one.

**Which account is open in the browser?** The button "Open the draft in Gmail" cannot name an account, because the address
of the page would then hold your email address. If you use several accounts in one browser, Google may open another
one. Look at the picture at the top right first, and switch to the account for your applications.

## Switching it off

```
internship-agent gmail status       # is it connected? This asks Google
internship-agent gmail off          # takes the permission back at Google and deletes the key
```

You can also remove the access at <https://myaccount.google.com/permissions>. Drafts that are in Gmail stay there.
To remove everything, delete the project in the Google Cloud console, and the folder `private/gmail`.

## When something goes wrong

| It says | What to do |
|---|---|
| there is no client file from Google yet | The file has to be exactly `private/gmail/client.json`. Windows can hide the end of a name: `client.json.json` is a common result |
| the file is not of a client of the type 'Desktop app' | Create a client of that type, and download its file |
| the Gmail API is not switched on in your Google project | Step 5, for the project that the client belongs to. It can take a few minutes |
| this is another account than the one in your profile | `internship-agent gmail on`, and sign in with the account of your profile. Or put the right address into the profile |
| `GMAIL_ADDRESS` and `email` are different addresses | Make them the same, or leave `GMAIL_ADDRESS` empty |
| the connected Gmail account, the address in your profile and the sender are not the same | `internship-agent gmail status` says which it is. After a change of the profile, start `internship-agent start` again |
| no sign-in, or it has ended | `internship-agent gmail on`. It ends when you change your Google password, take the access back, do not use it for six months, or after seven days in "Testing" |
| `client_user_mismatch` on Google's page | The project is Personal and belongs to another account than the one that you signed in with |

In all of these cases nothing was created and nothing was sent. If Google takes a draft and its answer gets lost, the
bot asks you to look in Drafts, and creates no second one by itself.
