# TopMusic Environment Variables

| Variable | Default | Description |
|---|---|---|
| `TOPMUSIC_HOST` | `0.0.0.0` | Network interface bound by `backend/server.py` |
| `TOPMUSIC_PORT` | `8080` | HTTP port for the REST API and `/admin` console |
| `TOPMUSIC_DB_PATH` | `backend/topmusic.db` | Path to the SQLite database file |
| `TOPMUSIC_JWT_SECRET` | `topmusic-dev-secret-change-in-prod-2026` | HMAC-SHA256 secret key for signing JWTs (**must override in production**) |
| `TOPMUSIC_WEBHOOK_SECRET` | `topmusic-webhook-secret-change-in-prod` | HMAC-SHA256 secret for verifying payment gateway webhooks (`X-TopMusic-Signature`) |
| `TOPMUSIC_ACCESS_TTL_SEC` | `900` | Access token lifetime in seconds (15 minutes) |
| `TOPMUSIC_REFRESH_TTL_SEC` | `2592000` | Refresh token lifetime in seconds (30 days) |
| `TOPMUSIC_RATE_LIMIT_PER_MIN` | `120` | Sliding-window max requests per IP per minute |
| `TOPMUSIC_LOG_LEVEL` | `INFO` | Python logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
