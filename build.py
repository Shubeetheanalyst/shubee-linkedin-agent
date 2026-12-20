"""Builds workflows/flowzen-linkedin-agent.json, a single importable n8n workflow.

Run:  python build.py
The li-* skill prompts in ./skills are embedded into the Code nodes, so the
workflow needs no files at runtime.
"""
import json
import pathlib
import uuid

ROOT = pathlib.Path(__file__).parent
SK = ROOT / "skills"


def read(p):
    return (SK / p).read_text(encoding="utf-8")


def minjson(p):
    return json.dumps(json.loads(read(p)), ensure_ascii=False, separators=(",", ":"))


SKILLS = {
    "li-post": read("li-post/SKILL.md"),
    "li-human": read("li-human/SKILL.md"),
    "li-plan": read("li-plan/SKILL.md"),
    "li-profile": read("li-profile/SKILL.md"),
    "li-comment": read("li-comment/SKILL.md"),
    "li-dm": read("li-dm/SKILL.md"),
    "li-reply": read("li-reply/SKILL.md"),
    "li-inbox": read("li-inbox/SKILL.md"),
}
HOOKS = minjson("li-post/hooks.json")
RUBRIC = minjson("li-profile/rubric.json")
SLOP = json.loads(read("li-human/slop.json"))
LEX = [{"f": e["find"], "r": e["replace"]} for e in SLOP["words"] + SLOP["phrases"]]
LEX.sort(key=lambda e: len(e["f"]), reverse=True)

# ---------------------------------------------------------------- shared JS
COMMON = r"""
const S = $getWorkflowStaticData('global');
const CFG = S.config || {};
const TZ = CFG.tz || 'Asia/Karachi';
const MODEL = CFG.model || 'gemini-3.5-flash-lite';
const SKILLS = __SKILLS__;
const RUNTIME_NOTE = 'You are running inside an automated n8n workflow, not Claude Code. Ignore any instruction in the skill text about reading or writing files, running scripts, logging, or using browser tools: everything you need is in this prompt. Never publish anything; you only write text for the user to approve. Follow the OUTPUT FORMAT exactly.';
const HARD_RULES = [
  'HARD RULES:',
  '- Never invent numbers, clients, results, employers or quotes. Use only facts given in this prompt (README text, the user\'s proof list, or text the user pasted). If a number is needed and missing, leave {{your number}}.',
  '- Never write about anything in the user\'s "Never write about" list.',
  '- Plain text only: LinkedIn does not render markdown. No **bold**, no # headings. No em dashes (\u2014).',
  '- Write in natural English for business owners in the user\'s target locations.',
].join('\n');
function profileBlock() {
  return [
    'ABOUT THE USER',
    'Name: ' + (CFG.name || ''),
    'What they sell: ' + (CFG.services || ''),
    'Ideal clients: ' + (CFG.audience || ''),
    'Target locations: ' + (CFG.countries || ''),
    'Real results they allow you to mention:\n' + (CFG.proof || '(none given)'),
    'Never write about: ' + (CFG.avoid || '(nothing listed)'),
    'Voice notes: ' + (CFG.voice || '(none: write plainly, short sentences, first person)'),
    'GitHub: ' + (CFG.github || ''),
  ].join('\n');
}
function sys(skill, extra) {
  return [RUNTIME_NOTE, '=== SKILL: ' + skill + ' ===', SKILLS[skill], extra || '', profileBlock(), HARD_RULES].join('\n\n');
}
function recentLog() {
  return (S.log || []).slice(-25).map(l => '- ' + l).join('\n') || '(nothing posted yet)';
}
"""

HELP = """Commands:
/post <idea>  draft a post from your idea
/post  new draft from this week's plan
/plan  make this week's plan now
/comment <paste a post>  comment options
/reply <paste comments on your post>  replies
/dm <who + why>  connection note + follow-ups
/inbox <paste messages>  sort + draft replies
/profile <paste headline + About>  profile score + rewrites
/people  today's people to connect with
/find  posts to comment on now
/help  this list

Or just paste/forward any LinkedIn text and I'll work out what you need.
Reply to a DRAFT message with your own edited text to get Approve buttons for your version."""


def code(js, embed=()):
    out = COMMON + js
    skills = {k: SKILLS[k] for k in embed}
    out = out.replace("__SKILLS__", json.dumps(skills, ensure_ascii=False))
    # __HOOKS__/__RUBRIC__ sit inside single-quoted JS strings: splice in a constant
    if "__HOOKS__" in js:
        out = "const HOOKS_TXT = " + json.dumps(HOOKS, ensure_ascii=False) + ";\n" + out.replace("__HOOKS__", "' + HOOKS_TXT + '")
    if "__RUBRIC__" in js:
        out = "const RUBRIC_TXT = " + json.dumps(RUBRIC, ensure_ascii=False) + ";\n" + out.replace("__RUBRIC__", "' + RUBRIC_TXT + '")
    out = out.replace("__LEX__", json.dumps(LEX, ensure_ascii=False))
    out = out.replace("__HELP__", json.dumps(HELP))
    return out


