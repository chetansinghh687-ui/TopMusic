# TopMusic REST API Documentation (v1)

Base URL: `http://localhost:8080`
Auth Header: `Authorization: Bearer <access_token>`

## 1. Health & Admin UI
- `GET /health` — Service health & timestamp
- `GET /admin` — TopMusic Admin Console web dashboard

## 2. Authentication & Profile
- `POST /api/v1/auth/register` — `{ email, username, password, display_name }` -> `201` with `access_token`, `refresh_token`, `user`
- `POST /api/v1/auth/login` — `{ email | username, password }` -> `200` with JWT tokens + roles + plan
- `POST /api/v1/auth/refresh` — `{ refresh_token }` -> `200` with fresh `access_token`
- `POST /api/v1/auth/logout` — Revokes active JWT `jti`
- `GET /api/v1/me` — Returns `user`, `profile`, `settings`, `subscription`
- `PATCH /api/v1/me/profile` — Update `display_name`, `bio`, `avatar_url`, `is_public`, `show_recently_played`, `private_listening`
- `PATCH /api/v1/me/settings` — Update `theme`, `audio_quality`, `download_quality`, `explicit_filter`, `crossfade_sec`, `gapless`, `car_mode`, `notifications_enabled`

## 3. Home & Discovery
- `GET /api/v1/home` — Greeting, featured banners, recently played, made for you, trending songs, top charts, popular artists, new releases, albums, genres
- `GET /api/v1/search?q=&type=all|songs|artists|albums|playlists|podcasts|users|lyrics&sort=relevance|popular|newest&explicit=true|false&page=1&limit=20`
- `GET /api/v1/search/suggestions?q=` — Autocomplete suggestions
- `GET /api/v1/search/trending` — Trending queries & top songs
- `GET /api/v1/search/history` | `DELETE /api/v1/search/history`

## 4. Songs, Lyrics, Artists, Albums & Podcasts
- `GET /api/v1/songs?page=1&limit=20`
- `GET /api/v1/songs/{id}` — Song details, credits, parsed synced lyrics
- `GET /api/v1/songs/{id}/lyrics` — Timestamped LRC lines + static text
- `GET /api/v1/songs/{id}/similar` — Similar tracks
- `GET /api/v1/artists/{id}` & `GET /api/v1/artists/{id}/radio`
- `GET /api/v1/albums/{id}`
- `GET /api/v1/podcasts?category=` & `GET /api/v1/podcasts/{id}`

## 5. Playlists & Library
- `GET /api/v1/playlists` | `POST /api/v1/playlists`
- `GET /api/v1/playlists/{id}` | `PATCH /api/v1/playlists/{id}` | `DELETE /api/v1/playlists/{id}`
- `POST /api/v1/playlists/{id}/songs` — `{ song_id }`
- `DELETE /api/v1/playlists/{id}/songs/{song_id}`
- `PUT /api/v1/playlists/{id}/reorder` — `{ song_ids: [...] }`
- `GET /api/v1/likes` | `POST /api/v1/likes/{song_id}` | `DELETE /api/v1/likes/{song_id}`

## 6. Playback, Queue, Connect Handoff, AI Recommendations & Stats
- `POST /api/v1/history` — `{ song_id, ms_played, completed, skipped }`
- `GET /api/v1/history`
- `GET /api/v1/queue?device_id=` | `PUT /api/v1/queue` — `{ device_id, song_ids }`
- `GET /api/v1/sessions` | `POST /api/v1/sessions` — Multi-device Spotify Connect-style playback handoff
- `GET /api/v1/stats/recap` — Total plays, total minutes, streak days, top songs/artists/genres
- `GET /api/v1/recommendations?mood=&activity=&limit=10` — Discover Weekly, Daily Mix, Mood Picks, Taste Profile
- `POST /api/v1/recommendations/feedback` — `{ song_id, action: "like"|"skip"|"save"|"dislike" }`

## 7. Social, Sharing, Downloads & Notifications
- `GET /api/v1/follows` | `POST /api/v1/follows` | `DELETE /api/v1/follows`
- `GET /api/v1/users/{username}` — Public profile + playlists + recently played (respecting privacy flags)
- `GET /api/v1/social/feed` — Friend activity feed
- `GET /api/v1/share/{song|album|playlist|artist|podcast}/{id}` — Web URL, QR payload, deep link
- `GET /api/v1/downloads` | `POST /api/v1/downloads` (DRM & tier gated) | `DELETE /api/v1/downloads/{song_id}`
- `GET /api/v1/notifications` | `POST /api/v1/notifications/{id}/read`
- `POST /api/v1/reports` — `{ target_type, target_id, reason }`

## 8. Billing & Subscriptions
- `GET /api/v1/billing/plans`
- `GET /api/v1/billing/subscription`
- `POST /api/v1/billing/subscribe` — `{ plan, payment_method }`
- `POST /api/v1/billing/cancel`
- `POST /api/v1/billing/webhook` — Verified via `X-TopMusic-Signature` HMAC-SHA256 header

## 9. Admin Dashboard APIs (RBAC: `admin` / `moderator` / `content_editor`)
- `GET /api/v1/admin/analytics`
- `GET /api/v1/admin/users` | `PATCH /api/v1/admin/users/{id}`
- `POST /api/v1/admin/songs` | `DELETE /api/v1/admin/songs/{id}`
- `GET /api/v1/admin/reports` | `PATCH /api/v1/admin/reports/{id}`
- `GET /api/v1/admin/banners` | `POST /api/v1/admin/banners`
- `POST /api/v1/admin/notifications/broadcast`
