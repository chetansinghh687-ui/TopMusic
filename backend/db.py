"""TopMusic Backend — Complete 22-Table Relational SQLite Database + Indexes + Seed."""

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from security import hash_password

DEFAULT_DB_PATH = os.environ.get(
    "TOPMUSIC_DB_PATH", str(Path(__file__).resolve().parent / "topmusic.db")
)

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    avatar_url TEXT DEFAULT '',
    bio TEXT DEFAULT '',
    is_public INTEGER NOT NULL DEFAULT 1,
    show_recently_played INTEGER NOT NULL DEFAULT 1,
    private_listening INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS artists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    bio TEXT DEFAULT '',
    image_url TEXT DEFAULT '',
    verified INTEGER NOT NULL DEFAULT 1,
    monthly_listeners INTEGER NOT NULL DEFAULT 0,
    followers_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS albums (
    id TEXT PRIMARY KEY,
    artist_id TEXT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    artwork_url TEXT DEFAULT '',
    release_date TEXT NOT NULL,
    credits_json TEXT DEFAULT '{}',
    popularity INTEGER NOT NULL DEFAULT 50
);

CREATE TABLE IF NOT EXISTS genres (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    color_hex TEXT DEFAULT '#1DB954'
);

CREATE TABLE IF NOT EXISTS songs (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    artist_id TEXT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    album_id TEXT REFERENCES albums(id) ON DELETE SET NULL,
    genre_id INTEGER REFERENCES genres(id) ON DELETE SET NULL,
    duration_sec INTEGER NOT NULL DEFAULT 180,
    thumbnail TEXT DEFAULT '',
    audio_url TEXT DEFAULT '',
    explicit INTEGER NOT NULL DEFAULT 0,
    licensed_download INTEGER NOT NULL DEFAULT 1,
    play_count INTEGER NOT NULL DEFAULT 0,
    lyrics_lrc TEXT DEFAULT '',
    credits_json TEXT DEFAULT '{}',
    source TEXT NOT NULL DEFAULT 'youtube',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS playlists (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    cover_url TEXT DEFAULT '',
    is_public INTEGER NOT NULL DEFAULT 1,
    is_collaborative INTEGER NOT NULL DEFAULT 0,
    is_smart INTEGER NOT NULL DEFAULT 0,
    smart_rule TEXT DEFAULT '',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS playlist_songs (
    playlist_id TEXT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    song_id TEXT NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    added_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (playlist_id, song_id)
);

CREATE TABLE IF NOT EXISTS likes (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    song_id TEXT NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, song_id)
);

CREATE TABLE IF NOT EXISTS follows (
    follower_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_type TEXT NOT NULL CHECK(target_type IN ('user','artist','playlist','podcast')),
    target_id TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (follower_id, target_type, target_id)
);

CREATE TABLE IF NOT EXISTS listening_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    song_id TEXT NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    played_at INTEGER NOT NULL,
    ms_played INTEGER NOT NULL DEFAULT 0,
    completed INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS playback_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL,
    device_name TEXT NOT NULL DEFAULT 'Android Phone',
    song_id TEXT REFERENCES songs(id) ON DELETE SET NULL,
    position_ms INTEGER NOT NULL DEFAULT 0,
    is_playing INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL DEFAULT 'default',
    position INTEGER NOT NULL,
    song_id TEXT NOT NULL REFERENCES songs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS downloads (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    song_id TEXT NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    quality TEXT NOT NULL DEFAULT 'high',
    size_bytes INTEGER NOT NULL DEFAULT 0,
    downloaded_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, song_id)
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan TEXT NOT NULL CHECK(plan IN ('free','premium_monthly','premium_annual','family')),
    status TEXT NOT NULL CHECK(status IN ('active','cancelled','expired','past_due')),
    current_period_end INTEGER NOT NULL,
    provider_ref TEXT DEFAULT '',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    subscription_id TEXT NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount_inr INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('succeeded','pending','failed','refunded')),
    receipt_json TEXT DEFAULT '{}',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS podcasts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT DEFAULT '',
    image_url TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    podcast_id TEXT NOT NULL REFERENCES podcasts(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    audio_url TEXT DEFAULT '',
    duration_sec INTEGER NOT NULL DEFAULT 1200,
    published_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    payload_json TEXT DEFAULT '{}',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    theme TEXT NOT NULL DEFAULT 'dark',
    audio_quality TEXT NOT NULL DEFAULT 'high',
    download_quality TEXT NOT NULL DEFAULT 'high',
    explicit_filter INTEGER NOT NULL DEFAULT 0,
    crossfade_sec INTEGER NOT NULL DEFAULT 0,
    gapless INTEGER NOT NULL DEFAULT 1,
    car_mode INTEGER NOT NULL DEFAULT 0,
    notifications_enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    reporter_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','reviewed','resolved','dismissed')),
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_roles (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK(role IN ('admin','moderator','content_editor')),
    PRIMARY KEY (user_id, role)
);

CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    searched_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS featured_banners (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_user_time ON listening_history(user_id, played_at DESC);
CREATE INDEX IF NOT EXISTS idx_songs_title ON songs(title);
CREATE INDEX IF NOT EXISTS idx_songs_artist ON songs(artist_id);
CREATE INDEX IF NOT EXISTS idx_playlist_songs_pos ON playlist_songs(playlist_id, position);
CREATE INDEX IF NOT EXISTS idx_likes_user ON likes(user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at DESC);
"""


def get_conn(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = get_conn(db_path)
    conn.executescript(SCHEMA_SQL)
    _seed_initial_data(conn)
    conn.commit()
    return conn


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    now = int(time.time())
    if conn.execute("SELECT COUNT(*) FROM genres").fetchone()[0] > 0:
        return

    genres = [
        ("Bollywood & Hindi", "#1DB954"),
        ("Indie & Acoustic", "#E13300"),
        ("Lo-Fi & Chill", "#503750"),
        ("Punjabi Beats", "#E8115B"),
        ("Devotional & Classical", "#F59B23"),
        ("Workout & EDM", "#1E3264"),
        ("Podcasts & Tech", "#0D73EC"),
    ]
    conn.executemany("INSERT INTO genres(name, color_hex) VALUES (?, ?)", genres)

    # Seed Admin + Demo Listener accounts
    admin_id = "usr_admin_01"
    conn.execute(
        "INSERT INTO users(id, email, username, password_hash, created_at) VALUES (?,?,?,?,?)",
        (admin_id, "admin@topmusic.app", "admin", hash_password("Admin@12345"), now),
    )
    conn.execute(
        "INSERT INTO user_profiles(user_id, display_name, bio) VALUES (?,?,?)",
        (admin_id, "TopMusic Admin", "Platform Administrator"),
    )
    conn.execute("INSERT INTO user_settings(user_id) VALUES (?)", (admin_id,))
    conn.execute("INSERT INTO admin_roles(user_id, role) VALUES (?, 'admin')", (admin_id,))

    # Artists (licensed / CC catalog metadata + YouTube Music bridge ready)
    artists = [
        ("art_01", "Aarav Sen", "Indie acoustic & Bollywood fusion composer from Jaipur.", "", 1, 1420000, 310000),
        ("art_02", "Meera Kapoor", "Classical-electronic vocalist blending ragas with ambient beats.", "", 1, 980000, 215000),
        ("art_03", "Rohan Beats", "High-energy Punjabi & workout producer.", "", 1, 2150000, 540000),
        ("art_04", "Kavi & The Drift", "Late-night lo-fi & study instrumental collective.", "", 1, 760000, 148000),
    ]
    conn.executemany(
        "INSERT INTO artists(id, name, bio, image_url, verified, monthly_listeners, followers_count) VALUES (?,?,?,?,?,?,?)",
        artists,
    )

    albums = [
        ("alb_01", "art_01", "Jaipur Twilight", "", "2026-08-14", json.dumps({"producer": "Aarav Sen", "label": "TopMusic Indie"}), 92),
        ("alb_02", "art_02", "Monsoon Ragas", "", "2026-06-02", json.dumps({"producer": "Meera Kapoor", "label": "Swar Collective"}), 88),
        ("alb_03", "art_03", "Midnight Highway", "", "2026-10-20", json.dumps({"producer": "Rohan Beats", "label": "Pulse Records"}), 95),
        ("alb_04", "art_04", "Rainy Desk Sessions", "", "2026-09-05", json.dumps({"producer": "Kavi", "label": "Lo-Fi India"}), 84),
    ]
    conn.executemany(
        "INSERT INTO albums(id, artist_id, title, artwork_url, release_date, credits_json, popularity) VALUES (?,?,?,?,?,?,?)",
        albums,
    )

    lrc_sample = "[00:00.00]Raat ke chaand mein khoyi hai dhun\n[00:08.50]Hawaon mein gungunaaye tera naam\n[00:16.00]Chal pade hum naye safar ki oar\n[00:24.20]Har kadam pe sangeet ka ujala"
    songs = [
        ("trk_01", "Shaam-e-Jaipur", "art_01", "alb_01", 1, 214, "", "", 0, 1, 48200, lrc_sample, json.dumps({"writer": "Aarav Sen", "producer": "Aarav Sen"}), "catalog", now - 86400 * 10),
        ("trk_02", "Baarish Ki Dhun", "art_02", "alb_02", 5, 242, "", "", 0, 1, 39100, lrc_sample, json.dumps({"writer": "Meera Kapoor", "producer": "Meera Kapoor"}), "catalog", now - 86400 * 8),
        ("trk_03", "Highway Drift", "art_03", "alb_03", 4, 198, "", "", 0, 1, 91400, lrc_sample, json.dumps({"writer": "Rohan Beats", "producer": "Rohan Beats"}), "catalog", now - 86400 * 5),
        ("trk_04", "Focus Rain 108", "art_04", "alb_04", 3, 176, "", "", 0, 1, 62300, "", json.dumps({"writer": "Kavi", "producer": "Kavi"}), "catalog", now - 86400 * 3),
        ("trk_05", "Morning Sprint", "art_03", "alb_03", 6, 189, "", "", 0, 1, 74500, lrc_sample, json.dumps({"writer": "Rohan Beats", "producer": "Rohan Beats"}), "catalog", now - 86400 * 2),
        ("trk_06", "Sitar & Clouds", "art_02", "alb_02", 2, 231, "", "", 0, 1, 31900, lrc_sample, json.dumps({"writer": "Meera Kapoor", "producer": "Meera Kapoor"}), "catalog", now - 86400 * 1),
    ]
    conn.executemany(
        """INSERT INTO songs(id, title, artist_id, album_id, genre_id, duration_sec, thumbnail, audio_url,
           explicit, licensed_download, play_count, lyrics_lrc, credits_json, source, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        songs,
    )

    # Seed Featured Playlist
    pl_id = "pl_featured_01"
    conn.execute(
        "INSERT INTO playlists(id, owner_id, title, description, is_public, is_smart, smart_rule, created_at) VALUES (?,?,?,?,1,1,'trending',?)",
        (pl_id, admin_id, "TopMusic India Top 50", "Fresh trending hits and editorial picks.", now),
    )
    for idx, sid in enumerate(["trk_03", "trk_05", "trk_04", "trk_01", "trk_02", "trk_06"]):
        conn.execute(
            "INSERT INTO playlist_songs(playlist_id, song_id, position, added_by, added_at) VALUES (?,?,?,?,?)",
            (pl_id, sid, idx, admin_id, now),
        )

    # Podcasts & Episodes
    conn.execute(
        "INSERT INTO podcasts(id, title, author, category, description) VALUES (?,?,?,?,?)",
        ("pod_01", "Code & Creators India", "TopMusic Originals", "Technology", "Deep dives into mobile engineering, indie apps, and AI."),
    )
    conn.execute(
        "INSERT INTO episodes(id, podcast_id, title, description, duration_sec, published_at) VALUES (?,?,?,?,?,?)",
        ("ep_01", "pod_01", "Building Scalable Music Platforms", "Architecture, ExoPlayer, caching, and recommendations.", 1840, now - 86400 * 4),
    )

    conn.execute(
        "INSERT INTO featured_banners(id, title, subtitle, target_type, target_id, active, created_at) VALUES (?,?,?,?,?,1,?)",
        ("ban_01", "Midnight Highway — Out Now", "Stream Rohan Beats' latest album in HD audio", "album", "alb_03", now),
    )