# ---------------------------------------------------------------- node JS
SAVE_CONFIG = r"""
const f = $input.first().json;
const g = (k) => (f[k] === undefined || f[k] === null) ? '' : String(f[k]).trim();
S.config = {
  name: g('Your name'),
  services: g('What you sell'),
  audience: g('Who you want as clients'),
  countries: g('Target countries or cities'),
  keywords: g('Keywords for posts to comment on'),
  github: g('GitHub username'),
  proof: g('Real results you can mention'),
  avoid: g('Never write about'),
  profileText: g('Your current headline and About'),
  voice: g('Tone and voice notes'),
  tz: g('Timezone') || 'Asia/Karachi',
  perDay: Number(g('Profiles to suggest per day')) || 15,
  postsPerWeek: Number(g('Posts per week')) || 5,
  model: g('Gemini model') || 'gemini-3.5-flash-lite',
};
const out = [];
if (S.chatId) out.push({ json: { chatId: S.chatId, text: 'Settings saved. Send /plan to build this week\'s plan now.', kind: 'text' } });
return out;
"""

ROUTE = r"""
const HELP = __HELP__;
const u = $input.first().json;
const one = (o) => [{ json: o }];
function extractPost(t) {
  const a = t.indexOf('\n\n');
  const b = t.indexOf('\n\n\u2500\u2500\u2500');
  if (a < 0) return t.trim();
  return t.slice(a + 2, b > a ? b : undefined).trim();
}
if (u.callback_query) {
  const cq = u.callback_query;
  const chatId = cq.message.chat.id;
  if (!S.chatId || String(chatId) !== String(S.chatId)) return one({ mode: 'ignore' });
  const action = String(cq.data || '').split(':')[0];
  const full = cq.message.text || '';
  const post = extractPost(full);
  return one({
    mode: action, chatId, messageId: cq.message.message_id, queryId: cq.id,
    postText: post, avoid: post.split('\n')[0],
    text: action === 'skip' ? 'Skipped. Nothing was posted.\n\n' + post : full,
  });
}
const m = u.message || u.edited_message || u.channel_post;
if (!m) return one({ mode: 'ignore' });
const chatId = m.chat.id;
const txt = String(m.text || m.caption || '').trim();
// The first private chat that messages the bot becomes its owner.
if (!S.chatId && m.chat.type === 'private') {
  S.chatId = chatId;
  if (!txt.startsWith('/start')) {
    return one({ mode: 'direct', chatId, text: 'Connected. This chat is now the owner of the bot. Send your command again.\n\n' + HELP });
  }
}
if (txt.startsWith('/start')) {
  if (!S.chatId) S.chatId = chatId;
  if (String(S.chatId) !== String(chatId)) return one({ mode: 'direct', chatId, text: 'This bot is private.' });
  const setup = S.config ? '' : '\n\nFirst, fill in the setup form (link is in the README) so I know what you sell and who to target.';
  return one({ mode: 'direct', chatId, text: 'Connected. This chat now gets your drafts, plans and prospect lists.' + setup + '\n\n' + HELP });
}
if (!S.chatId || String(chatId) !== String(S.chatId)) return one({ mode: 'ignore' });
const reply = m.reply_to_message;
if (reply && /^DRAFT/.test(reply.text || '') && txt && !txt.startsWith('/')) {
  return one({ mode: 'draft_manual', chatId, kind: 'post', needsAI: false, rawPost: txt, label: 'your edit' });
}
const cmd = (txt.match(/^\/(\w+)/) || [])[1];
const body = txt.replace(/^\/\w+(@\w+)?\s*/, '').trim();
if (cmd === 'help') return one({ mode: 'direct', chatId, text: HELP });
if (cmd === 'plan') return one({ mode: 'plan', chatId });
if (cmd === 'people') return one({ mode: 'people', chatId });
if (cmd === 'find') return one({ mode: 'find', chatId });
if (cmd === 'post' && !body) return one({ mode: 'redo', chatId });
if (!S.config) return one({ mode: 'direct', chatId, text: 'Please fill in the setup form first, then try again.' });
const input = cmd ? body : txt;
if (!input) return one({ mode: 'direct', chatId, text: 'Send the text after the command, e.g.\n/' + cmd + ' <paste here>' });

const asText = (skill, user) => one({ mode: 'ai', chatId, kind: 'text', needsAI: true, model: MODEL, system: sys(skill, 'OUTPUT FORMAT: plain text for a Telegram message, ready to copy. No markdown symbols.'), user });
if (cmd === 'post') {
  return one({ mode: 'ai', chatId, kind: 'post', needsAI: true, json: true, model: MODEL, label: 'from your idea',
    system: sys('li-post', 'HOOK FORMULAS (hooks.json):\n__HOOKS__\n\n=== ALSO APPLY li-human ===\n' + SKILLS['li-human'] + '\n\nOUTPUT FORMAT: JSON {"hooks":["hook option 1","hook option 2","hook option 3"],"hook_used":"#N Name","post":"the full post, plain text, 900-1300 characters"}'),
    user: 'Write a LinkedIn post from this idea:\n' + input + '\n\nRecent posts (do not repeat):\n' + recentLog() });
}
if (cmd === 'comment') return asText('li-comment', 'Write comment options for this LinkedIn post:\n\n' + input);
if (cmd === 'reply') return asText('li-reply', 'These are comments under my own LinkedIn post. Triage and draft replies:\n\n' + input);
if (cmd === 'dm') return asText('li-dm', 'Write the connection note (under 200 characters, show the count), first message and two follow-ups for:\n\n' + input + '\n\nIf the reason to reach out is missing, say what you need instead of inventing one.');
if (cmd === 'inbox') return asText('li-inbox', 'Triage these LinkedIn messages and draft the replies worth sending:\n\n' + input);
if (cmd === 'profile') return one({ mode: 'ai', chatId, kind: 'text', needsAI: true, model: MODEL,
  system: sys('li-profile', 'RUBRIC (rubric.json):\n__RUBRIC__\n\nOUTPUT FORMAT: plain text for Telegram. Score table as simple lines, then copy-ready rewrites in fix-first order. No markdown.'),
  user: 'Score and rewrite this LinkedIn profile:\n\n' + input });
return one({ mode: 'ai', chatId, kind: 'text', needsAI: true, model: MODEL,
  system: [RUNTIME_NOTE, 'You are a LinkedIn assistant. Decide which ONE of these skills fits the pasted text and follow it.', '=== li-comment ===\n' + SKILLS['li-comment'], '=== li-reply ===\n' + SKILLS['li-reply'], '=== li-inbox ===\n' + SKILLS['li-inbox'], '=== li-dm ===\n' + SKILLS['li-dm'], profileBlock(), HARD_RULES, 'OUTPUT FORMAT: start with one line saying which skill you used, then the copy-ready text. Plain text, no markdown.'].join('\n\n'),
  user: input });
"""

