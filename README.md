# Namaa

A Django crowdfunding platform that connects Saudi founders who need funding with individual investors. Founders publish a project with its documents, investors top up a wallet and invest, and each investor gets an AI due-diligence brief before deciding.

I built the first version alone as my capstone at the Tuwaiq Academy web development bootcamp (March to April 2025). In December 2026 I came back to it with Claude Code to review it the way a reviewer at a payments company would, fix what I found, and add an AI feature. This README describes the project as it is now and lists what changed.

**Live demo:** https://namaa.158-101-253-235.sslip.io (the companies, founders and figures are fictional, and no real payments are taken).

## What it does

**Founders** sign up, describe the project (sector, funding goal, equity, expected return) and upload a business plan, pitch deck and registration document. An admin approves the project before it is listed.

**Investors** browse approved projects, read the AI brief, add money to their wallet and invest. Each investment updates the project's progress, notifies both sides and emails the investor a PDF confirmation.

**AI analyst.** On any project page an investor can generate a due-diligence brief. A language model (Google Gemini by default, Claude as a fallback) reads the project profile and the uploaded PDFs, then returns a summary, strengths, risks with a severity, specific claims to verify, questions to ask the founder, and missing information. One brief is shared by every investor on that project, so the API is called once per project, not once per visitor.

## The December 2026 review

I reviewed every view, model and template with Claude Code, reproduced each finding before fixing it, and added tests for the money flow, card handling, sign-in and the AI feature.

### Bugs and security issues fixed

| Problem in the 2025 version | Impact | Fix |
| --- | --- | --- |
| The full card number and CVV were saved in the database | Storing a CVV is never allowed under card-industry rules (PCI DSS) | Card data is validated and discarded. Only the last 4 digits are kept. A data migration removed the old columns |
| The invest view called a function it never imported, and the contract template path was wrong | Every investment was saved, then the user saw a server error | The investment logic moved into one service function, and email failures are logged instead of breaking the request |
| The balance check compared against total deposits, ignoring earlier investments | An investor could spend the same money twice | Balance is deposits minus investments, checked inside a database transaction with row locks |
| No limit against the funding goal | Projects could raise more than they asked for | Amounts above the remaining goal are refused and the project is marked funded when the goal is reached |
| Unapproved projects appeared in the listing | Projects the admin had not reviewed were visible to investors | Listings and project pages show approved projects only |
| Secret key in the code, `DEBUG = True`, `ALLOWED_HOSTS = ["*"]` | Unsafe if deployed | All come from environment variables. The app refuses to start in production without a secret key, and secure-cookie and HTTPS settings apply automatically |
| The contact form crashed when email was not configured | Lost messages | The message is saved first and email errors are logged |
| Sign-in ignored the `next` page and "Forgot password" linked to a page that needs login | Confusing flow | Safe `next` redirects (external URLs are ignored) |
| Weak passwords and negative funding amounts were accepted at signup | Bad data | Django password validators and numeric checks |
| Bootcamp lecture PDFs and a script that deletes migrations were committed | Repo noise and risk | Removed, uploads are ignored by git |

### Interface fixes

Dark text on the green background was hard to read, the home page scrolled sideways, the invest and deposit pages were unstyled, amounts mixed `$` and SAR, and missing project images showed a broken icon. The pages now share one set of components, amounts are in SAR with thousands separators, and project cards show funding progress.

A later pass replaced the bootcamp look with one design system: a self-hosted typeface, a home page that leads with the live project closest to its goal, an opportunities table with sector filters and sorting, and public project pages (documents, the brief and investing still need an investor account). Every page was checked for sideways scrolling at 320, 390, 768 and 1280 px, signed out and in each account type.

## How the AI analyst is built

- **Input:** the project profile and the text of the business plan and pitch deck PDFs (pypdf), capped at a fixed character budget.
- **Untrusted documents:** founder documents are wrapped in `<document>` tags and the system prompt tells the model to treat them as data. An attempt to instruct the model is reported as a risk.
- **Structured output:** the model must answer in a fixed JSON schema (Gemini structured output, or forced tool use with Claude), so the page never parses free text. Every field is length-checked and unknown severities are normalised before saving.
- **Limits:** investors only, POST only, a daily limit per user, a cached brief per project that can be refreshed only when the founder edits the project (or by staff).
- **Honesty:** the model is told not to recommend whether to invest or predict returns, and the page labels the brief as not investment advice.
- **Cost tracking:** input and output tokens are stored on each brief and visible in the Django admin, together with failed calls and their errors.
- **Provider:** `GEMINI_API_KEY` selects Gemini (`GEMINI_MODEL`, default `gemini-3.8-flash`); otherwise `ANTHROPIC_API_KEY` selects Claude.
- **No key, no feature:** without either key the button is hidden and the rest of the site works normally. The demo data then shows one sample brief, labelled as a sample.

