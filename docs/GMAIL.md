# Connecting Gmail (read-only)

The AI reads your inbox to catch verification codes, assessment links, interview invites and rejections. Access is
**read-only by OAuth scope** (`gmail.readonly`): the token cannot send, delete or change anything, even by mistake.
You create your own Google OAuth client, so no third party ever sees your mail. Takes about 10 minutes, once.

## 1. Create a Google Cloud project

1. Go to <https://console.cloud.google.com/> and sign in with the Gmail account you use for job applications.
2. Top bar → project picker → **New project** → name it `jobhunt` → **Create**, then select it.

## 2. Enable the Gmail API

**APIs & Services → Library** → search "Gmail API" → **Enable**.

## 3. Configure the consent screen

**APIs & Services → OAuth consent screen** (or "Google Auth Platform → Branding/Audience"):
- User type: **External** → Create.
- App name `jobhunt`, your email as support and developer contact → Save.
- **Audience / Test users** → **Add users** → your own Gmail address → Save.
- Data access / Scopes: add `https://www.googleapis.com/auth/gmail.readonly` (optional; the script asks for it anyway).

## 4. Create the OAuth client

**APIs & Services → Credentials → Create credentials → OAuth client ID**:
- Application type: **Desktop app**, name `jobhunt` → **Create** → **Download JSON**.
- Save it as `~/.jobhunt-gmail/gcp-oauth.keys.json`:

```bash
mkdir -p ~/.jobhunt-gmail && mv ~/Downloads/client_secret_*.json ~/.jobhunt-gmail/gcp-oauth.keys.json && chmod 600 ~/.jobhunt-gmail/*
```

## 5. Authorize

```bash
python3 -I research/gmail_read.py auth
```

A browser tab opens: pick your account → "Google hasn't verified this app" → **Continue** (it is your own app) → allow
**Read your email**. The token is saved to `~/.jobhunt-gmail/credentials.json` (outside the repo).

Test it:

```bash
python3 -I research/gmail_read.py search "newer_than:2d" 5
```

## 6. Token expiry

While the consent screen is in **Testing** mode, Google expires the token after **7 days**. Then the script fails with
`HTTP Error 400` / `invalid_grant`: just run `python3 -I research/gmail_read.py auth` again.
To avoid weekly re-auth: OAuth consent screen → **Publish app** (to "In production"). For a personal app with a
sensitive scope Google shows the "unverified app" warning but works for you without a review.

## Optional: Gmail as an MCP server (Claude Code)

If you prefer native tools in Claude Code, `@gongrzhe/server-gmail-autoauth-mcp` uses the same kind of OAuth client
(save the JSON as `~/.gmail-mcp/gcp-oauth.keys.json`, run `npx -y @gongrzhe/server-gmail-autoauth-mcp auth`, then
`claude mcp add gmail -- npx -y @gongrzhe/server-gmail-autoauth-mcp`). Note it requests broader scopes (it can send
and modify), so the read-only rule is then enforced only by AGENTS.md; the script above is the safer default.
`gmail_read.py` falls back to `~/.gmail-mcp/` credentials if `~/.jobhunt-gmail/` has none.

## What the AI does with it

Searches only, for example `from:naukri.com newer_than:3d`, `subject:(assessment OR interview) newer_than:7d`,
`from:<company domain>`, verification codes (`from:workday.com newer_than:1h`). It records outcomes in the tracker
(`jobhunt mark interview|rejected|assessment`) and puts tests and links into the Action Needed tab.