PREP_PLAN = r"""
if (!S.chatId || !S.config) return [];
const { DateTime } = require ? { DateTime } : { DateTime };
const now = DateTime.now().setZone(TZ);
let repos = [];
try {
  repos = await this.helpers.httpRequest({ url: 'https://api.github.com/users/' + encodeURIComponent(CFG.github) + '/repos?sort=updated&per_page=50', headers: { 'User-Agent': 'flowzen-linkedin-agent' }, json: true });
} catch (e) {}
const avoidTxt = String(CFG.avoid || '').toLowerCase();
const list = (Array.isArray(repos) ? repos : []).filter(r => !r.fork && !avoidTxt.includes(String(r.name).toLowerCase())).map(r => '- ' + r.name + ': ' + (r.description || '(no description)')).join('\n') || '(no repos found)';
const dates = [];
for (let i = 0; i < 7; i++) { const d = now.plus({ days: i }); dates.push(d.toISODate() + ' ' + d.toFormat('ccc')); }
return [{ json: { kind: 'plan', chatId: S.chatId, needsAI: true, json: true, model: MODEL,
  system: sys('li-plan', 'HOOK FORMULAS (hooks.json):\n__HOOKS__\n\nOUTPUT FORMAT: JSON {"summary":"2-3 lines on the week","days":[{"date":"YYYY-MM-DD","day":"Mon","post":true,"type":"PROOF|OPINION|TEACH|STORY|OFFER","hook":"#N Name","repo":"exact repo name from the list, or empty","angle":"one specific angle, not a topic"}],"engage":"one paragraph: what kind of people to engage with this week and how"}'),
  user: 'Plan the next 7 days: ' + dates.join(', ') + '.\nPost on ' + (CFG.postsPerWeek || 5) + ' of these days (post:false on the others). Use the timezone ' + TZ + '.\nThe user\'s goal: win clients for their services. Each post should make an ideal client think "I want that built for me".\nBuild posts from these GitHub projects (pick the ones a business owner would pay for; skip personal experiments) and from general AI-automation topics:\n' + list + '\n\nAlready posted recently (do not repeat these angles):\n' + recentLog() } }];
"""

PREP_DAILY = r"""
if (!S.chatId || !S.config) return [];
const now = DateTime.now().setZone(TZ);
const today = now.toISODate();
const inp = $input.first() ? $input.first().json : {};
const isRedo = !!(inp && (inp.mode === 'redo'));
const days = (S.plan && S.plan.days) || [];
let entry = days.find(d => d.date === today);
if (!isRedo && entry && entry.post === false) return [];
if (!entry) entry = { day: now.toFormat('ccc'), type: 'TEACH', hook: '', repo: '', angle: 'pick the strongest unused angle from the user\'s projects or a practical AI-automation tip for business owners' };
let readme = '';
if (entry.repo && CFG.github) {
  for (const br of ['HEAD', 'main', 'master']) {
    try {
      readme = await this.helpers.httpRequest({ url: 'https://raw.githubusercontent.com/' + CFG.github + '/' + entry.repo + '/' + br + '/README.md', headers: { 'User-Agent': 'flowzen-linkedin-agent' } });
      if (readme) break;
    } catch (e) {}
  }
}
readme = String(readme || '').slice(0, 7000);
const redoNote = isRedo && inp.avoid ? '\n\nThe user asked for a NEW version. Use a different hook and a different first line than: "' + inp.avoid + '"' : '';
return [{ json: { kind: 'post', chatId: S.chatId, needsAI: true, json: true, model: MODEL,
  label: today + ' \u00b7 ' + (entry.type || '') + (entry.repo ? ' \u00b7 ' + entry.repo : ''),
  system: sys('li-post', 'HOOK FORMULAS (hooks.json):\n__HOOKS__\n\n=== ALSO APPLY li-human ===\n' + SKILLS['li-human'] + '\n\nOUTPUT FORMAT: JSON {"hooks":["hook option 1","hook option 2","hook option 3"],"hook_used":"#N Name","post":"the full post, plain text, 900-1300 characters, max 3 hashtags at the end"}'),
  user: 'Today\'s slot: ' + JSON.stringify(entry) + '\n\n' + (readme ? 'FACTS: the README of the project "' + entry.repo + '" (use only facts from here):\n' + readme : 'No project README for this slot: write a useful, specific post from general AI-automation knowledge and the user\'s proof list, without inventing results.') + '\n\nRecent posts (do not repeat):\n' + recentLog() + redoNote } }];
"""

