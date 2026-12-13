# Deployment and go-live

The service runs as two containers on one server: `kompass` (the app, port 8000, not exposed) and
`caddy` (HTTPS on 80/443, certificates from Let's Encrypt). Everything is in `deploy/`.

## 1. Server (Rong)

Any EU server with Docker works. Default suggestion: **Hetzner Cloud, location Nuremberg or
Falkenstein (Germany)**.

- Size: the image is about 2.9 GB; the app used about 760 MB RAM after start and one question
  (measured locally, 13 Dec 2026). Without the optional reranker.
  **4 GB RAM, 2 vCPU, 40 GB disk** leaves headroom (for example Hetzner CX22).
- Image: Ubuntu 24.04. Add your SSH key when creating it; no password login.
- Firewall: allow inbound 22 (SSH, ideally only from your IP), 80 and 443. Nothing else.

On the server:

```bash
apt update && apt upgrade -y
curl -fsSL https://get.docker.com | sh          # Docker Engine + compose plugin
adduser --disabled-password kompass && usermod -aG docker kompass
```

## 2. DNS (Rong, at the domain registrar)

| Type | Name | Value |
|---|---|---|
| A | `aiactkompass.eu` (`@`) | the server's IPv4 |
| AAAA | `aiactkompass.eu` (`@`) | the server's IPv6 (if any) |
| CNAME | `www` | `aiactkompass.eu` |

Check with `dig +short aiactkompass.eu` before starting Caddy, so the certificate request succeeds.

## 3. Code and secrets

The code reaches the server only after "上线" (go live), either way:

- **Via GitHub** (after the repo is pushed): `git clone https://github.com/<user>/ai-act-kompass`.
- **Without GitHub:** build locally and copy the image:
  `docker build -t aiactkompass . && docker save aiactkompass | ssh kompass@SERVER docker load`
  (then replace `build: ..` with `image: aiactkompass` in `deploy/compose.yaml`).

Secrets go in `deploy/.env` on the server only (`chmod 600`, never committed):

```
MISTRAL_API_KEY=...
# optional limits (defaults shown)
KOMPASS_DAILY_EUR=2
KOMPASS_MONTHLY_EUR=20
KOMPASS_PER_MINUTE=10
KOMPASS_PER_DAY=100
```

## 4. Start, update, check

```bash
cd deploy
docker compose up -d --build        # first start and every update (after git pull)
docker compose ps                   # both "running", kompass "healthy"
docker compose logs -f kompass      # metadata only: no question text is ever logged
curl -s https://aiactkompass.eu/health
```

The spend counter lives in the `kompass-var` volume and survives restarts and rebuilds. Back up
nothing else: the app holds no user data.

## 5. Go-live checklist

Legal and accounts:
- [ ] **Impressum** filled in (`src/kompass/web/imprint.html`): name and postal address (decision
      pending).
- [ ] **Privacy page** final (`src/kompass/web/privacy.html`): the hoster (for example Hetzner
      Online GmbH) as processor, Mistral AI as processor, no cookies, no access logs, legal basis.
      Remove the "draft" marker.
- [ ] **Mistral**: Scale plan (pay-as-you-go), not Experiment, for production data; data use for
      training **off**; Labs models **off**; a **monthly spending limit** in the console, in
      addition to the app's own cap.
- [ ] A data processing agreement (AVV/DPA) accepted with the hoster and with Mistral.

Technical:
- [ ] DNS resolves to the server; `https://aiactkompass.eu` shows a valid certificate;
      `www` redirects.
- [ ] `/health` OK; one question in DE and one risk check in EN answered with citations.
- [ ] Limits: an 11th request within a minute gets the "too many requests" message.
- [ ] Seed gold labels verified by Rong (`eval/seed_qa.jsonl`, `eval/risk_seed.jsonl`).
- [ ] Repository pushed (only on "上线"), CI green.

## Notes

- Price estimate for the spend cap: `KOMPASS_EUR_PER_MTOK_IN` / `_OUT` (default 0.1 / 0.3 EUR per
  million tokens for mistral-small). Check Mistral's current price list and adjust; the cap is a
  safety net, the console limit is the hard stop.
- The client IP used for rate limiting comes from Caddy (`KOMPASS_TRUST_PROXY=1`). If anything
  other than this Caddy sits in front, revisit `kompass.limits.client_ip`.
