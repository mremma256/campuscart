# CampusCart

**An integrated campus e-business platform for Uganda Christian University (UCU).**

CampusCart replaces WhatsApp statuses, noticeboards and social media groups with one trusted marketplace for second-hand textbooks, electronics and hostel equipment:

- **Verified students only.** Accounts need a confirmed `@ucu.ac.ug` email address.
- **Mobile money checkout.** MTN Mobile Money and Airtel Money (simulated in the prototype).
- **Escrow.** Money is held until the buyer inspects and approves the item at a campus safe zone.
- **Vendor tools.** Inventory, order routing, sales reconciliation and automated payouts.

> This is a student project prototype with sample data. Payments are simulated. It is not an official UCU service.

## Run it locally

1. Install Python 3.12 and PostgreSQL 16, and create a database called `campuscart`.
2. Copy `.env.example` to `.env` and adjust `DATABASE_URL` and `SECRET_KEY`.
3. Install and start:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py seed_demo
   python manage.py runserver
   ```

4. Sign in with a demo account (below), or create your own administrator with `python manage.py createsuperuser` (use a `@ucu.ac.ug` address).

## Demo accounts

`seed_demo` creates these fictional users. Every password is `cart12345`.

| Email | Who |
|---|---|
| `buyer@ucu.ac.ug` | Grace, a student buyer |
| `seller@ucu.ac.ug` | Brian, sells textbooks (Brian's Book Corner) |
| `techseller@ucu.ac.ug` | Sarah, sells laptops and electronics (Atim Gadgets) |
| `hostelseller@ucu.ac.ug` | David, sells hostel equipment (Moving-Out Sale) |
| `buyer2@ucu.ac.ug` | Isaac, whose past purchases give the sellers two weeks of sales history |
| `admin@ucu.ac.ug` | Administrator (can open `/admin/`) |

## Features so far

- Sign-up limited to `@ucu.ac.ug` emails, with an email confirmation link. Unconfirmed users cannot buy or sell.
- Profiles with an MTN or Airtel mobile money number; any verified user can open a shop.
- Catalogue in four categories with condition, price, stock and **up to five photos per listing**, uploaded several at once with previews. Sellers choose the cover and remove photos when editing; buyers see a gallery. Photos are stored on Cloudflare R2 in production (on disk locally); each upload is resized and stripped of hidden data such as GPS location. Listings stay up until sold out or paused.
- Browse, keyword search, filters (category, condition, price) and sorting.
- Vendors list, edit, restock and pause their own items.
- "Buy now" orders that reserve stock, with a meeting point chosen from four campus safe zones.
- An order workflow (`orders/workflow.py`): placed → paid → ready for hand-over → approved → completed, plus cancel, dispute and refund. Each change is checked against the buyer, seller, administrator or system role and recorded in the order's history.
- "My orders" for buyers and "Incoming orders" for sellers, grouped by stage.
- Mobile money checkout: choose MTN MoMo or Airtel Money (the number's prefix must match the network) and approve the payment. The money is then held in escrow.
- A payment ledger (`payments.Payment`) records every collection, payout and refund. Database constraints stop an order being collected twice or released twice, and repeated provider callbacks change nothing.

- Hand-over: the seller marks the order ready; the buyer meets them at the safe zone, inspects the item and either approves it (the seller is paid at once) or rejects it with a reason (a dispute). A seller who can't fulfil a paid order refunds the buyer.
- Administrators resolve disputes from the order page: uphold (refund the buyer) or dismiss (pay the seller), and can retry a failed payout or refund.
- Every order page shows its stage, its history and the money movements in escrow.

- Vendor dashboard (`/sell/`): items in stock, orders needing action, sales this week, money in escrow, the order pipeline, low-stock warnings and a Chart.js chart of daily sales.
- Sales reconciliation (`/sell/reconciliation/`): every collection, payout and refund on the vendor's orders for a date range, with totals and a CSV export.

- Notifications at every order stage, in the app (the bell) and by email, sent to everyone affected except the person who acted.
- Administrator pages: a dispute queue (with payouts or refunds that need a retry) at `/manage/disputes/`, and the full transaction ledger with escrow totals at `/manage/ledger/`.
- Buyers rate the seller (1 to 5 stars, with an optional comment) once an order is completed; the average shows on every listing.
- Housekeeping commands, run on every deploy: `cancel_unpaid_orders` (unpaid after 24 hours, stock goes back on sale) and `remind_handovers` (nudges after 3 days, at most once a day).

The demo buyer (`buyer@ucu.ac.ug`) has an order at every stage: completed, ready for hand-over, paid (the seller `techseller@ucu.ac.ug` must mark it ready), awaiting payment, and disputed (for `admin@ucu.ac.ug` to resolve).

## Payments in the prototype

`PAYMENT_PROVIDER=simulated` (the default) uses a pretend MTN MoMo / Airtel Money service. No money moves and no API keys are needed, but it behaves like the real networks, waiting included:

1. **Prompt.** After checkout a **simulated phone** shows the mobile money prompt. It expires after 2 minutes if no PIN is entered.
2. **PIN.** Any 4 or 5 digit PIN approves; `0000` is a wrong PIN (three wrong tries cancel the payment); **Cancel** declines.
3. **Processing.** The network then takes 5 to 12 seconds to confirm. The page updates by itself.
4. **SMS.** A confirmation text with a transaction ID appears on the phone, the money is held in escrow, and the buyer is taken to the order.
5. **Payouts and refunds** also take a few seconds; the order page shows a progress banner and refreshes when the money lands, with the seller's (or buyer's) SMS.

Numbers ending in **999** fail with "not enough money", to show a declined payment.

Pending payments are settled as the site is used (a small middleware) and by `python manage.py settle_payments`, so no background worker is needed. All payment code goes through one provider interface (`payments/providers/`), with a signed callback at `/payments/callback/<provider>/`, ready for real MTN and Airtel sandbox adapters and their API keys later.

## Run it locally

1. Install Python 3.12 and PostgreSQL 16, and create a database called `campuscart`.
2. Copy `.env.example` to `.env` and adjust `DATABASE_URL` and `SECRET_KEY`.
3. Install and start:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py seed_demo
   python manage.py runserver
   ```

