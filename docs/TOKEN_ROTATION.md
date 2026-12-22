# Token rotation checklist

Nothing here revokes anything automatically. Work through it manually;
revoke only after the replacement is verified working.

## Principles
- Prefer fine-grained tokens scoped to one repo/service, 30–90 day
  expiry, least privilege (Contents read/write; Workflows only if
  truly needed).
- Never paste tokens in chat, commits, or images. GitHub Actions
  secrets / local `.env` (chmod 600) only.
- Rotate immediately if a token was ever shared, screenshotted, or
  stored in a public place.

## Inventory to review
- [ ] GitHub classic PATs (any account): replace broad-scope tokens
      (e.g. `admin:*`, `delete_repo`) with fine-grained ones, then
      revoke the classic token.
- [ ] Docker Hub access tokens: keep one `github-actions-rafiq`
      (Read & Write) for publishing; delete unused tokens; consider
      an expiry date instead of "never".
- [ ] GitHub Actions secrets in this repo: `DOCKERHUB_USERNAME`
      (= `bnnasser`), `DOCKERHUB_TOKEN` (the Docker Hub token above).
      After rotating the Docker Hub token, update the secret and run
      the publish workflow with `publish=false` to verify.
- [ ] LLM/provider API keys in local `.env`: rotate per provider
      guidance; one key per environment.
- [ ] WhatsApp session volume (`whatsapp-session`): treat like a
      logged-in device; unlink from the phone if compromised.
- [ ] Telegram bot token: rotate via BotFather if exposed; keep
      `TELEGRAM_ALLOWED_USERS` fail-closed.

## Rotation procedure
1. Create the replacement token (least privilege, expiry set).
2. Update the secret store (Actions secret / `.env`).
3. Verify: run the relevant smoke/publish `publish=false`, or the
   channel health check.
4. Revoke the old token.
5. Note the date here: _last rotation: —_