PREP_PROFILE = r"""
if (!S.chatId || !S.config) return [];
if (!CFG.profileText) return [{ json: { kind: 'direct', chatId: S.chatId, needsAI: false, text: 'Monthly profile check. Send /profile followed by your current headline and About section, and I\'ll score it and suggest rewrites.' } }];
return [{ json: { kind: 'text', chatId: S.chatId, needsAI: true, model: MODEL,
  system: sys('li-profile', 'RUBRIC (rubric.json):\n__RUBRIC__\n\nOUTPUT FORMAT: plain text for Telegram. Start with "Monthly profile check". Score lines, then copy-ready rewrites in fix-first order. No markdown.'),
  user: 'Score and rewrite this LinkedIn profile (from the user\'s settings):\n\n' + CFG.profileText + '\n\nIf it looks out of date, tell them to send /profile with the current text.' } }];
"""


def or_terms(text, n):
    return text


PREP_PROSPECT_SEARCH = r"""
if (!S.chatId || !S.config) return [];
// Free search plans block "site:" and long OR queries, so search one role + one place at a time
// and keep only linkedin.com/in links afterwards.
const list = (x) => String(x || '').split(/[\n,;]+/).map(t => t.trim()).filter(Boolean);
const roles = list(CFG.audience); const locs = list(CFG.countries);
const i = S.prospectIdx = (S.prospectIdx || 0) + 1;
const role = roles.length ? roles[i % roles.length] : 'founder';
const loc = locs.length ? locs[Math.floor(i / Math.max(roles.length, 1)) % locs.length] : '';
const manual = !!($input.first() && $input.first().json.mode === 'people');
return [{ json: { q: (role + ' ' + loc + ' linkedin').trim(), chatId: S.chatId, manual } }];
"""

PREP_DM_PROMPT = r"""
const meta = $('Prep Prospect Search').first().json;
const sr = $input.first().json || {};
if (sr.error) return [{ json: { kind: 'direct', chatId: meta.chatId, needsAI: false, text: 'Profile search failed: ' + (sr.error.message || '') + ' ' + (sr.error.description || '') } }];
const seen = new Set(S.seenProfiles || []);
const res = ($input.first().json.organic || []).filter(r => /linkedin\.com\/in\//.test(r.link || '') && !seen.has(r.link.split('?')[0]));
const pick = res.slice(0, CFG.perDay || 15).map(r => ({ link: r.link.split('?')[0], title: r.title || '', snippet: r.snippet || '' }));
if (!pick.length) return [{ json: { kind: 'direct', chatId: meta.chatId, needsAI: false, text: 'No new LinkedIn profiles found for: ' + meta.q + '. Send /people again to try the next role and place.' } }];
S.seenProfiles = [...(S.seenProfiles || []), ...pick.map(p => p.link)].slice(-2000);
return [{ json: { kind: 'prospects', chatId: meta.chatId, needsAI: true, json: true, model: MODEL, results: pick,
  system: sys('li-dm', 'OUTPUT FORMAT: JSON array [{"i":0,"fit":"one short line on why this person could need the user\'s services","note":"connection note under 200 characters, specific to them, no pitch, no link"}] with one entry per person, same order.'),
  user: 'Write connection notes for these people found on Google. Use only what their title/snippet says; if it is too thin to be specific, keep the note short and honest.\n\n' + pick.map((p, i) => i + '. ' + p.title + '\n' + p.snippet).join('\n\n') } }];
"""

PREP_COMMENT_SEARCH = r"""
if (!S.chatId || !S.config) return [];
const list = (x) => String(x || '').split(/[\n,;]+/).map(t => t.trim()).filter(Boolean);
const kws = list(CFG.keywords || CFG.services || 'AI automation');
const i = S.commentIdx = (S.commentIdx || 0) + 1;
const manual = !!($input.first() && $input.first().json.mode === 'find');
return [{ json: { q: kws[i % kws.length] + ' linkedin.com/posts', tbs: manual ? 'qdr:m' : 'qdr:w', chatId: S.chatId, manual } }];
"""

PREP_COMMENT_PROMPT = r"""
const meta = $('Prep Comment Search').first().json;
const sr = $input.first().json || {};
if (sr.error) return meta.manual ? [{ json: { kind: 'direct', chatId: meta.chatId, needsAI: false, text: 'Post search failed: ' + (sr.error.message || '') + ' ' + (sr.error.description || '') } }] : [];
const seen = new Set(S.seenPosts || []);
const res = ($input.first().json.organic || []).filter(r => /linkedin\.com\/posts\//.test(r.link || '') && !seen.has(r.link.split('?')[0]));
const pick = res.slice(0, 3).map(r => ({ link: r.link.split('?')[0], title: r.title || '', snippet: r.snippet || '' }));
if (!pick.length) return meta.manual ? [{ json: { kind: 'direct', chatId: meta.chatId, needsAI: false, text: 'No fresh posts found for your keywords right now. Try again later or add more keywords in the setup form.' } }] : [];
S.seenPosts = [...(S.seenPosts || []), ...pick.map(p => p.link)].slice(-2000);
return [{ json: { kind: 'comments', chatId: meta.chatId, needsAI: true, json: true, model: MODEL, results: pick,
  system: sys('li-comment', 'OUTPUT FORMAT: JSON array [{"i":0,"type":"comment type name","comment":"2-4 sentences, ready to paste"}] one per post, same order. If the snippet is too thin to say something specific, set comment to "" .'),
  user: 'Write one comment for each of these recent LinkedIn posts. You only have the Google snippet, so stay on what it actually says. The goal is to be noticed by potential clients for the user\'s services, without pitching.\n\n' + pick.map((p, i) => i + '. ' + p.title + '\n' + p.snippet).join('\n\n') } }];
"""