The demo data includes a business plan that asks for 400,000 SAR while the project profile asks for 250,000 SAR, to check that the analyst notices the mismatch.

## Security model

A second pass treated the site as a live product and looked at it from an attacker's side.

- **Documents are private.** Business plans, pitch decks and registration documents are stored outside the public media folder and streamed by a view that checks who is asking: the founder and staff see everything, investors see the plan and deck of approved projects, nobody else sees anything. The commercial registration is never shown to investors.
- **Uploads are checked by content.** Only real PDFs and real JPG/PNG/WebP images are accepted, with size limits and random file names. Before this, an HTML file renamed to `.pdf` would have been served from the site's own domain (stored XSS).
- **Sign-in is throttled.** Five failures lock a username for 15 minutes (twenty per IP address), with the same message whether the account exists or not. Password reset and the contact form are rate-limited too.
- **Headers.** A Content-Security-Policy that allows no inline scripts, `frame-ancestors 'none'`, a Permissions-Policy, secure and HTTP-only cookies, HTTPS redirect and a configurable admin path in production.
- **Dependencies.** `pip-audit` reports no known vulnerabilities in the pinned versions (183 advisories were fixed by the upgrade).
- **Money records** (payments and investments) are read-only in the admin.

## Tests

```bash
cd Project
python manage.py test
```

46 tests cover the investment rules (double spending, over-funding, minimum amount, unapproved projects, email failure), card handling, the document permission matrix, upload validation (fake PDFs and images), sign-in lockout, password reset, security headers, sign-up and project editing, and the AI analyst (prompt contents, forced tool use, Gemini's JSON schema, output validation, a non-JSON reply, API failure, access rules, caching, daily limit). The tests use fake Gemini and Claude clients, so they run without an API key. One test opens every URL as a visitor, an investor and a founder and fails on any server error.

## Run it locally

```bash
cd Project
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r ../requirements.txt
cp .env.example .env              # then set DJANGO_DEBUG=true and, optionally, GEMINI_API_KEY
python manage.py migrate
python manage.py seed_demo        # demo users and projects; prints the password
python manage.py runserver
```

Sign in as `investor` to browse, invest and generate a brief, as `qahwa_lab` (or any of the six demo founders) to see the founder dashboard, or as `admin` for the Django admin (new projects are approved there).

## Deploying

Set these environment variables (see `Project/.env.example`): `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, the `PG*` database settings, `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` (password reset and contracts need email), `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`, and `TRUSTED_PROXY_COUNT=1` when the app sits behind one reverse proxy. Keep `DJANGO_DEBUG` unset.

Then run `migrate`, `createcachetable` (the login throttle uses it) and `collectstatic`, and start Gunicorn; `railway.json` does all four. `private_media/` and `media/` must be on persistent storage. Turn on `DJANGO_HSTS_SECONDS` once the domain is served only over HTTPS. `seed_demo` refuses to run with DEBUG off unless `--public-demo` is passed.

`deploy/install.sh` installs this app and Muzawed side by side on one Ubuntu server (systemd, Gunicorn, Caddy or Nginx with automatic HTTPS) and can be re-run to update.

## Stack

Django 5.2, SQLite or PostgreSQL, Django templates with Bootstrap 5, xhtml2pdf for the confirmation PDF, the Google GenAI and Anthropic Python SDKs, pypdf, WhiteNoise and Gunicorn.

## What I would do differently

- **Real payments.** The wallet top-up is simulated. A real version would send the card form to a gateway such as Moyasar, verify each payment on the server with the gateway's API, and keep only the gateway reference.
- **Background jobs.** The brief is generated during the request, so the investor waits several seconds. A job queue would let the page return immediately and update when the brief is ready.
- **Measure the analyst.** I judged the briefs by reading them. A small set of business plans with known problems (like the 400,000 vs 250,000 SAR mismatch) would turn prompt and model changes into a score instead of an opinion.
- **Smaller first version.** In 2025 I built many screens before the core money flow was correct. Starting from the investment rules and their tests would have caught the double-spending bug on day one.

## Design documents (2025)

- [User stories](https://drive.google.com/file/d/1qKXGxsX3UGYmep6odEbeluUUTAub6vpz/view?usp=sharing)
- [UML diagram](https://lucid.app/lucidchart/9a99e921-94e2-4716-91f4-452c052809e8/edit?invitationId=inv_bcedc4e9-84cf-44b3-b17d-28c16a198ed3)
- [Figma design](https://www.figma.com/design/dIfeUhxfcrLCYUbZRqLEMu/Untitled?node-id=0-1&t=D5HQOz0rMOQbEFpG-1)
