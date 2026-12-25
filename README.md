# Section 14 Desk

A private website with an agent inside. Each user connects their Gmail. Every hour the agent looks for client papers, reads them, and writes the Section 14 set in Hindi (DevLys 010) as a Word file. It never sends email.

**See it:** https://krishna-1812.github.io/section-14/ is a preview with made-up clients. It runs entirely in the visitor's browser, so it can't connect Gmail or read real papers. For that, host the app as described below.

## Try it first (no accounts needed)

You need Docker. This opens a demo with made-up people at http://localhost:8000

```bash
docker build -t section14-desk .
```

```bash
docker run --rm -p 8000:8000 -e DEMO_MODE=1 -e APP_SECRET=demo-only-demo-only-demo-only-demo section14-desk
```

Everyone who opens a demo site shares the same demo desk, and it starts afresh each time the app restarts. Never put real papers in it.

## Going live

### 1. Google

1. Open console.cloud.google.com and make a project.
2. Under APIs & Services, turn on the **Gmail API**.
3. Set up the consent screen (Google Auth Platform). For **Audience**:
   - **Internal**, if every user is in your own Google Workspace. This is the easy way. Google doesn't need to review the app.
   - **External**, for anyone else. While the app is in "Testing", you add each user as a test user (up to 100), and each must connect again every 7 days. If you publish it ("In production") without verification, that 7-day limit goes, but users see a "Google hasn't verified this app" warning and the 100-user limit stays. Google allows that for fewer than 100 people you know personally. To publish, Google asks for a home page and a privacy page on one domain: `privacy.html` is that page, and is served by both this app and the preview website. Google may refuse a github.io address there, and then you need a domain of your own. For a wider audience Google must verify the app, with a yearly security assessment, because it reads Gmail.
4. Under **Data access**, add these scopes: `openid`, `email`, `profile`, `gmail.readonly`, `gmail.compose`.
5. Under **Clients**, make a client of type **Web application**. As the redirect address, give your site address followed by `/auth/callback`, for example `https://section14.example.com/auth/callback`.
6. Copy the client ID and client secret.

Google's screen says the app can "send emails", because Google has no drafts-only permission. This app has no code that sends, and a test fails if any is added.

### 2. Claude

Make an API key at platform.claude.com, and set a monthly spend limit there. The model used (Claude Opus 5.6) needs 30-day data retention at Anthropic. If Claude's safety system declines a paper, the request is tried again on another Claude model.

### 3. Hosting

**Railway (suggested).** It builds the `Dockerfile` by itself. Use the Hobby plan or higher.

1. New project, deploy from this GitHub repository.
2. Add a **volume** to the service and mount it at `/data`. Turn on daily backups in the service's Backups tab.
3. Under **Variables**, add `APP_SECRET` (a random text of 32 or more characters; keep a safe copy).
4. Under **Settings**: region Southeast Asia (Singapore), healthcheck path `/healthz`, one replica, Serverless off. Then deploy.
5. Under **Settings > Networking**, choose **Generate Domain**, then deploy once more so the app learns its address.
6. Open the site. It shows a setup page with what is still missing and the exact redirect address for Google.
7. Add `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ANTHROPIC_API_KEY` and `ALLOWED_EMAILS` under Variables, and deploy.

**Any other host** must run a Dockerfile, stay on all the time (free plans that sleep will miss the hourly check), have a **permanent disk** attached at `/data`, give an https:// address, and have 2 GB of memory. Set the values listed in `.env.example`. Run exactly **one** copy, because the hourly clock lives inside it. Vercel doesn't fit as the app is built: its functions keep no files and stop after a few minutes.

On your own server, copy `.env.example` to `.env`, fill it in, put an HTTPS proxy such as Caddy in front of port 8000, and run:

```bash
docker compose up -d --build
```

**The Connect Gmail button on the preview website** appears once the app has an address: put it in `web/preview/site.json`, such as `{ "app": "https://section14-desk.up.railway.app" }`, then build the preview again (see the end of this page).

### 4. The DevLys font

Put your DevLys 010 `.ttf` file in the `fonts` folder before building. Then the app also checks the page layout in the real font. Without it drafts still work, but the Checks tab tells you to look at every page in Word.

### 5. First use

Sign in, open **Settings**, add your clients' email addresses, confirm that they agree to an AI service reading their papers, and turn on the hourly check.

## Good to know

- **Colours.** Yellow is a fact taken from the papers. Green needs a check. The site and the Word file use the same colours.
- **Someone not on your list** sends papers: nothing is read until you say OK.
- **Your answers win.** Reading the papers again never overwrites what you typed.
- **Another lender:** the agent stops, because the template holds only Cholamandalam's approved details.
- **Limits:** 25 matters a day per user and 300 pages a matter. Change them in the settings.
- **Backups:** back up the `/data` disk and `APP_SECRET`, and keep them apart. Papers, drafts and Gmail access are encrypted with that secret. If it's lost, they can't be opened.
- A lawyer must check every draft before filing.

## For a developer

FastAPI and SQLite in `app/`, React in `web/`, tests in `tests/`. Python 3.12 or 3.13, Node 22, LibreOffice for page checks. Claude only reads the papers and returns facts. Plain code fills the Word template and then checks it (`app/docx_fill.py`, `app/docx_check.py`).

```bash
pip install -r requirements.txt pytest && (cd web && npm ci && npm run build)
```

```bash
python -m pytest -q
```

### The website preview

GitHub Pages serves the `docs` folder. It can't run the agent, so `web/src/preview.ts` follows the app's rules in the browser, starting from answers recorded from the real app. After changing the design, build it again:

```bash
cd web && npm ci && npm run pages
```

After changing the facts, checks, questions or template, start a fresh demo on port 8000, record it again, build, and compare the two:

```bash
python web/preview/record.py http://localhost:8000
```

```bash
cd web && npm run pages && node preview/parity.mjs http://localhost:8000
```

Restart the demo between those two commands, because each one needs a fresh desk.
