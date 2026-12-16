# Deployment and go-live

Production runs on **Google Cloud Run** in `europe-west1` (Belgium, EU), within the free tier:
Google builds the image from the `Dockerfile`, serves it over HTTPS, and shuts the app down when
nobody uses it (the first visit afterwards takes about 20–30 s). An alternative for a rented server
(Docker + Caddy) is at the end.

## Cost

| Item | Free tier (per month) | Expected use |
|---|---|---|
| Cloud Run | 180,000 vCPU-seconds, 360,000 GiB-seconds, 2 million requests | well inside |
| Cloud Build | 2,500 build minutes (e2-standard-2) | ~5 min per deploy |
| Artifact Registry | 0.5 GB stored | image may exceed this: a few cents |
| Secret Manager | 6 secret versions, 10,000 accesses | 1 version |
| Mistral API | not Google; paid per use | about €0.0002 per question |

A budget alert (step 1) warns long before anything real is charged.

**Spend protection.** Per-IP limits (10/min, 100/day) and the app's €2/day cap run in memory.
Cloud Run's disk is wiped when the app shuts down after idling, so the daily total restarts then;
during a burst of traffic the app stays up and the cap holds. The **monthly limit in the Mistral
console is the hard stop**.

## 1. Google account and project (Rong)

1. Sign in at https://console.cloud.google.com with a Google account and accept the terms.
2. Create a project, e.g. **`aiactkompass`**, and link a billing account (card verification).
   - A new account starts a 90-day free trial. Before it ends, **upgrade to a paid
     (pay-as-you-go) account**, otherwise the service is paused. The always-free limits apply
     either way.
3. **Billing → Budgets & alerts → Create budget**: amount **€1**, alerts at 50 % and 100 %.

## 2. Command line (Claude, with one login by Rong)

```bash
brew install --cask gcloud-cli
gcloud auth login                      # Rong: opens the browser, sign in
gcloud config set project aiactkompass
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com
```

## 3. The Mistral key as a secret (Rong)

From the project folder; the key goes from `.env` straight into Secret Manager and is never
printed:

```bash
grep '^MISTRAL_API_KEY=' .env | cut -d= -f2- | tr -d '\n' \
  | gcloud secrets create mistral-api-key --data-file=-
```

Then let Cloud Run read it:

```bash
P=$(gcloud config get-value project)
N=$(gcloud projects describe "$P" --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding mistral-api-key \
  --member="serviceAccount:$N-compute@developer.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor
```

## 4. No access logs

Cloud Run writes a request log (URL, IP address, browser) by default. The service promises not to
keep these, so exclude them once:

```bash
gcloud logging sinks update _Default --add-exclusion=name=no-request-logs,\
filter='resource.type="cloud_run_revision" AND log_id("run.googleapis.com/requests")'
```

The app's own log lines are metadata only (no question text, no IP).

## 5. Deploy and update

```bash
deploy/cloudrun.sh            # first deploy and every update; prints the *.run.app URL
```

Checks after deploying:

```bash
URL=$(gcloud run services describe aiactkompass --region europe-west1 --format='value(status.url)')
curl -s "$URL/health"
```

**Verify the client-IP setting once** (rate limits must use the real client address): send a
request with a fake `X-Forwarded-For: 6.6.6.6` and check that the limit still counts your real
address (`KOMPASS_TRUST_PROXY` = number of entries Google appends; default 1).

## 6. Own domain aiactkompass.eu

1. Verify the domain (Rong; adds a TXT record at the registrar):
   `gcloud domains verify aiactkompass.eu`
2. Map it:
   ```bash
   gcloud beta run domain-mappings create --service aiactkompass \
     --domain aiactkompass.eu --region europe-west1
   gcloud beta run domain-mappings describe --domain aiactkompass.eu --region europe-west1
   ```
3. Create the A/AAAA records the second command lists at the registrar (Rong). Google issues the
   HTTPS certificate automatically (can take up to an hour or so).
4. `www`: add a forwarding/redirect at the registrar to `https://aiactkompass.eu`.

## 7. Go-live checklist

Legal and accounts:
- [ ] **Impressum** filled in (`src/kompass/web/imprint.html`): name and postal address.
- [ ] **Privacy page** final (`src/kompass/web/privacy.html`): Google Cloud (Google Cloud EMEA
      Ltd., region europe-west1) and Mistral AI as processors, no cookies, no access logs, legal
      basis. Remove the "draft" marker.
- [ ] **Mistral**: Scale plan (pay-as-you-go); data use for training **off**; Labs models
      **off**; **monthly spending limit** (e.g. €5).
- [ ] Data processing terms: Google Cloud Data Processing Addendum (accepted with the terms) and
      Mistral's DPA.
- [ ] Google budget alert at €1.

Technical:
- [ ] `https://aiactkompass.eu` shows a valid certificate; `www` redirects.
- [ ] `/health` OK; one question in DE and one risk check in EN answered with citations.
- [ ] Limits: an 11th request within a minute gets the "too many requests" message; a fake
      `X-Forwarded-For` does not bypass it.
- [ ] Request-log exclusion active (no new `run.googleapis.com/requests` entries in Logging).
- [ ] Seed gold labels verified by Rong (`eval/seed_qa.jsonl`, `eval/risk_seed.jsonl`).

## Notes

- Price estimate for the spend cap: `KOMPASS_EUR_PER_MTOK_IN` / `_OUT` (default 0.1 / 0.3 EUR per
  million tokens for mistral-small). Check Mistral's price list and adjust.
- `max-instances 1` keeps the in-memory limits in one place and the bill bounded; `kompass serve`
  runs a single process for the same reason (tested). The spend cap is checked before and booked
  after each model call, so concurrent requests can overshoot it slightly: it is a soft cap. The
  Mistral console limit is the hard stop.

## Alternative: own server (Docker + Caddy)

For a rented server (e.g. Hetzner, about €5/month): install Docker, put `MISTRAL_API_KEY=...` in
`deploy/.env` (`chmod 600`), point DNS at the server, then `cd deploy && docker compose up -d
--build`. Caddy obtains certificates, sets HSTS and passes client IPs (`KOMPASS_TRUST_PROXY=1`).
Measured locally: image about 2.9 GB, about 760 MB RAM after start and one question.
