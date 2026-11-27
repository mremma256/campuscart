# Deploying CampusCart: Render, with Cloudflare in front

**Live addresses:** https://campuscart.treez.tech (Cloudflare DNS record `campuscart` → `campuscart-ishl.onrender.com`, DNS only, like `pdm.treez.tech`) and https://campuscart-ishl.onrender.com. Both are already allowed in `render.yaml`.

The app runs on **Render's free plan** (one web service and one free PostgreSQL database, from `render.yaml`).
**Cloudflare** sits in front for your domain's DNS, HTTPS and caching of static files. This costs nothing.

## 1. Create the app on Render (once)

1. Sign in at https://dashboard.render.com with GitHub.
2. Choose **New → Blueprint** and pick the `balirwaalvin/campuscart` repository.
3. Render reads `render.yaml` and creates:
   - the web service `campuscart` and the database `campuscart-db`;
   - every setting the app needs (a random `SECRET_KEY`, `DEBUG=False`, the simulated payment provider, HTTPS settings).
4. Click **Apply**. The first build installs packages, sets up the database, loads the demo data (`seed_demo`) and runs the housekeeping commands. It takes a few minutes.
5. Open `https://campuscart-ishl.onrender.com` (Render shows the exact address). Sign in with a demo account, for example `buyer@ucu.ac.ug` / `cart12345`.

After this, **every push to `main` redeploys automatically**.

## 2. Put your domain on Cloudflare in front

You need a domain whose DNS is managed by Cloudflare (for example a subdomain such as `campuscart.<your-domain>`).

1. **Render:** open the `campuscart` service → **Settings → Custom Domains → Add Custom Domain**, and enter `campuscart.<your-domain>`. Render shows the target to point it at (usually `campuscart-ishl.onrender.com`).
2. **Cloudflare:** open your domain → **DNS → Records → Add record**:
   - Type `CNAME`, name `campuscart`, target `campuscart-ishl.onrender.com`.
   - Set **Proxy status** to **DNS only** (grey cloud) for now.
3. **Render:** wait until the custom domain shows **Verified** and the certificate is issued (usually a few minutes).
4. **Cloudflare:** switch the record to **Proxied** (orange cloud).
5. **Cloudflare:** **SSL/TLS → Overview** → set the encryption mode to **Full (strict)**.
   Do not use *Flexible*: the app redirects plain HTTP to HTTPS, so Flexible causes an endless redirect loop.
6. **Allow the new address in the app.** Tell Claude the domain and it will add it to `render.yaml`, or set these on Render yourself (**Environment** tab), then redeploy:
   - `ALLOWED_HOSTS` = `.onrender.com,campuscart.<your-domain>`
   - `CSRF_TRUSTED_ORIGINS` = `https://*.onrender.com,https://campuscart.<your-domain>`

   Without this, the site answers "Bad Request (400)" on the new domain, or forms fail with a CSRF error.

### Good to know

- **Cold starts:** Render's free service sleeps after about 15 minutes without visits, and the first request then takes up to a minute. Cloudflare does not change this. Open the site a minute before a demo.
- **Static files** (CSS, logo) are served by the app with WhiteNoise and can be cached by Cloudflare. Pages are not cached, so logged-in pages always show live data.
- **Uploaded photos** go to Cloudflare R2 once its keys are set (next section). Without them, photos are saved on Render's disk, which is wiped on every redeploy and not served in production.

## 3. Listing photos on Cloudflare R2

Photos are stored in the R2 bucket **`campuscart-media`** (Cloudflare account `4b57c679…`, Western Europe). Every upload is shrunk to at most 1600 px, turned the right way up and stripped of hidden data such as GPS location before it is stored. `render.yaml` already sets `R2_ACCOUNT_ID` and `R2_BUCKET`.

**To switch it on:**

1. **Cloudflare → R2 → Manage API tokens → Create API token.** Permission **Object Read & Write**, limited to the bucket `campuscart-media`. Copy the **Access Key ID** and **Secret Access Key** (the secret is shown only once).
2. **Render → campuscart → Environment:** set `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`, then save. Render redeploys, and `seed_demo` uploads a generated cover image for each demo listing.

That's enough: the bucket stays **private** and photos are shown through signed links that expire after an hour.

**Optional: a public image address (faster, cacheable by Cloudflare).**

1. **Cloudflare → R2 → `campuscart-media` → Settings → Custom Domains → Connect Domain** and enter `campuscart-media.treez.tech`. Cloudflare adds the DNS record itself.
2. **Render → Environment:** set `R2_PUBLIC_DOMAIN` = `campuscart-media.treez.tech`.

Locally, leave the R2 variables empty in `.env` and photos are saved in `media/`.

## 4. Payment settings (optional)

The simulated MTN MoMo / Airtel Money service needs no keys. You can tune its timings on Render's **Environment** tab:

| Variable | Default | Meaning |
|---|---|---|
| `SIMULATED_PIN_TIMEOUT_SECONDS` | `120` | How long the phone prompt waits for a PIN before it expires |
| `SIMULATED_PROCESSING_SECONDS` | `5,12` | Random wait (min,max) after the PIN before the payment is confirmed |
| `SIMULATED_TRANSFER_SECONDS` | `6,15` | Random wait for payouts to sellers and refunds to buyers |

When the real sandbox keys exist, `PAYMENT_PROVIDER` will switch to `mtn` or `airtel` (see `payments/providers/live.py`). **Never commit keys:** add them on Render's Environment tab.
