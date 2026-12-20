# TopMusic — build plan aur architecture

Aapke master prompt (17 phase) ka realistic technical plan. Ye document developer ya AI coding tool
ko dene ke liye hai — isme kya banana hai, kis order me, aur kis stack par.

## 1. Sach pehle

Poora Spotify-level app (backend + payments + podcasts + admin + social) ek team ke liye 6-12 mahine
ka kaam hai. Ek hi baar me sab banane ki koshish karne se kuch bhi theek se nahi banta. Isliye phase
wise jao — har phase ke baad app chalti rahe, toota na ho.

## 2. Stack (jo is project me already hai)

| Layer | Choice | Kyun |
|---|---|---|
| UI | Kotlin + Jetpack Compose + Material 3 | modern, fast, aapke demo me laga hua hai |
| Playback | AndroidX Media3 (ExoPlayer) | gapless, background, notification controls |
| Song source | `kotlinYtmusicScraper` (YouTube Music) | free, unlimited catalog, search + stream |
| Local DB | Room | library, downloads, history |
| Settings | DataStore | preferences |
| Images | Coil 3 | album art |
| Downloads | OkHttp + WorkManager | background downloads, retry |
| Backend (phase 8+) | Ktor ya Node/NestJS + PostgreSQL | auth, sync, playlists |
| Auth | JWT + refresh token | standard, simple |
| Payments (phase 12) | Razorpay / Google Play Billing | India ke liye Razorpay aasaan |
| Admin panel | Next.js + same REST API | web dashboard |

## 3. Phase roadmap (kaam ka asli order)

**Phase 0 — Foundation (1 hafta)**
- Gradle setup (ho gaya), theme, navigation, error/loading states ka pattern.

**Phase 1 — Search + Play (1-2 hafte)** ← demo me ready
- Search screen, results list, ExoPlayer playback, mini player, notification controls.

**Phase 2 — Player full screen (1 hafta)**
- Full-screen player, seek bar, queue, shuffle/repeat, sleep timer, speed, equalizer
  (`android.media.audiofx.Equalizer`), lock-screen controls (`MediaSessionService`).

**Phase 3 — Library + Playlists (1-2 hafte)**
- Room tables: songs, playlists, playlist_songs, likes, history. Create/edit/delete, drag reorder.

**Phase 4 — Download manager (1 hafta)** ← demo me basic version
- WorkManager queue, pause/resume, quality choice, storage screen, offline playback, smart downloads.

**Phase 5 — Home feed (1 hafta)**
- YouTube Music ke `browse` / `newRelease` / `moodAndGenres` se sections: trending, new releases,
  moods, charts. Caching taaki har open par network na maange.

**Phase 6 — Artist/Album screens (1 hafta)**
- `artist()`, `album()`, `playlist()` calls already engine me hain.

**Phase 7 — Lyrics (3-4 din)**
- SimpMusic ka `lyricsService` module, ya LRCLIB API. Synced lyrics ke liye timestamp parse.

**Phase 8 — Backend + auth (2-3 hafte)**
- Ktor/Postgres, JWT, user profile, library sync, cross-device playlists.

**Phase 9 — Recommendations (2 hafte)**
- Pehle rule-based: history + likes + skips se score. Baad me embedding-based (sentence-transformers)
  similar songs. "Discover Weekly" = weekly job jo top genres se playlist banaye.

**Phase 10 — Social (2 hafte)**
- Follow, activity feed, collaborative playlists, share links (deep link `topmusic://song/<id>`).

**Phase 11 — Podcasts (1-2 hafte)**
- Engine me podcast models already hain (`SearchResult.listPodcast`).

**Phase 12 — Premium + payments (2 hafte)**
- Play Billing ya Razorpay, subscription table, feature gating, receipt verification server par.

**Phase 13 — Admin panel (2 hafte)**
- Next.js dashboard: users, songs, playlists, reports, revenue, featured content.

**Phase 14 — Polish (2 hafte)**
- Android Auto, widgets, casting, car mode, accessibility, yearly recap (Wrapped).

## 4. Database schema (PostgreSQL — backend)

