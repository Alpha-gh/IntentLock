# Deploying IntentLock on Render

## 1. Render Dashboard Steps (Blueprint)

1. Sign in to the Render Dashboard and click **New > Blueprint**.
2. Connect the GitHub repository and select branch `main` (Render reads `render.yaml` from the repository root).
3. In the Blueprint environment prompt, fill in the `sync: false` secrets:
   - `LLM_API_KEY`
   - `LLM_PROVIDER`
   - `LLM_MODEL`
   - `LLM_BASE_URL`
   - Keep `USE_STUB_SERVICE=1` until `intentlock.bench.service` passes integration, then switch `USE_STUB_SERVICE` to `0`.
4. Click **Apply** / **Deploy** and watch the Docker build and startup logs in the Render service **Logs** tab.
5. Once live, open the public Render URL (`https://<service>.onrender.com`) in a browser and confirm the UI loads.
6. Run the smoke test against the public URL:
   ```bash
   python scripts/smoke.py https://<service>.onrender.com
   ```
7. In GitHub, open **Settings > Secrets and variables > Actions > Variables** and create repository variable `APP_URL` set to `https://<service>.onrender.com` so `.github/workflows/keepwarm.yml` and `.github/workflows/deploy.yml` can ping it.

## 2. Free-Tier Behavior & Persistence

- **Sleep & ephemeral filesystem**: Render free web instances spin down after inactivity and their local filesystem is **not persistent** across restarts or redeploys.
- Always commit `data/results/results.json` (and any trained detector model under `data/models/`) to the repository so they are baked into the Docker image.
- Any local SQLite database is only for ephemeral request/run logs—do not rely on it for durable storage.

### Render Free-Tier Limits (checked `2026-12-15`)

- **Compute & memory**: `512 MB` RAM and `0.1` CPU per free web service instance.
- **Spin-down**: Spins down after `15 minutes` of no inbound traffic; cold-start wake-up takes roughly `1 minute`.
- **Instance hours**: `750` free instance hours per calendar month per workspace.
- **Build minutes**: `500` monthly build/pipeline minutes on the free Hobby workspace tier (plus workspace monthly outbound bandwidth cap).

## 3. Demo Days & Backup Host

- **28–29 Dec demo window**: Consider upgrading to a paid always-on Render instance for **28–29 Dec** so judges never hit a 1-minute cold start or monthly free-hour cap.
- **Backup host**: **Hugging Face Spaces (Docker)** can serve the exact same `Dockerfile` (note HF Spaces exposes port `7860` via `PORT` by default, which `CMD` already reads from `${PORT:-8000}`).

## 4. Privacy & Hygiene Checklist

- Configure Git commits with your GitHub noreply email (`<id>+<user>@users.noreply.github.com`) rather than a private address.
- Never commit `.env` files, API keys, tokens, or credentials (`LLM_API_KEY`, etc.).
- Never commit machine-specific local paths (such as `C:\Users\...` or home directory paths) into code, docs, or test fixtures.
