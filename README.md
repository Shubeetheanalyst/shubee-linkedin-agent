# Flowzen LinkedIn Agent

A LinkedIn growth assistant that runs 24/7 in **n8n** and talks to you on **Telegram**.

Every week it plans your posts from your own GitHub projects. Every day it writes a post,
cleans the AI fingerprint out of it, and sends it to Telegram with an **Approve & Post**
button. It also finds people worth connecting with and posts worth commenting on, and
drafts the note or comment for you.

You stay in control: nothing goes on LinkedIn until you tap Approve, and connection
requests and comments are sent by you. That keeps your account inside LinkedIn's rules.

Built by [Flowzen AI Agents](https://www.linkedin.com/company/flowzen-ai-agents/).

---

## What it does

| When | What arrives in Telegram | What you do |
|---|---|---|
| Monday 9:00 | This week's plan: one post per day, built from your GitHub repos | Read it |
| Daily 16:00 | Today's draft with **Approve & Post / Rewrite / Skip** buttons | Tap a button |
| Daily 10:00 | 15 people to connect with, one message each, with a personal note | Open link, Connect, paste note |
| Daily 10:00, 13:00, 16:00, 19:00 | 3 fresh posts to comment on, each with a drafted comment | Read post, paste comment |
| 1st of the month | Profile score out of 100 and copy-ready rewrites | Apply what you like |

Notes and comments arrive in a grey box: **tap it once and Telegram copies it**.

Times follow the workflow timezone (default `Asia/Karachi`, change it in n8n:
Workflow → Settings → Timezone).

### Telegram commands (any time)

| Command | What it does |
|---|---|
| `/post` | Today's draft from the plan, right now |
| `/post <idea>` | A draft from your own idea |
| `/plan` | Make this week's plan now |
| `/people` | People to connect with, now |
| `/find` | Posts to comment on, now |
| `/comment <paste a post>` | Comment options for that post |
| `/reply <paste comments>` | Replies to comments on your post |
| `/dm <who + why>` | Connection note, first message and two follow-ups |
| `/inbox <paste messages>` | Sorts messages (lead / recruiter / peer / spam) and drafts replies |
| `/profile <headline + About>` | Profile score and rewrites |
| Paste any LinkedIn text | The bot works out which of the above you need |
| Reply to a DRAFT with your own text | Your version gets its own Approve buttons |

### How the writing works

The prompts come from the open-source **LinkedIn agent skill pack** (MIT) in
[`skills/`](skills): `li-plan`, `li-post`, `li-human`, `li-comment`, `li-dm`,
`li-reply`, `li-inbox` and `li-profile`, with the 21 hook formulas and the profile
rubric. They are embedded into the workflow, so n8n needs no extra files.

Every draft then goes through a JavaScript port of `li-human`: invisible
characters, em dashes, curly quotes and 113 stock "AI words" are removed before you
see it. Posts only use facts from your GitHub READMEs and the results you list in the
setup form; anything missing comes back as `{{your number}}` instead of being invented.

---

## What you need

All free to start.

| Service | Why | Cost |
|---|---|---|
| [n8n](https://n8n.io) (Cloud or self-hosted, version 1.80+ ; tested on 2.40) | Runs everything | Self-hosted free, Cloud paid |
| Telegram bot | Where you approve and copy | Free |
| [Google Gemini API key](https://aistudio.google.com/apikey) | Writes the drafts | Free tier is enough |
| LinkedIn developer app | Posts with LinkedIn's official API | Free |
| [Serper.dev](https://serper.dev) key | Finds people and posts via Google | 2,500 free searches (about 16 months at 5 a day) |
| A LinkedIn Company Page you admin | LinkedIn requires one to create an app | Free |

---

## Setup (about 30 minutes)

### 1. Telegram bot
1. In Telegram, open **@BotFather**, send `/newbot`, pick a name.
2. Keep the **token** it gives you.

### 2. LinkedIn app
1. If you don't admin a Company Page, create one: <https://www.linkedin.com/company/setup/new>.
2. Go to <https://www.linkedin.com/developers/apps/new>.
   - App name: anything **without the word "LinkedIn"** (it is rejected).
   - LinkedIn Page: your Company Page.
   - Privacy policy URL: host [`privacy.html`](privacy.html) (GitHub Pages works) or use your site.
   - Logo: any square image (one is in [`assets/logo.png`](assets/logo.png)).
3. **Products** tab → request **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**. Both are approved instantly.
4. **Auth** tab → **Authorized redirect URLs** → add
   `https://YOUR-N8N-DOMAIN/rest/oauth2-credential/callback`
5. Keep the **Client ID** and **Primary Client Secret** (use the Copy button).

### 3. Import the workflow
1. In n8n: **Create workflow** → menu **⋯** → **Import from File** →
   [`workflows/flowzen-linkedin-agent.json`](workflows/flowzen-linkedin-agent.json).
2. Save.

### 4. Credentials
Open each node below and choose **Create new credential**.

| Node | Credential type | Fill in |
|---|---|---|
| Telegram Trigger (then pick the same one in Send Draft, Send Text, Edit Message, Answer Button) | Telegram API | Bot token |
| Gemini | Google Gemini (PaLM) API | API key |
| LinkedIn Me (then the same in LinkedIn Post) | LinkedIn OAuth2 API | Client ID, Client Secret. **Turn OFF "Legacy" and "Organization Support"** before you connect, then click **Connect** and **Allow** |
| Serper Profiles (then the same in Serper Posts) | Header Auth | Name: `X-API-KEY` (exactly), Value: your Serper key |

> If the Legacy / Organization Support switches are not visible in your n8n version and
> Connect fails with `unauthorized_scope_error` for `r_emailaddress`, see
> [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

### 5. Turn it on
1. Click **Publish** (or toggle **Active** on older n8n).
2. In Telegram, send `/start` to your bot. The first private chat that messages the
   bot becomes its owner; everyone else is ignored.

### 6. Tell it about you
Open the **Setup Form** node, copy its **Production URL**, open it and fill it in:

- **What you sell** and **Who you want as clients** (comma-separated roles)
- **Target countries or cities**
- **Keywords for posts to comment on**
- **GitHub username**: plans are built from your public repos
- **Real results you can mention**: one per line, only true things
- **Never write about**: employers, NDA clients, topics. **Put a repo's exact name here to stop it ever being used.**
- Optional: current headline and About (for the monthly profile check), voice notes,
  timezone, posts per week (7 = every day), people per day, Gemini model

You can submit the form again at any time; it replaces the previous settings.

### 7. Test
Send `/plan`, then `/post`. Check the draft, then tap **Approve & Post**. The message
turns into **POSTED** with the post's ID.

---

## Every 60 days

Standard LinkedIn apps give tokens that last **60 days** with no refresh. When a post
fails with a token error, the bot tells you in Telegram. Open n8n → Credentials →
your LinkedIn credential → **Connect** → **Allow**, then tap **Approve & Post** on the
draft again.

---

## What it will not do, on purpose

- **Post without your tap.** Every post waits for Approve.
- **Send connection requests, DMs or comments for you.** LinkedIn has no official API
  for that, and the unofficial tools that do it get accounts restricted. The bot drafts;
  you send.
- **Read your LinkedIn inbox or comments.** No API allows it. Paste them into the bot
  (`/reply`, `/inbox`) and it drafts the answers.
- **Invent results.** Facts come only from your READMEs, your results list, or text you paste.

LinkedIn throttles accounts that send more than about 20 invites a day. Keep to the
daily list.

---

## Files

```
workflows/flowzen-linkedin-agent.json   the n8n workflow (import this)
build.py                                regenerates the workflow from skills/
skills/                                 the li-* prompts, hook formulas, lexicon, rubric
docs/TROUBLESHOOTING.md                 every error we hit in setup, and the fix
privacy.html                            privacy policy for your LinkedIn app
assets/logo.png                         a square app logo
```

To change prompts or schedules, edit `build.py` or the files in `skills/`, run
`python build.py`, and import the new JSON. Re-importing creates a new workflow: pick
your existing credentials on it, publish it, deactivate the old one, and submit the
setup form again (settings live in the workflow's own storage).

---

## Credits and license

- LinkedIn skill pack (prompts in `skills/`) by Jake Schincariol,
  [github.com/Jakeschincariol/linkedin-agent-skill](https://github.com/Jakeschincariol/linkedin-agent-skill), MIT.
- n8n workflow, Telegram bot and packaging by Flowzen AI Agents, MIT. See [LICENSE](LICENSE).

This project is not affiliated with or endorsed by LinkedIn, Telegram, Google or Serper.