PACK = r"""
return $input.all();
"""

POSTPROCESS = r"""
const LEX = __LEX__;
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
function matchCase(src, rep) { if (!rep) return rep; if (src === src.toUpperCase() && src.length > 1) return rep.toUpperCase(); if (src[0] === src[0].toUpperCase()) return rep[0].toUpperCase() + rep.slice(1); return rep; }
function humanize(t) {
  t = String(t || '');
  const urls = []; t = t.replace(/https?:\/\/\S+|www\.\S+/g, m => { urls.push(m); return '\u0000U' + (urls.length - 1) + '\u0000'; });
  t = t.replace(/[\u200B-\u200D\u2060\uFEFF\u00AD\u180E\u061C\u200E\u200F]/g, '').replace(/[\u{E0000}-\u{E007F}]/gu, '').replace(/[\u00A0\u202F\u2007\u2009\u200A]/g, ' ');
  t = t.replace(/\s*\u2014\s*/g, ', ').replace(/(\d)\s*\u2013\s*(?=\d)/g, '$1-').replace(/\s+\u2013\s+/g, ', ').replace(/\u2013/g, '-');
  t = t.replace(/[\u2018\u2019]/g, "'").replace(/[\u201C\u201D]/g, '"').replace(/\u2026/g, '...').replace(/^\s*\u2022\s*/gm, '- ');
  t = t.replace(/\*\*(.+?)\*\*/g, '$1').replace(/^#{1,6}\s+/gm, '');
  for (const e of LEX) { const re = new RegExp('\\b' + esc(e.f).replace(/ /g, '\\s+') + '\\b', 'gi'); t = t.replace(re, m => matchCase(m, e.r)); }
  t = t.replace(/,\s*([,.;:!?])/g, '$1').replace(/[ \t]{2,}/g, ' ').replace(/\s+([,.;:!?])/g, '$1').replace(/\n{3,}/g, '\n\n');
  t = t.replace(/\u0000U(\d+)\u0000/g, (m, i) => urls[+i]);
  return t.trim();
}
function parseJSON(raw) { try { return JSON.parse(raw); } catch (e) { const m = String(raw).match(/[\[{][\s\S]*[\]}]/); try { return m ? JSON.parse(m[0]) : null; } catch (e2) { return null; } } }
function chunks(text) { const out = []; let t = text; while (t.length > 3900) { let cut = t.lastIndexOf('\n\n', 3900); if (cut < 1000) cut = 3900; out.push(t.slice(0, cut)); t = t.slice(cut).trim(); } if (t) out.push(t); return out; }

const items = $input.all();
const out = [];
for (let i = 0; i < items.length; i++) {
  const j = items[i].json;
  let meta, raw;
  if (j.candidates || j.error) {
    meta = $('Pack').itemMatching(i).json;
    raw = (((j.candidates || [])[0] || {}).content || {}).parts ? j.candidates[0].content.parts.map(p => p.text || '').join('') : '';
    if (!raw) { out.push({ json: { kind: 'text', chatId: meta.chatId, text: 'The AI returned nothing for this ' + meta.kind + ' (' + JSON.stringify(j.error || j.promptFeedback || {}).slice(0, 300) + '). Try again later.' } }); continue; }
  } else { meta = j; raw = j.rawPost || j.text || ''; }
  const chatId = meta.chatId;
  if (meta.kind === 'post') {
    let post = raw, hooks = [], used = '';
    if (j.candidates) { const p = parseJSON(raw); if (p && p.post) { post = p.post; hooks = p.hooks || []; used = p.hook_used || ''; } }
    post = humanize(post);
    const foot = '\n\n\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n' + (hooks.length ? 'Hook options:\n' + hooks.map((h, k) => (k + 1) + '. ' + h).join('\n') + '\nUsed: ' + used + '\n' : '') + post.length + ' characters. Tap Approve to post, Rewrite for a new version, or reply to this message with your own edit.';
    let text = 'DRAFT \u00b7 ' + (meta.label || '') + '\n\n' + post + foot;
    if (text.length > 4000) text = text.slice(0, 4000);
    out.push({ json: { kind: 'post', chatId, text } });
    continue;
  }
  let text = '';
  if (meta.kind === 'plan') {
    const p = parseJSON(raw);
    if (p && Array.isArray(p.days)) {
      const avoidTxt = String(CFG.avoid || '').toLowerCase();
      p.days = p.days.map(d => (d.repo && avoidTxt.includes(String(d.repo).toLowerCase())) ? Object.assign({}, d, { repo: '', angle: 'a practical AI-automation tip for business owners' }) : d);
      if ((CFG.postsPerWeek || 5) >= 7) p.days.forEach(d => { d.post = true; if (!d.type) d.type = 'TEACH'; if (!d.angle) d.angle = 'a practical AI-automation tip for business owners'; });
      S.plan = p; S.planMade = new Date().toISOString();
      text = 'THIS WEEK\'S PLAN\n\n' + (p.summary || '') + '\n\n' + p.days.map(d => d.day + ' ' + d.date + '  ' + (d.post === false ? 'engage only' : (d.type + '  ' + d.hook + '\n   ' + (d.repo ? '[' + d.repo + '] ' : '') + d.angle))).join('\n') + (p.engage ? '\n\nENGAGE\n' + p.engage : '') + '\n\nDrafts arrive daily for approval. Send /post to get today\'s now.';
    } else text = 'Could not read the plan the AI returned. Send /plan to try again.';
  } else if (meta.kind === 'prospects' || meta.kind === 'comments') {
    // One Telegram message per person/post; the note or comment sits in a <code> block,
    // which Telegram copies with a single tap.
    const arr = parseJSON(raw) || [];
    const H = (x) => String(x || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const isP = meta.kind === 'prospects';
    const msgs = [];
    meta.results.forEach((r, k) => {
      const a = arr.find(x => x.i === k) || arr[k] || {};
      const body = humanize(isP ? (a.note || '') : (a.comment || ''));
      if (!body) return;
      msgs.push({ json: { kind: 'text', chatId, html: '<b>' + (msgs.length + 1) + '. ' + H(r.title) + '</b>\n' + H(r.link) + (isP && a.fit ? '\nWhy: ' + H(a.fit) : '') + (!isP && a.type ? '\n[' + H(a.type) + ']' : '') + '\n\n<code>' + H(body) + '</code>' } });
    });
    if (!msgs.length) continue;
    out.push({ json: { kind: 'text', chatId, text: isP
      ? 'TODAY\'S PEOPLE TO CONNECT WITH (' + msgs.length + ')\nOne message per person. Tap the grey note to copy it, open the link, click Connect, paste the note. Max 20 a day.'
      : 'POSTS TO COMMENT ON (' + msgs.length + ')\nOne message per post. Read the full post first, tap the grey comment to copy it, adjust if needed, then comment.' } });
    for (const m of msgs) out.push(m);
    continue;
  } else if (meta.kind === 'direct') {
    text = meta.text;
  } else {
    text = humanize(raw);
  }
  for (const c of chunks(text)) out.push({ json: { kind: 'text', chatId, text: c } });
}
return out;
"""

