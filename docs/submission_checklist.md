# Submission & Demo-Day Checklist

## Registration & Organiser Confirmation
- [ ] Team registration completed by night of **18 Dec** (`[NAME]`, `[NAME]`, `[NAME]`).
- [ ] Organiser confirmation / AI-usage reply saved in the repo as `docs/organiser-reply.md`.

## Repository & Privacy Hygiene
- [ ] GitHub repository is public with commits from all three contributors (`[NAME]`, `[NAME]`, `[NAME]`).
- [ ] No real secrets, API keys, or personal data anywhere in commit history or files.
- [ ] Privacy check: Git commits configured with GitHub noreply email (`<id>+<user>@users.noreply.github.com`).
- [ ] Privacy check: searched entire repo for `"C:\Users"` (zero matches).
- [ ] Privacy check: searched entire repo for team members' real email addresses (zero matches).
- [ ] Privacy check: `.env` is NOT committed (only `.env.example`).

## Content & Localization Review
- [ ] Hindi (`hi`) and Bengali (`bn`) explanation strings in `docs/sample_events.json` and `web/public/sample_events.json` reviewed by a native speaker.
- [ ] Presentation (`PPT`) numbers match `data/results/results.json` exactly (repository tagged `v1-numbers`).

## Live Deployment & Verification
- [ ] `USE_STUB_SERVICE` switched to `"0"` on Render **only after** `intentlock.bench.service` passes integration and `python scripts/smoke.py <PUBLIC_URL>` passes against the public URL.
- [ ] GitHub repository variable `APP_URL` set to the public URL and `.github/workflows/keepwarm.yml` verified running green.
- [ ] Public link loads cleanly when **logged out**, on a **phone**, and on **mobile data**.
- [ ] Demo video plays cleanly when **logged out** with captions enabled.

## Submission & Demo Window (26–29 Dec)
- [ ] All four submission items submitted before **6:00 PM on 26 Dec** with confirmation screenshot saved.
- [ ] Re-check all public URLs (GitHub repo, live Render demo, video link, slides) on **28 Dec**.
- [ ] Keep-warm cron and cached/recorded fallback verified ready for **29 Dec, 4:00–9:00 PM** (consider temporary paid always-on Render instance for 28–29 Dec).
- [ ] Do not delete the repository, change visibility to private, or let the hosting plan lapse after submission.
