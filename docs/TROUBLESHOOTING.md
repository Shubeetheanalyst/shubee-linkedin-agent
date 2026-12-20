# Troubleshooting

Every problem below happened during the first real install. Each has the exact error
text, so you can search this page for what you see.

To see what happened on any run: n8n → open the workflow → **Executions** tab → click
the run → the red node shows the error.

---

## The bot doesn't answer at all

**Check 1: is the workflow published?** The Telegram trigger only listens while the
workflow is active. Click **Publish**.

**Check 2: did the bot ignore you?** Open the latest execution. If it stopped after
**Route → Mode** with `mode: "ignore"`, the bot has an owner already and it isn't this
chat, or the message came from a group. The first *private* chat that messages the bot
becomes its owner. To reset the owner, re-import the workflow (settings are stored per
workflow) and message it from the right account first.

**Check 3: is there a second workflow using the same bot?** Telegram sends a bot's
messages to only one webhook. Deactivate any other workflow with a Telegram Trigger on
the same token.

---

## `This model models/gemini-2.5-flash is no longer available to new users`

Google retires models for new keys. Submit the setup form again with a current model
in **Gemini model**, for example `gemini-3.5-flash-lite` (the error message usually
names the replacement). The default in this repo is `gemini-3.5-flash-lite`.

---

## LinkedIn Connect: `unauthorized_scope_error` ... `r_emailaddress` is not authorized

n8n's LinkedIn credential asks for LinkedIn's old scopes when **Legacy** is on, and for
`w_organization_social` when **Organization Support** is on. New apps only have
`openid profile email w_member_social`.

Fix: in the credential, switch **Legacy** OFF and **Organization Support** OFF, save,
then Connect again.

If your n8n version hides those switches, set them through n8n's API from the browser
console while logged in to n8n (replace `CREDENTIAL_ID`, found in the credential's URL):

```js
const h = {'browser-id': localStorage.getItem('n8n-browserId') || '', 'content-type': 'application/json'};
const id = 'CREDENTIAL_ID';
const c = (await fetch('/rest/credentials/' + id + '?includeData=true', {headers: h}).then(r => r.json())).data;
await fetch('/rest/credentials/' + id, {method: 'PATCH', headers: h,
  body: JSON.stringify({name: c.name, type: c.type, data: {...c.data, legacy: false, organizationSupport: false}})});
```

Then **paste the Client Secret again** in the credential and save (see the next item),
and click Connect.

## LinkedIn Connect: `invalid_client` / `Client authentication failed`

LinkedIn rejected the Client Secret. Copy it again from the LinkedIn app's **Auth**
tab with the **Copy** button (not by selecting the text), clear the field in n8n, paste,
save, Connect. The Client ID never changes; leave it.

This also happens after editing a credential through the API with the secret hidden,
as in the fix above, so always re-paste the secret after such an edit.

## `Unable to sign without access token`

The LinkedIn credential is saved but was never connected, or the 60-day token
expired. Open the credential → **Connect** → **Allow**. Then tap **Approve & Post** on
the draft again (failed posts keep their buttons).

## The Connect popup doesn't open ("Sign-in window was blocked")

Allow pop-ups for your n8n domain in your browser, then click Connect yourself.

---

## `/people` or `/find`: `Header name must be a valid HTTP token ["..."]`

The Serper credential's **Name** field must be exactly `X-API-KEY` (no spaces). The
key goes in **Value**.

## `/people` or `/find`: `Query pattern not allowed for free accounts`

Serper's free plan blocks `site:` searches and long OR queries. The current workflow
searches one role + one place (or one keyword) at a time and filters LinkedIn links
afterwards. If you see this, you are on an old version of the workflow: re-import.

## `/find` says "No fresh posts found"

Each run tries the next keyword from your setup form. Send `/find` again, or add more
keywords. Scheduled runs that find nothing stay silent.

## `/people` finds big-company CEOs

Each run rotates through your roles and places. Put the roles you can actually sell to
first in **Who you want as clients** (for example `agency owner, small business owner,
operations manager`), and skip people at companies too big to hire a freelancer.

---

## Telegram: `Bad Request: can't parse entities`

Telegram was reading a link's underscore as Markdown. The current workflow sends in HTML
mode with escaped text. If you see this, re-import the latest workflow.

## A hashtag lost its `#`

Fixed in the current version (only `# ` headings followed by a space are removed).
Re-import if you see it.

---

## The plan uses a repo or topic I said to avoid

Put the repo's **exact name** in **Never write about**. Repos named there are removed
before the AI sees the list, and any plan day that still mentions one is rewritten to a
general tip.

## I asked for 7 posts a week but some days say "engage only"

Set **Posts per week** to `7` in the setup form and send `/plan` again. With 7, every
day is forced to a post day.

## A draft states something that isn't true

Don't approve it. Tap **Rewrite**, or reply to the draft with your corrected text to
get Approve buttons for your version. Add the real facts to **Real results you can
mention** so the next drafts use them.