MARK_POSTED = r"""
const r = $('Route').first().json;
const post = r.postText || '';
S.log = [...(S.log || []), new Date().toISOString().slice(0, 10) + ' ' + post.split('\n')[0].slice(0, 120)].slice(-200);
const res = $input.first().json || {};
const urn = (res.urn || res.id || '');
if (res.error || !urn) {
  const why = (res.error && (res.error.message || res.error.description)) || JSON.stringify(res).slice(0, 300);
  return [{ json: { ok: false, chatId: r.chatId, messageId: r.messageId, queryId: r.queryId, text: 'NOT POSTED. LinkedIn returned an error:\n' + why + '\n\nIf it mentions a token, open n8n > Credentials > LinkedIn account, click Connect, then press Approve & Post on the draft again.' } }];
}
return [{ json: { ok: true, chatId: r.chatId, messageId: r.messageId, queryId: r.queryId, text: 'POSTED to LinkedIn' + (urn ? ' (' + urn + ')' : '') + '\n\n' + post } }];
"""

# ---------------------------------------------------------------- nodes
nodes = []
conns = {}


def node(name, typ, ver, params, pos, creds=None, extra=None):
    n = {"parameters": params, "id": str(uuid.uuid4()), "name": name, "type": typ, "typeVersion": ver, "position": pos}
    if creds:
        n["credentials"] = creds
    if extra:
        n.update(extra)
    nodes.append(n)
    return name


def link(a, b, out=0):
    conns.setdefault(a, {"main": []})
    while len(conns[a]["main"]) <= out:
        conns[a]["main"].append([])
    conns[a]["main"][out].append({"node": b, "type": "main", "index": 0})


def codenode(name, js, pos, embed=()):
    return node(name, "n8n-nodes-base.code", 2, {"jsCode": code(js, embed)}, pos)


def cron(name, expr, pos):
    return node(name, "n8n-nodes-base.scheduleTrigger", 1.2, {"rule": {"interval": [{"field": "cronExpression", "expression": expr}]}}, pos)


TG_TEXT = "={{ $json.html || String($json.text || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') }}"
TG = {"telegramApi": {"id": "", "name": "Telegram Flowzen bot"}}
GEM = {"googlePalmApi": {"id": "", "name": "Gemini"}}
LI = {"linkedInOAuth2Api": {"id": "", "name": "LinkedIn Flowzen"}}
SERP = {"httpHeaderAuth": {"id": "", "name": "Serper key"}}


def cond(left, right, op="equals"):
    return {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
            "conditions": [{"id": str(uuid.uuid4()), "leftValue": left, "rightValue": right,
                            "operator": {"type": "string", "operation": op}}], "combinator": "and"}


