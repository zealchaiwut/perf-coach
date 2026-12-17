# Required environment variables

<!-- Generated from backend/config_required.py — do not edit by hand. -->
<!-- Regenerate: python -m backend.config_required --write-doc -->

| Feature | Variables | Required |
|---|---|---|
| Database URLs | `DATABASE_URL` | yes |
| Session auth | `SESSION_SECRET` | yes |
| Strava OAuth | `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`, `STRAVA_STATE_SECRET` | yes |
| Stryd credentials | `STRYD_FERNET_KEY` | yes |
| Google Drive sleep sync (only when DRIVE_SLEEP_SYNC_ENABLED=1) | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_STATE_SECRET`, `OAUTH_FERNET_KEY` | when `DRIVE_SLEEP_SYNC_ENABLED` |
| LLM transport (only when LLM_COACH_ENABLED=true) | `GLM_API_KEY`, `GROQ_API_KEY`, `CEREBRAS_API_KEY` | when `LLM_COACH_ENABLED` |
| Hermes | `HERMES_BASE_URL` | optional |
| REVAMP_UI flag | `REVAMP_UI` | optional |
| Compute worker | `WORKER_SHARED_SECRET`, `WORKER_BASE_URL` | optional |
