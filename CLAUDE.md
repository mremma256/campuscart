# CLAUDE.md: CampusCart

You are continuing development of **CampusCart**, an integrated campus e-business platform for Uganda Christian University (UCU). Read this brief at the start of every session, then `docs/PROGRESS.md`, and carry on with the first unticked item.

## 1. What this is

- Owner: **Balirwa Alvin Daniel** (GitHub `balirwaalvin`), BSIT Year 3 at UCU. A ~10-day functional prototype; Day 1 was Fri 27 Nov 2026, Day 10 is Sun 6 Dec 2026, buffer to Thu 10 Dec 2026.
- It digitises peer-to-peer student trade (second-hand textbooks, electronics, hostel equipment) with four pillars:
  1. **Verified accounts:** only confirmed `@ucu.ac.ug` emails may buy or sell.
  2. **Mobile money checkout:** MTN Mobile Money and Airtel Money.
  3. **Escrow:** payment is held until the buyer inspects and approves the item at a campus safe zone; then the seller is paid out. A rejection opens a dispute that an administrator resolves (refund or release).
  4. **Vendor dashboard:** real-time inventory, multi-stage order routing, digital sales reconciliation and automated payouts.

## 2. Scope rules

- **Prototype with sample data only:** no real people, real student numbers or real phone numbers. The site shows a banner saying it is a prototype with simulated payments and not an official UCU service. Keep it.
- **Payments are simulated** by default (`PAYMENT_PROVIDER=simulated`): a phone prompt with PIN, a wrong-PIN rule, prompt expiry, a processing delay and a confirmation SMS, with delays from `SIMULATED_*` settings (zero in tests). Progress lives in `Payment.provider_state`; pending payments are settled by `services.refresh()` via `SettleDuePaymentsMiddleware` and `settle_payments`. All payment code goes through one provider interface (`payments/providers/`) so real MTN/Airtel sandbox adapters can be added later, with keys added on Render. Never commit API keys or `.env`.
- Escrow money must never be released or refunded twice. Every money movement is a ledger record.

## 3. Stack and conventions

- Python 3.12, Django 5.2, server-rendered templates, Bootstrap 5.3.3 and Bootstrap Icons from a CDN. No SPA.
- Packages: `django-crispy-forms` + `crispy-bootstrap5`, `django-auditlog`, `whitenoise` (`CompressedStaticFilesStorage`, not Manifest), `dj-database-url`, `python-dotenv`, `gunicorn`, `psycopg[binary]`, `Pillow`, `django-storages[s3]` (listing photos on Cloudflare R2 when `R2_*` variables are set, see `config/storage.py`; on disk otherwise and in tests; uploads pass through `catalog/images.prepare_photo`). Listings have up to `MAX_PHOTOS` (5) `ListingPhoto`s; the lowest position is the cover (`listing.cover`); prefetch `photos` in list views.
- Settings come from the environment (`config/settings.py`). `AUTH_USER_MODEL = "accounts.User"` (email login, no username). `TIME_ZONE = "Africa/Kampala"`, `LANGUAGE_CODE = "en-gb"`.
- Apps: `core` (public pages, staff pages, `seed_demo`), `accounts`, `catalog`, `orders`, `payments`, `vendors`, `notifications`.
- Access: use `accounts.mixins.VerifiedRequiredMixin` for buying and `VendorRequiredMixin` for selling. Every view that shows an order or listing must check the user is its buyer, its seller or staff.
- **Every model is registered with auditlog.** On `User`, exclude `password` and `last_login`.
- Every module gets a short docstring. User-facing text is in British English. Money is whole Uganda shillings (`PositiveIntegerField`), shown as `UGX 12,000`.
- Colours (match the project deck): deep `#0E3B36`, teal `#1E8C78`, amber `#F5A623`, coral `#E4572E`, mint `#EEF4F1`.
- Tests use `HTTP_HOST="localhost"`.

## 4. Repository and deploy

- Repo: https://github.com/balirwaalvin/campuscart, branch `main`. CI (`.github/workflows/tests.yml`) runs `check`, `makemigrations --check` and `test` against Postgres 16.
- Hosting: Render free plan with Cloudflare in front for the domain (DNS, HTTPS "Full (strict)", static caching); see `docs/DEPLOY.md`. Render Blueprint (`render.yaml`): web service `campuscart` and free Postgres `campuscart-db`. `build.sh` installs, collects static, migrates, seeds and runs housekeeping. Every push to `main` redeploys once the Blueprint is connected. A custom domain must be added to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.
- Git identity (the real email is private and GitHub rejects it):
  ```
  git config user.name "Balirwa Alvin Daniel"
  git config user.email "159263723+balirwaalvin@users.noreply.github.com"
  ```

## 5. How to work

1. Many small, focused commits (model, migration, form, view, template, tests, seed, docs), with imperative messages. Push to `main` after each small group once tests pass.
2. Before every push run `python manage.py check`, `python manage.py makemigrations --check --dry-run` and `python manage.py test`. Never push a red build.
3. Tick items in `docs/PROGRESS.md` in the commit that finishes them, and keep the README current.
4. Extend `seed_demo` with every feature so the demo always has something to show.
5. At the end of a session, list the items finished.