```sql
users            (id uuid pk, email unique, password_hash, created_at)
user_profiles    (user_id fk, display_name, avatar_url, bio, is_public bool)
artists          (id text pk, name, bio, image_url, verified bool)
albums           (id text pk, artist_id fk, title, artwork_url, release_date, credits jsonb)
songs            (id text pk, title, artist_id fk, album_id fk, duration_sec,
                  thumbnail, explicit bool, source text default 'youtube')
genres           (id serial pk, name unique)
song_genres      (song_id fk, genre_id fk, primary key(song_id, genre_id))
playlists        (id uuid pk, owner_id fk, title, description, cover_url,
                  is_public bool, is_collaborative bool, created_at)
playlist_songs   (playlist_id fk, song_id fk, position int, added_by fk,
                  primary key(playlist_id, song_id))
likes            (user_id fk, song_id fk, created_at, primary key(user_id, song_id))
follows          (follower_id fk, target_type text, target_id text, primary key(...))
listening_history(id bigserial pk, user_id fk, song_id fk, played_at, ms_played int, completed bool)
playback_sessions(id uuid pk, user_id fk, device_id, started_at, ended_at, position_ms)
queue            (user_id fk, device_id, position int, song_id fk)
downloads        (user_id fk, song_id fk, quality text, size_bytes, downloaded_at)
subscriptions    (id uuid pk, user_id fk, plan text, status text,
                  current_period_end, provider_ref text)
payments         (id uuid pk, subscription_id fk, amount_inr int, status, receipt jsonb)
podcasts         (id text pk, title, author, image_url, category)
episodes         (id text pk, podcast_id fk, title, audio_url, duration_sec, published_at)
notifications    (id uuid pk, user_id fk, type, payload jsonb, read bool, created_at)
user_settings    (user_id fk pk, theme, audio_quality, download_quality, explicit_filter bool)
reports          (id uuid pk, reporter_id fk, target_type, target_id, reason, status)
admin_roles      (user_id fk, role text, primary key(user_id, role))
```

Indexes: `listening_history(user_id, played_at desc)`, `songs(title gin)`,
`playlist_songs(playlist_id, position)`, `likes(user_id)`.

## 5. REST API (v1)

```
POST   /auth/register            POST /auth/login           POST /auth/refresh
GET    /me                       PATCH /me                  GET  /me/settings

GET    /home                     GET  /search?q=&type=
GET    /songs/:id                GET  /songs/:id/stream     GET  /songs/:id/lyrics
GET    /artists/:id              GET  /albums/:id           GET  /playlists/:id

GET    /me/playlists             POST /me/playlists
PATCH  /me/playlists/:id         DELETE /me/playlists/:id
POST   /me/playlists/:id/songs   DELETE /me/playlists/:id/songs/:songId
POST   /me/likes                 DELETE /me/likes/:songId
POST   /me/history               GET  /me/history

GET    /me/downloads             POST /me/downloads         DELETE /me/downloads/:songId
GET    /recommendations/discover GET  /recommendations/daily-mix

GET    /users/:id                POST /users/:id/follow     DELETE /users/:id/follow
GET    /feed                     GET  /podcasts             GET  /podcasts/:id

POST   /billing/subscribe        POST /billing/webhook      GET  /billing/history
GET    /admin/stats              GET  /admin/users          PATCH /admin/users/:id
GET    /admin/reports            POST /admin/featured
```

Rules: JWT (15 min) + refresh (30 din), rate limit 60 req/min per user, pagination
`?limit=20&cursor=...`, sab errors `{ "error": { "code": ..., "message": ... } }` format me.

## 6. Security checklist

- Passwords: bcrypt/argon2, kabhi plain nahi.
- Token phone par EncryptedSharedPreferences me.
- Stream URL ko server se proxy karo (URL kabhi client me hardcode na ho).
- Payment webhook ka signature verify karo.
- Explicit content filter server side.
- Crash reporting: Firebase Crashlytics ya Sentry.

## 7. Legal — ye zaroor padho

YouTube Music ka content YouTube ki Terms of Service ke under aata hai. Personal use ke liye
client banana theek hai (SimpMusic, Metrolist, InnerTune aise hi hain), par **downloads ka
redistribution aur commercial streaming app illegal hai**. App ko Play Store par daalne se pehle
content licensing ka hisaab karo — warna app remove ho jayegi. Ye legal advice nahi hai.