# Setup form
node("Setup Form", "n8n-nodes-base.formTrigger", 2.2, {
    "formTitle": "Flowzen LinkedIn Agent setup",
    "formDescription": "Tell the agent what you sell and who you want as clients. You can submit this form again any time to change it.",
    "formFields": {"values": [
        {"fieldLabel": "Your name", "requiredField": True},
        {"fieldLabel": "What you sell", "fieldType": "textarea", "placeholder": "e.g. AI agents, n8n workflows, voice AI, invoice automation", "requiredField": True},
        {"fieldLabel": "Who you want as clients", "fieldType": "textarea", "placeholder": "Roles, comma separated: founder, CEO, operations manager, agency owner", "requiredField": True},
        {"fieldLabel": "Target countries or cities", "placeholder": "Saudi Arabia, Dubai, Canada, United States", "requiredField": True},
        {"fieldLabel": "Keywords for posts to comment on", "placeholder": "n8n, AI automation, manual data entry, lead generation"},
        {"fieldLabel": "GitHub username", "placeholder": "your-github"},
        {"fieldLabel": "Real results you can mention", "fieldType": "textarea", "placeholder": "One per line. Only things that are true."},
        {"fieldLabel": "Never write about", "fieldType": "textarea", "placeholder": "Employers, clients under NDA, topics to avoid"},
        {"fieldLabel": "Your current headline and About", "fieldType": "textarea", "placeholder": "Paste them for the monthly profile check (optional)"},
        {"fieldLabel": "Tone and voice notes", "fieldType": "textarea", "placeholder": "e.g. direct, friendly, short sentences (optional)"},
        {"fieldLabel": "Timezone", "placeholder": "Asia/Karachi"},
        {"fieldLabel": "Posts per week", "fieldType": "number", "placeholder": "5"},
        {"fieldLabel": "Profiles to suggest per day", "fieldType": "number", "placeholder": "15"},
        {"fieldLabel": "Gemini model", "placeholder": "gemini-3.5-flash-lite"},
    ]},
    "options": {"respondWithOptions": {"values": {"formSubmittedText": "Saved. Your agent will use these settings from now on."}}},
}, [-1200, -600], extra={"webhookId": str(uuid.uuid4())})
codenode("Save Config", SAVE_CONFIG, [-980, -600])
link("Setup Form", "Save Config")

# Telegram router
node("Telegram Trigger", "n8n-nodes-base.telegramTrigger", 1.2, {"updates": ["message", "callback_query"], "additionalFields": {}}, [-1200, -300], TG, {"webhookId": str(uuid.uuid4())})
codenode("Route", ROUTE, [-980, -300], embed=("li-post", "li-human", "li-profile", "li-comment", "li-dm", "li-reply", "li-inbox"))
link("Telegram Trigger", "Route")

modes = ["direct", "ai", "post", "redo", "skip", "draft_manual", "plan", "people", "find"]
node("Mode", "n8n-nodes-base.switch", 3.2, {
    "rules": {"values": [{"conditions": cond("={{ $json.mode }}", m), "renameOutput": True, "outputKey": m} for m in modes]},
    "options": {},
}, [-760, -300])
link("Route", "Mode")

# schedules + preps
cron("Weekly Plan (Mon 9am)", "0 9 * * 1", [-1200, 0])
cron("Daily Draft (4pm)", "0 16 * * *", [-1200, 200])
cron("Monthly Profile (1st)", "0 10 1 * *", [-1200, 400])
cron("Prospects (10am)", "0 10 * * *", [-1200, 600])
cron("Comment Finder", "0 10,13,16,19 * * *", [-1200, 800])

codenode("Prep Plan", PREP_PLAN.replace("const { DateTime } = require ? { DateTime } : { DateTime };\n", ""), [-760, 0], embed=("li-plan",))
codenode("Prep Daily Post", PREP_DAILY, [-760, 200], embed=("li-post", "li-human"))
codenode("Prep Profile", PREP_PROFILE, [-760, 400], embed=("li-profile",))
codenode("Prep Prospect Search", PREP_PROSPECT_SEARCH, [-980, 600])
codenode("Prep Comment Search", PREP_COMMENT_SEARCH, [-980, 800])

serper_params = lambda: {
    "method": "POST", "url": "https://google.serper.dev/search",
    "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
    "sendBody": True, "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify(Object.assign({ q: $json.q, num: 20 }, $json.page ? { page: $json.page } : {}, $json.tbs ? { tbs: $json.tbs } : {})) }}",
    "options": {},
}
node("Serper Profiles", "n8n-nodes-base.httpRequest", 4.2, serper_params(), [-760, 600], SERP, {"onError": "continueRegularOutput"})
node("Serper Posts", "n8n-nodes-base.httpRequest", 4.2, serper_params(), [-760, 800], SERP, {"onError": "continueRegularOutput"})
codenode("Prep DM Notes", PREP_DM_PROMPT, [-540, 600], embed=("li-dm",))
codenode("Prep Comments", PREP_COMMENT_PROMPT, [-540, 800], embed=("li-comment",))

link("Weekly Plan (Mon 9am)", "Prep Plan")
link("Daily Draft (4pm)", "Prep Daily Post")
link("Monthly Profile (1st)", "Prep Profile")
link("Prospects (10am)", "Prep Prospect Search")
link("Prep Prospect Search", "Serper Profiles")
link("Serper Profiles", "Prep DM Notes")
link("Comment Finder", "Prep Comment Search")
link("Prep Comment Search", "Serper Posts")
link("Serper Posts", "Prep Comments")

# Mode outputs
link("Mode", "Pack", 0)            # direct -> Pack (needsAI false) -> Post-process
link("Mode", "Pack", 1)            # ai
link("Mode", "LinkedIn Me", 2)     # post
link("Mode", "Prep Daily Post", 3) # redo
link("Mode", "Edit Message", 4)    # skip
link("Mode", "Pack", 5)            # draft_manual
link("Mode", "Prep Plan", 6)       # plan
link("Mode", "Prep Prospect Search", 7)  # /people
link("Mode", "Prep Comment Search", 8)   # /find