4. Sign in with a demo account (below), or create your own administrator with `python manage.py createsuperuser` (use a `@ucu.ac.ug` address).

## Demo accounts

`seed_demo` creates these fictional users. Every password is `cart12345`.

| Email | Who |
|---|---|
| `buyer@ucu.ac.ug` | Grace, a student buyer |
| `seller@ucu.ac.ug` | Brian, sells textbooks (Brian's Book Corner) |
| `techseller@ucu.ac.ug` | Sarah, sells laptops and electronics (Atim Gadgets) |
| `hostelseller@ucu.ac.ug` | David, sells hostel equipment (Moving-Out Sale) |
| `buyer2@ucu.ac.ug` | Isaac, whose past purchases give the sellers two weeks of sales history |
| `admin@ucu.ac.ug` | Administrator (can open `/admin/`) |

## Features so far

- Sign-up limited to `@ucu.ac.ug` emails, with an email confirmation link. Unconfirmed users cannot buy or sell.
- Profiles with an MTN or Airtel mobile money number; any verified user can open a shop.
- Catalogue in four categories with condition, price, stock and **up to five photos per listing**, uploaded several at once with previews. Sellers choose the cover and remove photos when editing; buyers see a gallery. Photos are stored on Cloudflare R2 in production (on disk locally); each upload is resized and stripped of hidden data such as GPS location. Listings stay up until sold out or paused.
- Browse, keyword search, filters (category, condition, price) and sorting.
- Vendors list, edit, restock and pause their own items.
- "Buy now" orders that reserve stock, with a meeting point chosen from four campus safe zones.
- An order workflow (`orders/workflow.py`): placed → paid → ready for hand-over → approved → completed, plus cancel, dispute and refund. Each change is checked against the buyer, seller, administrator or system role and recorded in the order's history.
- "My orders" for buyers and "Incoming orders" for sellers, grouped by stage.
- Mobile money checkout: choose MTN MoMo or Airtel Money (the number's prefix must match the network) and approve the payment. The money is then held in escrow.
- A payment ledger (`payments.Payment`) records every collection, payout and refund. Database constraints stop an order being collected twice or released twice, and repeated provider callbacks change nothing.

- Hand-over: the seller marks the order ready; the buyer meets them at the safe zone, inspects the item and either approves it (the seller is paid at once) or rejects it with a reason (a dispute). A seller who can't fulfil a paid order refunds the buyer.
- Administrators resolve disputes from the order page: uphold (refund the buyer) or dismiss (pay the seller), and can retry a failed payout or refund.
- Every order page shows its stage, its history and the money movements in escrow.

- Vendor dashboard (`/sell/`): items in stock, orders needing action, sales this week, money in escrow, the order pipeline, low-stock warnings and a Chart.js chart of daily sales.
- Sales reconciliation (`/sell/reconciliation/`): every collection, payout and refund on the vendor's orders for a date range, with totals and a CSV export.

- Notifications at every order stage, in the app (the bell) and by email, sent to everyone affected except the person who acted.
- Administrator pages: a dispute queue (with payouts or refunds that need a retry) at `/manage/disputes/`, and the full transaction ledger with escrow totals at `/manage/ledger/`.
- Buyers rate the seller (1 to 5 stars, with an optional comment) once an order is completed; the average shows on every listing.
- Housekeeping commands, run on every deploy: `cancel_unpaid_orders` (unpaid after 24 hours, stock goes back on sale) and `remind_handovers` (nudges after 3 days, at most once a day).

The demo buyer (`buyer@ucu.ac.ug`) has an order at every stage: completed, ready for hand-over, paid (the seller `techseller@ucu.ac.ug` must mark it ready), awaiting payment, and disputed (for `admin@ucu.ac.ug` to resolve).

## Payments in the prototype

`PAYMENT_PROVIDER=simulated` (the default) uses a pretend MTN/Airtel service, so no money moves and no API keys are needed:

- After checkout, a **simulated phone** appears on screen. Enter any 4 or 5 digit PIN to approve, or press Cancel to decline.
- Numbers ending in **999** always fail, to show a declined payment.
- Payouts and refunds succeed straight away (except to numbers ending in 999).

All payment code goes through one provider interface (`payments/providers/`), and providers report results to a signed callback (`/payments/callback/<provider>/`). Real MTN MoMo and Airtel Money sandbox adapters can be added there later.

Verification emails are printed in the terminal while `EMAIL_BACKEND` is the console backend.

## Tests

```bash
python manage.py check
python manage.py test
```

GitHub Actions runs the same checks against PostgreSQL 16 on every push.

## Deploy

Live at **https://campuscart.treez.tech** (also https://campuscart-ishl.onrender.com).

CampusCart runs on Render's free plan with Cloudflare in front for the domain. `render.yaml` is a Render Blueprint (one web service and one free PostgreSQL database); `build.sh` installs packages, collects static files, migrates, loads the demo data and runs the housekeeping commands. Every push to `main` redeploys.

Step-by-step instructions, including the Cloudflare DNS and SSL settings: [`docs/DEPLOY.md`](docs/DEPLOY.md).

## Demo

[`docs/DEMO.md`](docs/DEMO.md) is a 10-minute script that walks through the whole journey with the demo accounts.

## Progress

See [`docs/PROGRESS.md`](docs/PROGRESS.md) for the day-by-day plan.