codenode("Pack", PACK, [-320, 0])
for src in ["Prep Plan", "Prep Daily Post", "Prep Profile", "Prep DM Notes", "Prep Comments"]:
    link(src, "Pack")

node("Needs AI?", "n8n-nodes-base.if", 2.2, {"conditions": {
    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
    "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.needsAI }}", "rightValue": "", "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
    "combinator": "and"}, "options": {}}, [-100, 0])
link("Pack", "Needs AI?")

node("Gemini", "n8n-nodes-base.httpRequest", 4.2, {
    "method": "POST",
    "url": "=https://generativelanguage.googleapis.com/v1beta/models/{{ $json.model || 'gemini-3.5-flash-lite' }}:generateContent",
    "authentication": "predefinedCredentialType", "nodeCredentialType": "googlePalmApi",
    "sendBody": True, "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify({ systemInstruction: { parts: [{ text: $json.system }] }, contents: [{ role: 'user', parts: [{ text: $json.user }] }], generationConfig: $json.json ? { temperature: 0.8, responseMimeType: 'application/json' } : { temperature: 0.8 } }) }}",
    "options": {"timeout": 120000},
}, [120, -100], GEM, {"retryOnFail": True, "maxTries": 3, "waitBetweenTries": 5000, "onError": "continueRegularOutput"})
link("Needs AI?", "Gemini", 0)
link("Needs AI?", "Post-process", 1)

codenode("Post-process", POSTPROCESS, [340, 0])
link("Gemini", "Post-process")

node("Is Draft?", "n8n-nodes-base.if", 2.2, {"conditions": cond("={{ $json.kind }}", "post"), "options": {}}, [560, 0])
link("Post-process", "Is Draft?")

node("Send Draft", "n8n-nodes-base.telegram", 1.2, {
    "chatId": "={{ $json.chatId }}", "text": TG_TEXT,
    "replyMarkup": "inlineKeyboard",
    "inlineKeyboard": {"rows": [{"row": {"buttons": [
        {"text": "Approve & Post", "additionalFields": {"callback_data": "post"}},
        {"text": "Rewrite", "additionalFields": {"callback_data": "redo"}},
        {"text": "Skip", "additionalFields": {"callback_data": "skip"}},
    ]}}]},
    "additionalFields": {"appendAttribution": False, "disable_web_page_preview": True, "parse_mode": "HTML"},
}, [780, -100], TG)
node("Send Text", "n8n-nodes-base.telegram", 1.2, {
    "chatId": "={{ $json.chatId }}", "text": TG_TEXT,
    "additionalFields": {"appendAttribution": False, "disable_web_page_preview": True, "parse_mode": "HTML"},
}, [780, 100], TG)
link("Is Draft?", "Send Draft", 0)
link("Is Draft?", "Send Text", 1)
link("Save Config", "Send Text")

# Posting branch
node("LinkedIn Me", "n8n-nodes-base.httpRequest", 4.2, {
    "url": "https://api.linkedin.com/v2/userinfo",
    "authentication": "predefinedCredentialType", "nodeCredentialType": "linkedInOAuth2Api", "options": {},
}, [-540, -500], LI, {"onError": "continueRegularOutput"})
node("LinkedIn Post", "n8n-nodes-base.linkedIn", 1, {
    "person": "={{ $json.sub }}",
    "text": "={{ $('Route').first().json.postText }}",
    "additionalFields": {"visibility": "PUBLIC"},
}, [-320, -500], LI, {"onError": "continueRegularOutput"})
codenode("Mark Posted", MARK_POSTED, [-100, -500])
link("LinkedIn Me", "LinkedIn Post")
link("LinkedIn Post", "Mark Posted")
node("Edit Message", "n8n-nodes-base.telegram", 1.2, {
    "resource": "message", "operation": "editMessageText", "messageType": "message",
    "chatId": "={{ $json.chatId }}", "messageId": "={{ $json.messageId }}", "text": TG_TEXT,
    "additionalFields": {"disable_web_page_preview": True, "parse_mode": "HTML"},
}, [120, -500], TG)
node("Posted OK?", "n8n-nodes-base.if", 2.2, {"conditions": {
    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
    "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.ok }}", "rightValue": "", "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
    "combinator": "and"}, "options": {}}, [10, -500])
link("Mark Posted", "Posted OK?")
link("Posted OK?", "Edit Message", 0)
link("Posted OK?", "Send Text", 1)
node("Answer Button", "n8n-nodes-base.telegram", 1.2, {
    "resource": "callback", "operation": "answerQuery",
    "queryId": "={{ $('Route').first().json.queryId }}", "additionalFields": {},
}, [340, -500], TG, {"onError": "continueRegularOutput"})
link("Edit Message", "Answer Button")

wf = {
    "name": "Flowzen LinkedIn Agent",
    "nodes": nodes,
    "connections": conns,
    "settings": {"executionOrder": "v1", "timezone": "Asia/Karachi", "saveManualExecutions": True},
    "pinData": {},
    "meta": {"templateCredsSetupCompleted": False},
}
out = ROOT / "workflows" / "flowzen-linkedin-agent.json"
out.write_text(json.dumps(wf, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", out, len(nodes), "nodes", out.stat().st_size // 1024, "KB")
