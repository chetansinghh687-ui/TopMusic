"""TopMusic Backend — Full-Stack Production REST API Server (Phases 1-16).

Zero external dependencies (Python 3.11 stdlib + SQLite).
Run with: python3 backend/server.py
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from db import DEFAULT_DB_PATH, init_db
from security import (
    ACCESS_TTL_SEC,
    REFRESH_TTL_SEC,
    SlidingWindowRateLimiter,
    create_jwt,
    hash_password,
    verify_jwt,
    verify_password,
    verify_webhook_signature,
)

logging.basicConfig(
    level=os.environ.get("TOPMUSIC_LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("topmusic")

PLANS = {
    "free": {
        "id": "free",
        "name": "TopMusic Free",
        "price_inr": 0,
        "interval": "forever",
        "features": [
            "Ad-supported streaming",
            "Standard audio quality (128 kbps)",
            "Online streaming & playlists",
            "Limited offline cache",
        ],
    },
    "premium_monthly": {
        "id": "premium_monthly",
        "name": "TopMusic Premium Monthly",
        "price_inr": 119,
        "interval": "month",
        "features": [
            "Ad-free listening",
            "High & Lossless audio quality (up to 320 kbps)",
            "Unlimited licensed offline downloads",
            "Unlimited skips & on-demand playback",
            "5-band Equalizer, Crossfade & Connect handoff",
        ],
    },
    "premium_annual": {
        "id": "premium_annual",
        "name": "TopMusic Premium Annual",
        "price_inr": 1189,
        "interval": "year",
        "features": [
            "All Premium Monthly benefits",
            "Save 17% annually",
            "Priority new releases & AI DJ mixes",
        ],
    },
    "family": {
        "id": "family",
        "name": "TopMusic Family (Up to 6 Accounts)",
        "price_inr": 179,
        "interval": "month",
        "features": [
            "6 separate Premium accounts",
            "Explicit content & parental controls",
            "Family Mix collaborative playlist",
        ],
    },
}

LRC_LINE_RE = re.compile(r"^\[(\d{2}):(\d{2})(?:\.(\d{2,3}))?\](.*)$")


def parse_lrc(lrc_text: str) -> List[Dict[str, Any]]:
    lines: List[Dict[str, Any]] = []
    for raw in (lrc_text or "").splitlines():
        m = LRC_LINE_RE.match(raw.strip())
        if m:
            mins, secs, frac, text = m.groups()
            ms = int(mins) * 60_000 + int(secs) * 1_000
            if frac:
                ms += int(frac.ljust(3, "0")[:3])
            lines.append({"time_ms": ms, "text": text.strip()})
    return lines


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


class TopMusicAppState:
    def __init__(self, db_path: str = DEFAULT_DB_PATH, rate_limit: Optional[int] = None):
        self.db_path = db_path
        self.conn = init_db(db_path)
        self.lock = threading.RLock()
        self.revoked_jtis: set[str] = set()
        self.rate_limiter = SlidingWindowRateLimiter(
            max_requests=rate_limit if rate_limit is not None else int(os.environ.get("TOPMUSIC_RATE_LIMIT_PER_MIN", "120"))
        )
        self.admin_html_path = Path(__file__).resolve().parent.parent / "admin" / "index.html"

    def close(self) -> None:
        with self.lock:
            self.conn.close()


def enrich_songs(conn: sqlite3.Connection, song_rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    out = []
    for r in song_rows:
        d = dict(r)
        if "credits_json" in d:
            try:
                d["credits"] = json.loads(d["credits_json"] or "{}")
            except Exception:
                d["credits"] = {}
        out.append(d)
    return out


def fetch_songs_query(conn: sqlite3.Connection, where: str = "", params: Tuple[Any, ...] = (), order: str = "s.play_count DESC", limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
    sql = f"""
        SELECT s.*, a.name AS artist_name, a.verified AS artist_verified,
               al.title AS album_title, al.artwork_url AS album_artwork,
               g.name AS genre_name, g.color_hex AS genre_color
        FROM songs s
        JOIN artists a ON a.id = s.artist_id
        LEFT JOIN albums al ON al.id = s.album_id
        LEFT JOIN genres g ON g.id = s.genre_id
        {where}
        ORDER BY {order}
        LIMIT ? OFFSET ?
    """
    rows = conn.execute(sql, (*params, limit, offset)).fetchall()
    return enrich_songs(conn, rows)


def get_user_plan(conn: sqlite3.Connection, user_id: str) -> str:
    row = conn.execute(
        "SELECT plan FROM subscriptions WHERE user_id=? AND status='active' ORDER BY created_at DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    return row["plan"] if row else "free"


def get_user_roles(conn: sqlite3.Connection, user_id: str) -> List[str]:
    rows = conn.execute("SELECT role FROM admin_roles WHERE user_id=?", (user_id,)).fetchall()
    return [r["role"] for r in rows]


def compute_recommendations(conn: sqlite3.Connection, user_id: str, mood: str = "", activity: str = "", limit: int = 10) -> Dict[str, Any]:
    likes = {r["song_id"] for r in conn.execute("SELECT song_id FROM likes WHERE user_id=?", (user_id,)).fetchall()}
    followed_artists = {
        r["target_id"]
        for r in conn.execute(
            "SELECT target_id FROM follows WHERE follower_id=? AND target_type='artist'", (user_id,)
        ).fetchall()
    }
    history_rows = conn.execute(
        "SELECT song_id, completed, skipped, ms_played FROM listening_history WHERE user_id=? ORDER BY played_at DESC LIMIT 100",
        (user_id,),
    ).fetchall()

    song_signals: Dict[str, float] = {}
    genre_affinity: Dict[int, float] = {}
    all_songs = fetch_songs_query(conn, limit=200, offset=0)
    song_map = {s["id"]: s for s in all_songs}

    for h in history_rows:
        sid = h["song_id"]
        delta = 3.0 if h["completed"] else (1.0 if h["ms_played"] >= 30_000 else 0.0)
        if h["skipped"]:
            delta -= 3.5
        song_signals[sid] = song_signals.get(sid, 0.0) + delta
        s = song_map.get(sid)
        if s and s.get("genre_id") is not None:
            genre_affinity[s["genre_id"]] = genre_affinity.get(s["genre_id"], 0.0) + delta

    for sid in likes:
        song_signals[sid] = song_signals.get(sid, 0.0) + 5.0
        s = song_map.get(sid)
        if s and s.get("genre_id") is not None:
            genre_affinity[s["genre_id"]] = genre_affinity.get(s["genre_id"], 0.0) + 4.0

    mood_l = (mood or "").strip().lower()
    act_l = (activity or "").strip().lower()
    mood_keywords = {
        "chill": ["lo-fi", "chill", "rain", "acoustic", "indie"],
        "focus": ["lo-fi", "focus", "rain", "classical"],
        "workout": ["workout", "edm", "punjabi", "sprint", "highway"],
        "romantic": ["bollywood", "hindi", "jaipur", "baarish"],
        "devotional": ["devotional", "classical", "raga", "sitar"],
    }
    target_terms = set(mood_keywords.get(mood_l, [])) | set(mood_keywords.get(act_l, []))
    if mood_l and not mood_keywords.get(mood_l):
        target_terms.add(mood_l)
    if act_l and not mood_keywords.get(act_l):
        target_terms.add(act_l)

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for s in all_songs:
        score = (s["play_count"] / 50_000.0) + song_signals.get(s["id"], 0.0)
        if s.get("genre_id") in genre_affinity:
            score += genre_affinity[s["genre_id"]] * 0.6
        if s["artist_id"] in followed_artists:
            score += 4.0
        haystack = f"{s['title']} {s.get('genre_name','')} {s.get('artist_name','')}".lower()
        for term in target_terms:
            if term in haystack:
                score += 6.0
        scored.append((round(score, 2), {**s, "recommendation_score": round(score, 2)}))

    scored.sort(key=lambda x: x[0], reverse=True)
    ranked = [item for _, item in scored[:limit]]

    # Build top genre taste profile
    genre_names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM genres").fetchall()}
    top_genres = sorted(
        [{"genre": genre_names.get(gid, "Other"), "affinity": round(val, 2)} for gid, val in genre_affinity.items() if val > 0],
        key=lambda x: x["affinity"],
        reverse=True,
    )[:5]

    return {
        "discover_weekly": [s for s in ranked if s["id"] not in likes][:limit] or ranked[:limit],
        "daily_mix": ranked[:limit],
        "mood_picks": ranked[: min(6, limit)],
        "taste_profile": {
            "top_genres": top_genres,
            "liked_count": len(likes),
            "followed_artists_count": len(followed_artists),
        },
    }


def make_handler(state: TopMusicAppState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            log.info("%s - %s", self.address_string(), fmt % args)

        def _send_json(self, code: int, payload: Any, extra_headers: Optional[Dict[str, str]] = None) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-TopMusic-Signature")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, code: int, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_raw_body(self) -> bytes:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return b""
            if length > 2_000_000:
                raise ValueError("Payload too large")
            return self.rfile.read(length)

        def _read_json(self) -> Dict[str, Any]:
            raw = self._read_raw_body()
            if not raw:
                return {}
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            return data

        def _auth_user(self, required: bool = True) -> Optional[Dict[str, Any]]:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                if required:
                    self._send_json(401, {"error": "Missing or invalid Authorization header"})
                return None
            token = auth[7:].strip()
            claims = verify_jwt(token)
            if not claims or claims.get("type") != "access" or claims.get("jti") in state.revoked_jtis:
                if required:
                    self._send_json(401, {"error": "Invalid or expired token"})
                return None
            with state.lock:
                user = state.conn.execute(
                    "SELECT id, email, username, is_active, created_at FROM users WHERE id=?",
                    (claims["sub"],),
                ).fetchone()
                if not user or not user["is_active"]:
                    if required:
                        self._send_json(403, {"error": "Account disabled or not found"})
                    return None
                u = dict(user)
                u["roles"] = get_user_roles(state.conn, u["id"])
                u["plan"] = get_user_plan(state.conn, u["id"])
                u["jti"] = claims["jti"]
                return u

        def _require_admin(self) -> Optional[Dict[str, Any]]:
            user = self._auth_user(required=True)
            if not user:
                return None
            if not any(r in ("admin", "moderator", "content_editor") for r in user["roles"]):
                self._send_json(403, {"error": "Admin privileges required"})
                return None
            return user

        def _check_rate_limit(self) -> bool:
            client_ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
            allowed, retry = state.rate_limiter.allow(client_ip)
            if not allowed:
                self._send_json(429, {"error": "Rate limit exceeded", "retry_after_sec": retry}, {"Retry-After": str(retry)})
                return False
            return True

        def do_OPTIONS(self) -> None:
            self._send_json(204, {})

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PUT(self) -> None:
            self._dispatch("PUT")

        def do_PATCH(self) -> None:
            self._dispatch("PATCH")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

        def _dispatch(self, method: str) -> None:
            if not self._check_rate_limit():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}

            try:
                # Static Admin Dashboard
                if method == "GET" and path in ("/", "/admin"):
                    if state.admin_html_path.exists():
                        self._send_html(200, state.admin_html_path.read_text(encoding="utf-8"))
                    else:
                        self._send_json(200, {"service": "TopMusic API", "status": "ok"})
                    return

                if method == "GET" and path == "/health":
                    self._send_json(200, {"status": "ok", "service": "topmusic-api", "version": "1.0.0", "timestamp": int(time.time())})
                    return

                # ---------------- AUTH ----------------
                if method == "POST" and path == "/api/v1/auth/register":
                    self._handle_register()
                    return
                if method == "POST" and path == "/api/v1/auth/login":
                    self._handle_login()
                    return
                if method == "POST" and path == "/api/v1/auth/refresh":
                    self._handle_refresh()
                    return
                if method == "POST" and path == "/api/v1/auth/logout":
                    user = self._auth_user(True)
                    if not user:
                        return
                    state.revoked_jtis.add(user["jti"])
                    self._send_json(200, {"status": "logged_out"})
                    return

                # ---------------- ME / PROFILE / SETTINGS ----------------
                if method == "GET" and path == "/api/v1/me":
                    self._handle_me()
                    return
                if method == "PATCH" and path == "/api/v1/me/profile":
                    self._handle_update_profile()
                    return
                if method == "PATCH" and path == "/api/v1/me/settings":
                    self._handle_update_settings()
                    return

                # ---------------- HOME (PHASE 1) ----------------
                if method == "GET" and path == "/api/v1/home":
                    self._handle_home()
                    return

                # ---------------- SEARCH (PHASE 3) ----------------
                if method == "GET" and path == "/api/v1/search":
                    self._handle_search(qs)
                    return
                if method == "GET" and path == "/api/v1/search/suggestions":
                    self._handle_search_suggestions(qs)
                    return
                if method == "GET" and path == "/api/v1/search/trending":
                    self._handle_search_trending()
                    return
                if path == "/api/v1/search/history":
                    self._handle_search_history(method)
                    return

                # ---------------- SONGS & LYRICS (PHASE 2 & 8) ----------------
                if method == "GET" and path == "/api/v1/songs":
                    page = max(1, int(qs.get("page", "1")))
                    limit = min(50, max(1, int(qs.get("limit", "20"))))
                    with state.lock:
                        songs = fetch_songs_query(state.conn, limit=limit, offset=(page - 1) * limit)
                    self._send_json(200, {"page": page, "limit": limit, "items": songs})
                    return
                m = re.match(r"^/api/v1/songs/([^/]+)$", path)
                if method == "GET" and m:
                    self._handle_song_detail(m.group(1))
                    return
                m = re.match(r"^/api/v1/songs/([^/]+)/lyrics$", path)
                if method == "GET" and m:
                    self._handle_song_lyrics(m.group(1))
                    return
                m = re.match(r"^/api/v1/songs/([^/]+)/similar$", path)
                if method == "GET" and m:
                    self._handle_song_similar(m.group(1))
                    return

                # ---------------- ARTISTS & ALBUMS (PHASE 5) ----------------
                m = re.match(r"^/api/v1/artists/([^/]+)$", path)
                if method == "GET" and m:
                    self._handle_artist_detail(m.group(1))
                    return
                m = re.match(r"^/api/v1/artists/([^/]+)/radio$", path)
                if method == "GET" and m:
                    self._handle_artist_radio(m.group(1))
                    return
                m = re.match(r"^/api/v1/albums/([^/]+)$", path)
                if method == "GET" and m:
                    self._handle_album_detail(m.group(1))
                    return

                # ---------------- PLAYLISTS (PHASE 4) ----------------
                if path == "/api/v1/playlists":
                    if method == "GET":
                        self._handle_list_playlists()
                        return
                    if method == "POST":
                        self._handle_create_playlist()
                        return
                m = re.match(r"^/api/v1/playlists/([^/]+)$", path)
                if m:
                    pid = m.group(1)
                    if method == "GET":
                        self._handle_get_playlist(pid)
                        return
                    if method == "PATCH":
                        self._handle_update_playlist(pid)
                        return
                    if method == "DELETE":
                        self._handle_delete_playlist(pid)
                        return
                m = re.match(r"^/api/v1/playlists/([^/]+)/songs$", path)
                if method == "POST" and m:
                    self._handle_add_playlist_song(m.group(1))
                    return
                m = re.match(r"^/api/v1/playlists/([^/]+)/songs/([^/]+)$", path)
                if method == "DELETE" and m:
                    self._handle_remove_playlist_song(m.group(1), m.group(2))
                    return
                m = re.match(r"^/api/v1/playlists/([^/]+)/reorder$", path)
                if method == "PUT" and m:
                    self._handle_reorder_playlist(m.group(1))
                    return

                # ---------------- LIKES & FOLLOWS & SOCIAL (PHASE 7) ----------------
                if method == "GET" and path == "/api/v1/likes":
                    self._handle_list_likes()
                    return
                m = re.match(r"^/api/v1/likes/([^/]+)$", path)
                if m and method in ("POST", "DELETE"):
                    self._handle_toggle_like(m.group(1), method == "POST")
                    return
                if path == "/api/v1/follows":
                    self._handle_follows(method)
                    return
                m = re.match(r"^/api/v1/users/([^/]+)$", path)
                if method == "GET" and m:
                    self._handle_public_user(m.group(1))
                    return
                if method == "GET" and path == "/api/v1/social/feed":
                    self._handle_social_feed()
                    return
                m = re.match(r"^/api/v1/share/([^/]+)/([^/]+)$", path)
                if method == "GET" and m:
                    self._handle_share_link(m.group(1), m.group(2))
                    return

                # ---------------- HISTORY, QUEUE, SESSIONS & STATS (PHASE 2 & 14) ----------------
                if path == "/api/v1/history":
                    self._handle_history(method)
                    return
                if path == "/api/v1/queue":
                    self._handle_queue(method, qs)
                    return
                if path == "/api/v1/sessions":
                    self._handle_sessions(method)
                    return
                if method == "GET" and path == "/api/v1/stats/recap":
                    self._handle_stats_recap()
                    return

                # ---------------- AI RECOMMENDATIONS (PHASE 6) ----------------
                if method == "GET" and path == "/api/v1/recommendations":
                    self._handle_recommendations(qs)
                    return
                if method == "POST" and path == "/api/v1/recommendations/feedback":
                    self._handle_recommendation_feedback()
                    return

                # ---------------- PODCASTS (PHASE 9) ----------------
                if method == "GET" and path == "/api/v1/podcasts":
                    self._handle_list_podcasts(qs)
                    return
                m = re.match(r"^/api/v1/podcasts/([^/]+)$", path)
                if method == "GET" and m:
                    self._handle_podcast_detail(m.group(1))
                    return

                # ---------------- DOWNLOADS (PHASE 10) ----------------
                if path == "/api/v1/downloads":
                    self._handle_downloads(method)
                    return
                m = re.match(r"^/api/v1/downloads/([^/]+)$", path)
                if method == "DELETE" and m:
                    self._handle_delete_download(m.group(1))
                    return

                # ---------------- NOTIFICATIONS (PHASE 11) ----------------
                if method == "GET" and path == "/api/v1/notifications":
                    self._handle_list_notifications()
                    return
                m = re.match(r"^/api/v1/notifications/([^/]+)/read$", path)
                if method == "POST" and m:
                    self._handle_read_notification(m.group(1))
                    return

                # ---------------- PREMIUM & BILLING (PHASE 12) ----------------
                if method == "GET" and path == "/api/v1/billing/plans":
                    self._send_json(200, {"plans": list(PLANS.values())})
                    return
                if method == "GET" and path == "/api/v1/billing/subscription":
                    self._handle_get_subscription()
                    return
                if method == "POST" and path == "/api/v1/billing/subscribe":
                    self._handle_subscribe()
                    return
                if method == "POST" and path == "/api/v1/billing/cancel":
                    self._handle_cancel_subscription()
                    return
                if method == "POST" and path == "/api/v1/billing/webhook":
                    self._handle_billing_webhook()
                    return

                # ---------------- REPORTS ----------------
                if method == "POST" and path == "/api/v1/reports":
                    self._handle_create_report()
                    return

                # ---------------- ADMIN DASHBOARD (PHASE 13) ----------------
                if method == "GET" and path == "/api/v1/admin/analytics":
                    self._handle_admin_analytics()
                    return
                if method == "GET" and path == "/api/v1/admin/users":
                    self._handle_admin_list_users()
                    return
                m = re.match(r"^/api/v1/admin/users/([^/]+)$", path)
                if method == "PATCH" and m:
                    self._handle_admin_update_user(m.group(1))
                    return
                if method == "POST" and path == "/api/v1/admin/songs":
                    self._handle_admin_create_song()
                    return
                m = re.match(r"^/api/v1/admin/songs/([^/]+)$", path)
                if method == "DELETE" and m:
                    self._handle_admin_delete_song(m.group(1))
                    return
                if method == "GET" and path == "/api/v1/admin/reports":
                    self._handle_admin_list_reports()
                    return
                m = re.match(r"^/api/v1/admin/reports/([^/]+)$", path)
                if method == "PATCH" and m:
                    self._handle_admin_update_report(m.group(1))
                    return
                if path == "/api/v1/admin/banners":
                    self._handle_admin_banners(method)
                    return
                if method == "POST" and path == "/api/v1/admin/notifications/broadcast":
                    self._handle_admin_broadcast()
                    return

                self._send_json(404, {"error": f"Route not found: {method} {path}"})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON body"})
            except sqlite3.IntegrityError as exc:
                self._send_json(409, {"error": f"Conflict: {exc}"})
            except Exception as exc:
                log.exception("Unhandled error on %s %s", method, path)
                self._send_json(500, {"error": "Internal server error", "detail": str(exc)})

        # ======================== HANDLER IMPLEMENTATIONS ========================

        def _handle_register(self) -> None:
            data = self._read_json()
            email = (data.get("email") or "").strip().lower()
            username = (data.get("username") or "").strip().lower()
            password = data.get("password") or ""
            display_name = (data.get("display_name") or username).strip()

            if not email or "@" not in email:
                raise ValueError("Valid email is required")
            if not re.match(r"^[a-z0-9_]{3,24}$", username):
                raise ValueError("Username must be 3-24 alphanumeric/underscore characters")
            if len(password) < 8:
                raise ValueError("Password must be at least 8 characters")

            uid = f"usr_{uuid.uuid4().hex[:12]}"
            now = int(time.time())
            with state.lock:
                state.conn.execute(
                    "INSERT INTO users(id, email, username, password_hash, created_at) VALUES (?,?,?,?,?)",
                    (uid, email, username, hash_password(password), now),
                )
                state.conn.execute(
                    "INSERT INTO user_profiles(user_id, display_name) VALUES (?,?)",
                    (uid, display_name),
                )
                state.conn.execute("INSERT INTO user_settings(user_id) VALUES (?)", (uid,))
                state.conn.execute(
                    "INSERT INTO subscriptions(id, user_id, plan, status, current_period_end, created_at) VALUES (?,?,?,?,?,?)",
                    (f"sub_{uuid.uuid4().hex[:10]}", uid, "free", "active", now + 86400 * 3650, now),
                )
                state.conn.execute(
                    "INSERT INTO notifications(id, user_id, type, title, body, created_at) VALUES (?,?,?,?,?,?)",
                    (f"ntf_{uuid.uuid4().hex[:10]}", uid, "welcome", "Welcome to TopMusic!", "Explore trending Hindi, Indie & Lo-Fi mixes.", now),
                )
                state.conn.commit()

            access = create_jwt({"sub": uid, "type": "access"}, ACCESS_TTL_SEC)
            refresh = create_jwt({"sub": uid, "type": "refresh"}, REFRESH_TTL_SEC)
            self._send_json(
                201,
                {
                    "access_token": access,
                    "refresh_token": refresh,
                    "expires_in": ACCESS_TTL_SEC,
                    "user": {"id": uid, "email": email, "username": username, "display_name": display_name, "plan": "free", "roles": []},
                },
            )

        def _handle_login(self) -> None:
            data = self._read_json()
            ident = (data.get("email") or data.get("username") or "").strip().lower()
            password = data.get("password") or ""
            with state.lock:
                row = state.conn.execute(
                    "SELECT id, email, username, password_hash, is_active FROM users WHERE email=? OR username=?",
                    (ident, ident),
                ).fetchone()
                if not row or not verify_password(password, row["password_hash"]):
                    self._send_json(401, {"error": "Invalid credentials"})
                    return
                if not row["is_active"]:
                    self._send_json(403, {"error": "Account is suspended"})
                    return
                prof = state.conn.execute("SELECT display_name FROM user_profiles WHERE user_id=?", (row["id"],)).fetchone()
                roles = get_user_roles(state.conn, row["id"])
                plan = get_user_plan(state.conn, row["id"])

            access = create_jwt({"sub": row["id"], "type": "access"}, ACCESS_TTL_SEC)
            refresh = create_jwt({"sub": row["id"], "type": "refresh"}, REFRESH_TTL_SEC)
            self._send_json(
                200,
                {
                    "access_token": access,
                    "refresh_token": refresh,
                    "expires_in": ACCESS_TTL_SEC,
                    "user": {
                        "id": row["id"],
                        "email": row["email"],
                        "username": row["username"],
                        "display_name": prof["display_name"] if prof else row["username"],
                        "plan": plan,
                        "roles": roles,
                    },
                },
            )

        def _handle_refresh(self) -> None:
            data = self._read_json()
            claims = verify_jwt(data.get("refresh_token") or "")
            if not claims or claims.get("type") != "refresh":
                self._send_json(401, {"error": "Invalid or expired refresh token"})
                return
            access = create_jwt({"sub": claims["sub"], "type": "access"}, ACCESS_TTL_SEC)
            self._send_json(200, {"access_token": access, "expires_in": ACCESS_TTL_SEC})

        def _handle_me(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                profile = row_to_dict(state.conn.execute("SELECT * FROM user_profiles WHERE user_id=?", (user["id"],)).fetchone())
                settings = row_to_dict(state.conn.execute("SELECT * FROM user_settings WHERE user_id=?", (user["id"],)).fetchone())
                sub = row_to_dict(
                    state.conn.execute(
                        "SELECT * FROM subscriptions WHERE user_id=? ORDER BY created_at DESC LIMIT 1", (user["id"],)
                    ).fetchone()
                )
            self._send_json(200, {"user": user, "profile": profile, "settings": settings, "subscription": sub})

        def _handle_update_profile(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            allowed = ["display_name", "avatar_url", "bio", "is_public", "show_recently_played", "private_listening"]
            updates = {k: data[k] for k in allowed if k in data}
            if not updates:
                raise ValueError("No valid profile fields supplied")
            sets = ", ".join(f"{k}=?" for k in updates)
            with state.lock:
                state.conn.execute(f"UPDATE user_profiles SET {sets} WHERE user_id=?", (*updates.values(), user["id"]))
                state.conn.commit()
                prof = row_to_dict(state.conn.execute("SELECT * FROM user_profiles WHERE user_id=?", (user["id"],)).fetchone())
            self._send_json(200, {"profile": prof})

        def _handle_update_settings(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            allowed = [
                "theme", "audio_quality", "download_quality", "explicit_filter",
                "crossfade_sec", "gapless", "car_mode", "notifications_enabled",
            ]
            updates = {k: data[k] for k in allowed if k in data}
            if not updates:
                raise ValueError("No valid settings fields supplied")
            sets = ", ".join(f"{k}=?" for k in updates)
            with state.lock:
                state.conn.execute(f"UPDATE user_settings SET {sets} WHERE user_id=?", (*updates.values(), user["id"]))
                state.conn.commit()
                st = row_to_dict(state.conn.execute("SELECT * FROM user_settings WHERE user_id=?", (user["id"],)).fetchone())
            self._send_json(200, {"settings": st})

        def _handle_home(self) -> None:
            user = self._auth_user(False)
            hour = time.localtime().tm_hour
            greeting = "Good morning" if hour < 12 else ("Good afternoon" if hour < 17 else "Good evening")
            with state.lock:
                trending = fetch_songs_query(state.conn, order="s.play_count DESC", limit=10)
                new_releases = fetch_songs_query(state.conn, order="s.created_at DESC", limit=10)
                artists = rows_to_list(state.conn.execute("SELECT * FROM artists ORDER BY monthly_listeners DESC LIMIT 10").fetchall())
                albums = rows_to_list(
                    state.conn.execute(
                        "SELECT al.*, a.name AS artist_name FROM albums al JOIN artists a ON a.id=al.artist_id ORDER BY al.popularity DESC LIMIT 10"
                    ).fetchall()
                )
                genres = rows_to_list(state.conn.execute("SELECT * FROM genres ORDER BY id").fetchall())
                banners = rows_to_list(state.conn.execute("SELECT * FROM featured_banners WHERE active=1 ORDER BY created_at DESC").fetchall())
                recently_played: List[Dict[str, Any]] = []
                made_for_you: List[Dict[str, Any]] = []
                if user:
                    recent_ids = [
                        r["song_id"]
                        for r in state.conn.execute(
                            "SELECT DISTINCT song_id FROM listening_history WHERE user_id=? ORDER BY played_at DESC LIMIT 8",
                            (user["id"],),
                        ).fetchall()
                    ]
                    if recent_ids:
                        placeholders = ",".join("?" for _ in recent_ids)
                        recently_played = fetch_songs_query(state.conn, f"WHERE s.id IN ({placeholders})", tuple(recent_ids), limit=8)
                    made_for_you = compute_recommendations(state.conn, user["id"], limit=6)["daily_mix"]

            self._send_json(
                200,
                {
                    "greeting": greeting,
                    "featured_banners": banners,
                    "recently_played": recently_played,
                    "made_for_you": made_for_you or trending[:6],
                    "trending_songs": trending,
                    "top_charts": trending[:5],
                    "popular_artists": artists,
                    "new_releases": new_releases,
                    "recommended_albums": albums,
                    "genres": genres,
                },
            )

        def _handle_search(self, qs: Dict[str, str]) -> None:
            q = (qs.get("q") or "").strip()
            search_type = (qs.get("type") or "all").lower()
            sort = (qs.get("sort") or "relevance").lower()
            allow_explicit = qs.get("explicit", "true").lower() != "false"
            page = max(1, int(qs.get("page", "1")))
            limit = min(50, max(1, int(qs.get("limit", "20"))))
            offset = (page - 1) * limit
            like = f"%{q}%"
            order_sql = "s.created_at DESC" if sort == "newest" else "s.play_count DESC"

            user = self._auth_user(False)
            with state.lock:
                if user and q:
                    state.conn.execute(
                        "INSERT INTO search_history(user_id, query, searched_at) VALUES (?,?,?)",
                        (user["id"], q, int(time.time())),
                    )
                    state.conn.commit()

                res: Dict[str, Any] = {"query": q, "type": search_type, "page": page}
                exp_clause = "" if allow_explicit else " AND s.explicit = 0"
                if search_type in ("all", "songs"):
                    res["songs"] = fetch_songs_query(
                        state.conn,
                        f"WHERE (s.title LIKE ? OR a.name LIKE ? OR g.name LIKE ?){exp_clause}",
                        (like, like, like),
                        order=order_sql,
                        limit=limit,
                        offset=offset,
                    )
                if search_type in ("all", "lyrics"):
                    res["lyrics_matches"] = fetch_songs_query(
                        state.conn,
                        f"WHERE s.lyrics_lrc LIKE ?{exp_clause}",
                        (like,),
                        order=order_sql,
                        limit=limit,
                        offset=offset,
                    )
                if search_type in ("all", "artists"):
                    res["artists"] = rows_to_list(
                        state.conn.execute(
                            "SELECT * FROM artists WHERE name LIKE ? OR bio LIKE ? ORDER BY monthly_listeners DESC LIMIT ? OFFSET ?",
                            (like, like, limit, offset),
                        ).fetchall()
                    )
                if search_type in ("all", "albums"):
                    res["albums"] = rows_to_list(
                        state.conn.execute(
                            "SELECT al.*, a.name AS artist_name FROM albums al JOIN artists a ON a.id=al.artist_id WHERE al.title LIKE ? OR a.name LIKE ? LIMIT ? OFFSET ?",
                            (like, like, limit, offset),
                        ).fetchall()
                    )
                if search_type in ("all", "playlists"):
                    res["playlists"] = rows_to_list(
                        state.conn.execute(
                            "SELECT * FROM playlists WHERE is_public=1 AND (title LIKE ? OR description LIKE ?) LIMIT ? OFFSET ?",
                            (like, like, limit, offset),
                        ).fetchall()
                    )
                if search_type in ("all", "podcasts"):
                    res["podcasts"] = rows_to_list(
                        state.conn.execute(
                            "SELECT * FROM podcasts WHERE title LIKE ? OR author LIKE ? OR category LIKE ? LIMIT ? OFFSET ?",
                            (like, like, like, limit, offset),
                        ).fetchall()
                    )
                if search_type in ("all", "users"):
                    res["users"] = rows_to_list(
                        state.conn.execute(
                            """SELECT u.id, u.username, p.display_name, p.avatar_url
                               FROM users u JOIN user_profiles p ON p.user_id=u.id
                               WHERE p.is_public=1 AND (u.username LIKE ? OR p.display_name LIKE ?) LIMIT ? OFFSET ?""",
                            (like, like, limit, offset),
                        ).fetchall()
                    )
            self._send_json(200, res)

        def _handle_search_suggestions(self, qs: Dict[str, str]) -> None:
            q = (qs.get("q") or "").strip()
            like = f"%{q}%"
            with state.lock:
                s_titles = [r["title"] for r in state.conn.execute("SELECT title FROM songs WHERE title LIKE ? LIMIT 5", (like,)).fetchall()]
                a_names = [r["name"] for r in state.conn.execute("SELECT name FROM artists WHERE name LIKE ? LIMIT 4", (like,)).fetchall()]
                g_names = [r["name"] for r in state.conn.execute("SELECT name FROM genres WHERE name LIKE ? LIMIT 3", (like,)).fetchall()]
            self._send_json(200, {"suggestions": list(dict.fromkeys(s_titles + a_names + g_names))})

        def _handle_search_trending(self) -> None:
            with state.lock:
                top_q = [
                    r["query"]
                    for r in state.conn.execute(
                        "SELECT query, COUNT(*) c FROM search_history GROUP BY query ORDER BY c DESC LIMIT 6"
                    ).fetchall()
                ]
                top_s = [r["title"] for r in state.conn.execute("SELECT title FROM songs ORDER BY play_count DESC LIMIT 6").fetchall()]
            self._send_json(200, {"trending": list(dict.fromkeys(top_q + top_s))[:8]})

        def _handle_search_history(self, method: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if method == "DELETE":
                    state.conn.execute("DELETE FROM search_history WHERE user_id=?", (user["id"],))
                    state.conn.commit()
                    self._send_json(200, {"cleared": True})
                    return
                rows = rows_to_list(
                    state.conn.execute(
                        "SELECT query, MAX(searched_at) AS searched_at FROM search_history WHERE user_id=? GROUP BY query ORDER BY searched_at DESC LIMIT 15",
                        (user["id"],),
                    ).fetchall()
                )
            self._send_json(200, {"history": rows})

        def _handle_song_detail(self, song_id: str) -> None:
            with state.lock:
                items = fetch_songs_query(state.conn, "WHERE s.id=?", (song_id,), limit=1)
            if not items:
                self._send_json(404, {"error": "Song not found"})
                return
            song = items[0]
            song["synced_lyrics"] = parse_lrc(song.get("lyrics_lrc", ""))
            self._send_json(200, song)

        def _handle_song_lyrics(self, song_id: str) -> None:
            with state.lock:
                row = state.conn.execute("SELECT id, title, lyrics_lrc FROM songs WHERE id=?", (song_id,)).fetchone()
            if not row:
                self._send_json(404, {"error": "Song not found"})
                return
            synced = parse_lrc(row["lyrics_lrc"] or "")
            static = "\n".join(line["text"] for line in synced) if synced else (row["lyrics_lrc"] or "")
            self._send_json(200, {"song_id": song_id, "title": row["title"], "synced": synced, "static": static})

        def _handle_song_similar(self, song_id: str) -> None:
            with state.lock:
                row = state.conn.execute("SELECT genre_id, artist_id FROM songs WHERE id=?", (song_id,)).fetchone()
                if not row:
                    self._send_json(404, {"error": "Song not found"})
                    return
                similar = fetch_songs_query(
                    state.conn,
                    "WHERE s.id != ? AND (s.genre_id = ? OR s.artist_id = ?)",
                    (song_id, row["genre_id"], row["artist_id"]),
                    limit=10,
                )
                if not similar:
                    similar = fetch_songs_query(state.conn, "WHERE s.id != ?", (song_id,), limit=6)
            self._send_json(200, {"items": similar})

        def _handle_artist_detail(self, artist_id: str) -> None:
            with state.lock:
                artist = row_to_dict(state.conn.execute("SELECT * FROM artists WHERE id=?", (artist_id,)).fetchone())
                if not artist:
                    self._send_json(404, {"error": "Artist not found"})
                    return
                songs = fetch_songs_query(state.conn, "WHERE s.artist_id=?", (artist_id,), limit=20)
                albums = rows_to_list(state.conn.execute("SELECT * FROM albums WHERE artist_id=? ORDER BY release_date DESC", (artist_id,)).fetchall())
                similar = rows_to_list(state.conn.execute("SELECT * FROM artists WHERE id != ? ORDER BY monthly_listeners DESC LIMIT 4", (artist_id,)).fetchall())
            self._send_json(200, {"artist": artist, "popular_songs": songs, "albums": albums, "similar_artists": similar})

        def _handle_artist_radio(self, artist_id: str) -> None:
            with state.lock:
                artist_songs = fetch_songs_query(state.conn, "WHERE s.artist_id=?", (artist_id,), limit=5)
                other_songs = fetch_songs_query(state.conn, "WHERE s.artist_id != ?", (artist_id,), limit=10)
            self._send_json(200, {"artist_id": artist_id, "radio_queue": artist_songs + other_songs})

        def _handle_album_detail(self, album_id: str) -> None:
            with state.lock:
                alb = row_to_dict(
                    state.conn.execute(
                        "SELECT al.*, a.name AS artist_name FROM albums al JOIN artists a ON a.id=al.artist_id WHERE al.id=?",
                        (album_id,),
                    ).fetchone()
                )
                if not alb:
                    self._send_json(404, {"error": "Album not found"})
                    return
                alb["credits"] = json.loads(alb.get("credits_json") or "{}")
                tracks = fetch_songs_query(state.conn, "WHERE s.album_id=?", (album_id,), order="s.created_at ASC", limit=50)
            self._send_json(200, {"album": alb, "tracks": tracks})

        def _handle_list_playlists(self) -> None:
            user = self._auth_user(False)
            with state.lock:
                if user:
                    rows = rows_to_list(
                        state.conn.execute(
                            "SELECT * FROM playlists WHERE owner_id=? OR is_public=1 ORDER BY created_at DESC",
                            (user["id"],),
                        ).fetchall()
                    )
                else:
                    rows = rows_to_list(state.conn.execute("SELECT * FROM playlists WHERE is_public=1 ORDER BY created_at DESC").fetchall())
            self._send_json(200, {"playlists": rows})

        def _handle_create_playlist(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            title = (data.get("title") or "").strip()
            if not title:
                raise ValueError("Playlist title is required")
            pid = f"pl_{uuid.uuid4().hex[:10]}"
            now = int(time.time())
            with state.lock:
                state.conn.execute(
                    """INSERT INTO playlists(id, owner_id, title, description, cover_url, is_public, is_collaborative, is_smart, smart_rule, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        pid,
                        user["id"],
                        title,
                        data.get("description", ""),
                        data.get("cover_url", ""),
                        1 if data.get("is_public", True) else 0,
                        1 if data.get("is_collaborative", False) else 0,
                        1 if data.get("is_smart", False) else 0,
                        data.get("smart_rule", ""),
                        now,
                    ),
                )
                state.conn.commit()
                pl = row_to_dict(state.conn.execute("SELECT * FROM playlists WHERE id=?", (pid,)).fetchone())
            self._send_json(201, pl)

        def _handle_get_playlist(self, pid: str) -> None:
            user = self._auth_user(False)
            with state.lock:
                pl = row_to_dict(state.conn.execute("SELECT * FROM playlists WHERE id=?", (pid,)).fetchone())
                if not pl:
                    self._send_json(404, {"error": "Playlist not found"})
                    return
                if not pl["is_public"] and (not user or user["id"] != pl["owner_id"]):
                    self._send_json(403, {"error": "Private playlist"})
                    return
                rows = state.conn.execute(
                    """SELECT s.*, a.name AS artist_name, a.verified AS artist_verified,
                              al.title AS album_title, al.artwork_url AS album_artwork,
                              g.name AS genre_name, g.color_hex AS genre_color, ps.position
                       FROM playlist_songs ps
                       JOIN songs s ON s.id = ps.song_id
                       JOIN artists a ON a.id = s.artist_id
                       LEFT JOIN albums al ON al.id = s.album_id
                       LEFT JOIN genres g ON g.id = s.genre_id
                       WHERE ps.playlist_id=?
                       ORDER BY ps.position ASC""",
                    (pid,),
                ).fetchall()
                songs = enrich_songs(state.conn, rows)
            self._send_json(200, {"playlist": pl, "songs": songs})

        def _can_edit_playlist(self, pid: str, user_id: str) -> Optional[Dict[str, Any]]:
            pl = row_to_dict(state.conn.execute("SELECT * FROM playlists WHERE id=?", (pid,)).fetchone())
            if not pl:
                self._send_json(404, {"error": "Playlist not found"})
                return None
            if pl["owner_id"] != user_id and not pl["is_collaborative"]:
                self._send_json(403, {"error": "No permission to edit playlist"})
                return None
            return pl

        def _handle_update_playlist(self, pid: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            allowed = ["title", "description", "cover_url", "is_public", "is_collaborative"]
            updates = {k: data[k] for k in allowed if k in data}
            if not updates:
                raise ValueError("No valid fields to update")
            with state.lock:
                if not self._can_edit_playlist(pid, user["id"]):
                    return
                sets = ", ".join(f"{k}=?" for k in updates)
                state.conn.execute(f"UPDATE playlists SET {sets} WHERE id=?", (*updates.values(), pid))
                state.conn.commit()
                pl = row_to_dict(state.conn.execute("SELECT * FROM playlists WHERE id=?", (pid,)).fetchone())
            self._send_json(200, pl)

        def _handle_delete_playlist(self, pid: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                pl = state.conn.execute("SELECT owner_id FROM playlists WHERE id=?", (pid,)).fetchone()
                if not pl:
                    self._send_json(404, {"error": "Playlist not found"})
                    return
                if pl["owner_id"] != user["id"] and "admin" not in user["roles"]:
                    self._send_json(403, {"error": "Only the owner can delete this playlist"})
                    return
                state.conn.execute("DELETE FROM playlists WHERE id=?", (pid,))
                state.conn.commit()
            self._send_json(200, {"deleted": True, "id": pid})

        def _handle_add_playlist_song(self, pid: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            song_id = (data.get("song_id") or "").strip()
            if not song_id:
                raise ValueError("song_id is required")
            with state.lock:
                if not self._can_edit_playlist(pid, user["id"]):
                    return
                pos = state.conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM playlist_songs WHERE playlist_id=?", (pid,)).fetchone()[0]
                state.conn.execute(
                    "INSERT OR IGNORE INTO playlist_songs(playlist_id, song_id, position, added_by, added_at) VALUES (?,?,?,?,?)",
                    (pid, song_id, pos, user["id"], int(time.time())),
                )
                state.conn.commit()
            self._send_json(201, {"playlist_id": pid, "song_id": song_id, "position": pos})

        def _handle_remove_playlist_song(self, pid: str, song_id: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if not self._can_edit_playlist(pid, user["id"]):
                    return
                state.conn.execute("DELETE FROM playlist_songs WHERE playlist_id=? AND song_id=?", (pid, song_id))
                state.conn.commit()
            self._send_json(200, {"removed": True, "playlist_id": pid, "song_id": song_id})

        def _handle_reorder_playlist(self, pid: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            song_ids = data.get("song_ids")
            if not isinstance(song_ids, list):
                raise ValueError("song_ids list is required")
            with state.lock:
                if not self._can_edit_playlist(pid, user["id"]):
                    return
                for idx, sid in enumerate(song_ids):
                    state.conn.execute("UPDATE playlist_songs SET position=? WHERE playlist_id=? AND song_id=?", (idx, pid, sid))
                state.conn.commit()
            self._send_json(200, {"playlist_id": pid, "order": song_ids})

        def _handle_list_likes(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                rows = state.conn.execute(
                    """SELECT s.*, a.name AS artist_name, a.verified AS artist_verified,
                              al.title AS album_title, al.artwork_url AS album_artwork,
                              g.name AS genre_name, g.color_hex AS genre_color, l.created_at AS liked_at
                       FROM likes l
                       JOIN songs s ON s.id = l.song_id
                       JOIN artists a ON a.id = s.artist_id
                       LEFT JOIN albums al ON al.id = s.album_id
                       LEFT JOIN genres g ON g.id = s.genre_id
                       WHERE l.user_id=? ORDER BY l.created_at DESC""",
                    (user["id"],),
                ).fetchall()
                songs = enrich_songs(state.conn, rows)
            self._send_json(200, {"items": songs})

        def _handle_toggle_like(self, song_id: str, like: bool) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if like:
                    state.conn.execute(
                        "INSERT OR IGNORE INTO likes(user_id, song_id, created_at) VALUES (?,?,?)",
                        (user["id"], song_id, int(time.time())),
                    )
                else:
                    state.conn.execute("DELETE FROM likes WHERE user_id=? AND song_id=?", (user["id"], song_id))
                state.conn.commit()
            self._send_json(200, {"song_id": song_id, "liked": like})

        def _handle_follows(self, method: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if method == "GET":
                    rows = rows_to_list(state.conn.execute("SELECT * FROM follows WHERE follower_id=?", (user["id"],)).fetchall())
                    self._send_json(200, {"following": rows})
                    return
                data = self._read_json()
                ttype = data.get("target_type")
                tid = data.get("target_id")
                if ttype not in ("user", "artist", "playlist", "podcast") or not tid:
                    raise ValueError("Valid target_type and target_id required")
                if method == "POST":
                    state.conn.execute(
                        "INSERT OR IGNORE INTO follows(follower_id, target_type, target_id, created_at) VALUES (?,?,?,?)",
                        (user["id"], ttype, tid, int(time.time())),
                    )
                    if ttype == "artist":
                        state.conn.execute("UPDATE artists SET followers_count = followers_count + 1 WHERE id=?", (tid,))
                    if ttype == "user":
                        state.conn.execute(
                            "INSERT INTO notifications(id, user_id, type, title, body, created_at) VALUES (?,?,?,?,?,?)",
                            (f"ntf_{uuid.uuid4().hex[:10]}", tid, "follow", "New Follower", f"@{user['username']} started following you.", int(time.time())),
                        )
                    state.conn.commit()
                    self._send_json(201, {"following": True, "target_type": ttype, "target_id": tid})
                    return
                if method == "DELETE":
                    state.conn.execute(
                        "DELETE FROM follows WHERE follower_id=? AND target_type=? AND target_id=?",
                        (user["id"], ttype, tid),
                    )
                    state.conn.commit()
                    self._send_json(200, {"following": False})

        def _handle_public_user(self, username: str) -> None:
            with state.lock:
                row = state.conn.execute(
                    """SELECT u.id, u.username, u.created_at, p.display_name, p.avatar_url, p.bio,
                              p.is_public, p.show_recently_played, p.private_listening
                       FROM users u JOIN user_profiles p ON p.user_id=u.id WHERE u.username=?""",
                    (username.lower(),),
                ).fetchone()
                if not row:
                    self._send_json(404, {"error": "User not found"})
                    return
                if not row["is_public"]:
                    self._send_json(403, {"error": "Profile is private"})
                    return
                uid = row["id"]
                followers = state.conn.execute("SELECT COUNT(*) FROM follows WHERE target_type='user' AND target_id=?", (uid,)).fetchone()[0]
                following = state.conn.execute("SELECT COUNT(*) FROM follows WHERE follower_id=?", (uid,)).fetchone()[0]
                playlists = rows_to_list(state.conn.execute("SELECT * FROM playlists WHERE owner_id=? AND is_public=1", (uid,)).fetchall())
                recent = []
                if row["show_recently_played"] and not row["private_listening"]:
                    recent = rows_to_list(
                        state.conn.execute(
                            "SELECT h.song_id, s.title, a.name AS artist_name, h.played_at FROM listening_history h JOIN songs s ON s.id=h.song_id JOIN artists a ON a.id=s.artist_id WHERE h.user_id=? ORDER BY h.played_at DESC LIMIT 5",
                            (uid,),
                        ).fetchall()
                    )
            self._send_json(
                200,
                {
                    "user": dict(row),
                    "followers_count": followers,
                    "following_count": following,
                    "public_playlists": playlists,
                    "recently_played": recent,
                },
            )

        def _handle_social_feed(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                rows = rows_to_list(
                    state.conn.execute(
                        """SELECT u.username, p.display_name, s.id AS song_id, s.title AS song_title,
                                  a.name AS artist_name, h.played_at
                           FROM follows f
                           JOIN users u ON u.id = f.target_id
                           JOIN user_profiles p ON p.user_id = u.id
                           JOIN listening_history h ON h.user_id = u.id
                           JOIN songs s ON s.id = h.song_id
                           JOIN artists a ON a.id = s.artist_id
                           WHERE f.follower_id=? AND f.target_type='user' AND p.private_listening=0 AND p.show_recently_played=1
                           ORDER BY h.played_at DESC LIMIT 20""",
                        (user["id"],),
                    ).fetchall()
                )
            self._send_json(200, {"activity": rows})

        def _handle_share_link(self, target_type: str, target_id: str) -> None:
            if target_type not in ("song", "album", "playlist", "artist", "podcast"):
                raise ValueError("Unsupported share type")
            url = f"https://topmusic.app/{target_type}/{target_id}"
            self._send_json(200, {"url": url, "qr_payload": url, "deep_link": f"topmusic://{target_type}/{target_id}"})

        def _handle_history(self, method: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if method == "GET":
                    rows = rows_to_list(
                        state.conn.execute(
                            """SELECT h.*, s.title, a.name AS artist_name
                               FROM listening_history h JOIN songs s ON s.id=h.song_id JOIN artists a ON a.id=s.artist_id
                               WHERE h.user_id=? ORDER BY h.played_at DESC LIMIT 50""",
                            (user["id"],),
                        ).fetchall()
                    )
                    self._send_json(200, {"items": rows})
                    return
                if method == "POST":
                    data = self._read_json()
                    song_id = (data.get("song_id") or "").strip()
                    ms_played = int(data.get("ms_played") or 0)
                    completed = 1 if data.get("completed") else 0
                    skipped = 1 if data.get("skipped") else 0
                    if not song_id:
                        raise ValueError("song_id is required")
                    now = int(time.time())
                    state.conn.execute(
                        "INSERT INTO listening_history(user_id, song_id, played_at, ms_played, completed, skipped) VALUES (?,?,?,?,?,?)",
                        (user["id"], song_id, now, ms_played, completed, skipped),
                    )
                    if not skipped and ms_played >= 5_000:
                        state.conn.execute("UPDATE songs SET play_count = play_count + 1 WHERE id=?", (song_id,))
                    state.conn.commit()
                    self._send_json(201, {"recorded": True, "song_id": song_id})

        def _handle_queue(self, method: str, qs: Dict[str, str]) -> None:
            user = self._auth_user(True)
            if not user:
                return
            device_id = qs.get("device_id", "default")
            with state.lock:
                if method == "GET":
                    rows = state.conn.execute(
                        """SELECT s.*, a.name AS artist_name, a.verified AS artist_verified,
                                  al.title AS album_title, al.artwork_url AS album_artwork,
                                  g.name AS genre_name, g.color_hex AS genre_color, q.position
                           FROM queue q
                           JOIN songs s ON s.id=q.song_id
                           JOIN artists a ON a.id=s.artist_id
                           LEFT JOIN albums al ON al.id=s.album_id
                           LEFT JOIN genres g ON g.id=s.genre_id
                           WHERE q.user_id=? AND q.device_id=? ORDER BY q.position ASC""",
                        (user["id"], device_id),
                    ).fetchall()
                    self._send_json(200, {"device_id": device_id, "items": enrich_songs(state.conn, rows)})
                    return
                if method == "PUT":
                    data = self._read_json()
                    dev = data.get("device_id", device_id)
                    song_ids = data.get("song_ids")
                    if not isinstance(song_ids, list):
                        raise ValueError("song_ids list required")
                    state.conn.execute("DELETE FROM queue WHERE user_id=? AND device_id=?", (user["id"], dev))
                    for idx, sid in enumerate(song_ids):
                        state.conn.execute(
                            "INSERT INTO queue(user_id, device_id, position, song_id) VALUES (?,?,?,?)",
                            (user["id"], dev, idx, sid),
                        )
                    state.conn.commit()
                    self._send_json(200, {"device_id": dev, "count": len(song_ids)})

        def _handle_sessions(self, method: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if method == "GET":
                    rows = rows_to_list(
                        state.conn.execute(
                            "SELECT * FROM playback_sessions WHERE user_id=? ORDER BY updated_at DESC",
                            (user["id"],),
                        ).fetchall()
                    )
                    self._send_json(200, {"sessions": rows})
                    return
                if method == "POST":
                    data = self._read_json()
                    dev_id = (data.get("device_id") or "android_primary").strip()
                    dev_name = (data.get("device_name") or "Android Phone").strip()
                    song_id = data.get("song_id")
                    pos_ms = int(data.get("position_ms") or 0)
                    is_playing = 1 if data.get("is_playing") else 0
                    now = int(time.time())
                    existing = state.conn.execute(
                        "SELECT id FROM playback_sessions WHERE user_id=? AND device_id=?",
                        (user["id"], dev_id),
                    ).fetchone()
                    if existing:
                        sid = existing["id"]
                        state.conn.execute(
                            "UPDATE playback_sessions SET device_name=?, song_id=?, position_ms=?, is_playing=?, updated_at=? WHERE id=?",
                            (dev_name, song_id, pos_ms, is_playing, now, sid),
                        )
                    else:
                        sid = f"ses_{uuid.uuid4().hex[:10]}"
                        state.conn.execute(
                            "INSERT INTO playback_sessions(id, user_id, device_id, device_name, song_id, position_ms, is_playing, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                            (sid, user["id"], dev_id, dev_name, song_id, pos_ms, is_playing, now),
                        )
                    state.conn.commit()
                    self._send_json(200, {"session_id": sid, "device_id": dev_id, "position_ms": pos_ms, "is_playing": bool(is_playing)})

        def _handle_stats_recap(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                totals = state.conn.execute(
                    "SELECT COUNT(*) AS plays, COALESCE(SUM(ms_played), 0) AS total_ms FROM listening_history WHERE user_id=?",
                    (user["id"],),
                ).fetchone()
                top_songs = rows_to_list(
                    state.conn.execute(
                        """SELECT s.id, s.title, a.name AS artist_name, COUNT(*) AS plays
                           FROM listening_history h JOIN songs s ON s.id=h.song_id JOIN artists a ON a.id=s.artist_id
                           WHERE h.user_id=? GROUP BY s.id ORDER BY plays DESC LIMIT 5""",
                        (user["id"],),
                    ).fetchall()
                )
                top_artists = rows_to_list(
                    state.conn.execute(
                        """SELECT a.id, a.name, COUNT(*) AS plays
                           FROM listening_history h JOIN songs s ON s.id=h.song_id JOIN artists a ON a.id=s.artist_id
                           WHERE h.user_id=? GROUP BY a.id ORDER BY plays DESC LIMIT 5""",
                        (user["id"],),
                    ).fetchall()
                )
                top_genres = rows_to_list(
                    state.conn.execute(
                        """SELECT g.name, COUNT(*) AS plays
                           FROM listening_history h JOIN songs s ON s.id=h.song_id JOIN genres g ON g.id=s.genre_id
                           WHERE h.user_id=? GROUP BY g.id ORDER BY plays DESC LIMIT 5""",
                        (user["id"],),
                    ).fetchall()
                )
                days = state.conn.execute(
                    "SELECT COUNT(DISTINCT date(played_at, 'unixepoch')) FROM listening_history WHERE user_id=?",
                    (user["id"],),
                ).fetchone()[0]
            self._send_json(
                200,
                {
                    "total_plays": totals["plays"],
                    "total_minutes": round(totals["total_ms"] / 60_000.0, 1),
                    "listening_streak_days": days,
                    "top_songs": top_songs,
                    "top_artists": top_artists,
                    "top_genres": top_genres,
                },
            )

        def _handle_recommendations(self, qs: Dict[str, str]) -> None:
            user = self._auth_user(True)
            if not user:
                return
            mood = qs.get("mood", "")
            activity = qs.get("activity", "")
            limit = min(30, max(1, int(qs.get("limit", "10"))))
            with state.lock:
                data = compute_recommendations(state.conn, user["id"], mood=mood, activity=activity, limit=limit)
            self._send_json(200, data)

        def _handle_recommendation_feedback(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            song_id = (data.get("song_id") or "").strip()
            action = (data.get("action") or "").lower()
            if not song_id or action not in ("like", "skip", "save", "dislike"):
                raise ValueError("song_id and action (like|skip|save|dislike) required")
            now = int(time.time())
            with state.lock:
                if action in ("like", "save"):
                    state.conn.execute("INSERT OR IGNORE INTO likes(user_id, song_id, created_at) VALUES (?,?,?)", (user["id"], song_id, now))
                else:
                    state.conn.execute(
                        "INSERT INTO listening_history(user_id, song_id, played_at, ms_played, completed, skipped) VALUES (?,?,?,2000,0,1)",
                        (user["id"], song_id, now),
                    )
                state.conn.commit()
            self._send_json(200, {"recorded": True, "song_id": song_id, "action": action})

        def _handle_list_podcasts(self, qs: Dict[str, str]) -> None:
            cat = (qs.get("category") or "").strip()
            with state.lock:
                if cat:
                    rows = rows_to_list(state.conn.execute("SELECT * FROM podcasts WHERE category LIKE ?", (f"%{cat}%",)).fetchall())
                else:
                    rows = rows_to_list(state.conn.execute("SELECT * FROM podcasts").fetchall())
            self._send_json(200, {"podcasts": rows})

        def _handle_podcast_detail(self, podcast_id: str) -> None:
            with state.lock:
                pod = row_to_dict(state.conn.execute("SELECT * FROM podcasts WHERE id=?", (podcast_id,)).fetchone())
                if not pod:
                    self._send_json(404, {"error": "Podcast not found"})
                    return
                eps = rows_to_list(state.conn.execute("SELECT * FROM episodes WHERE podcast_id=? ORDER BY published_at DESC", (podcast_id,)).fetchall())
            self._send_json(200, {"podcast": pod, "episodes": eps})

        def _handle_downloads(self, method: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                if method == "GET":
                    rows = rows_to_list(
                        state.conn.execute(
                            """SELECT d.*, s.title, a.name AS artist_name
                               FROM downloads d JOIN songs s ON s.id=d.song_id JOIN artists a ON a.id=s.artist_id
                               WHERE d.user_id=? ORDER BY d.downloaded_at DESC""",
                            (user["id"],),
                        ).fetchall()
                    )
                    total_bytes = sum(r["size_bytes"] for r in rows)
                    self._send_json(200, {"items": rows, "total_size_bytes": total_bytes})
                    return
                if method == "POST":
                    data = self._read_json()
                    song_id = (data.get("song_id") or "").strip()
                    quality = (data.get("quality") or "high").lower()
                    size_bytes = int(data.get("size_bytes") or 4_200_000)
                    song = state.conn.execute("SELECT id, licensed_download FROM songs WHERE id=?", (song_id,)).fetchone()
                    if not song:
                        self._send_json(404, {"error": "Song not found"})
                        return
                    if not song["licensed_download"]:
                        self._send_json(403, {"error": "Download not permitted by rights holder / DRM policy"})
                        return
                    if quality in ("very_high", "lossless") and user["plan"] == "free":
                        self._send_json(402, {"error": "Premium subscription required for high-resolution offline downloads"})
                        return
                    state.conn.execute(
                        "INSERT OR REPLACE INTO downloads(user_id, song_id, quality, size_bytes, downloaded_at) VALUES (?,?,?,?,?)",
                        (user["id"], song_id, quality, size_bytes, int(time.time())),
                    )
                    state.conn.commit()
                    self._send_json(201, {"downloaded": True, "song_id": song_id, "quality": quality})

        def _handle_delete_download(self, song_id: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                state.conn.execute("DELETE FROM downloads WHERE user_id=? AND song_id=?", (user["id"], song_id))
                state.conn.commit()
            self._send_json(200, {"removed": True, "song_id": song_id})

        def _handle_list_notifications(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                rows = rows_to_list(
                    state.conn.execute(
                        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
                        (user["id"],),
                    ).fetchall()
                )
            self._send_json(200, {"notifications": rows})

        def _handle_read_notification(self, ntf_id: str) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                state.conn.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (ntf_id, user["id"]))
                state.conn.commit()
            self._send_json(200, {"id": ntf_id, "is_read": True})

        def _handle_get_subscription(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            with state.lock:
                sub = row_to_dict(
                    state.conn.execute(
                        "SELECT * FROM subscriptions WHERE user_id=? ORDER BY created_at DESC LIMIT 1", (user["id"],)
                    ).fetchone()
                )
                payments = rows_to_list(
                    state.conn.execute("SELECT * FROM payments WHERE user_id=? ORDER BY created_at DESC LIMIT 20", (user["id"],)).fetchall()
                )
            self._send_json(200, {"subscription": sub, "billing_history": payments})

        def _handle_subscribe(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            plan = (data.get("plan") or "").strip()
            if plan not in PLANS:
                raise ValueError(f"Invalid plan. Choose from {list(PLANS.keys())}")
            now = int(time.time())
            period = 86400 * (365 if plan == "premium_annual" else 30)
            sub_id = f"sub_{uuid.uuid4().hex[:10]}"
            pay_id = f"pay_{uuid.uuid4().hex[:10]}"
            amount = PLANS[plan]["price_inr"]
            with state.lock:
                state.conn.execute("UPDATE subscriptions SET status='cancelled' WHERE user_id=? AND status='active'", (user["id"],))
                state.conn.execute(
                    "INSERT INTO subscriptions(id, user_id, plan, status, current_period_end, provider_ref, created_at) VALUES (?,?,?,?,?,?,?)",
                    (sub_id, user["id"], plan, "active", now + period, data.get("provider_ref", "rzp_live_sim"), now),
                )
                if amount > 0:
                    state.conn.execute(
                        "INSERT INTO payments(id, subscription_id, user_id, amount_inr, status, receipt_json, created_at) VALUES (?,?,?,?,?,?,?)",
                        (pay_id, sub_id, user["id"], amount, "succeeded", json.dumps({"method": data.get("payment_method", "upi")}), now),
                    )
                state.conn.execute(
                    "INSERT INTO notifications(id, user_id, type, title, body, created_at) VALUES (?,?,?,?,?,?)",
                    (f"ntf_{uuid.uuid4().hex[:10]}", user["id"], "subscription", "Plan Updated", f"You are now on {PLANS[plan]['name']}.", now),
                )
                state.conn.commit()
            self._send_json(201, {"subscription_id": sub_id, "plan": plan, "status": "active", "amount_inr": amount})

        def _handle_cancel_subscription(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            now = int(time.time())
            with state.lock:
                state.conn.execute("UPDATE subscriptions SET status='cancelled' WHERE user_id=? AND status='active'", (user["id"],))
                state.conn.execute(
                    "INSERT INTO subscriptions(id, user_id, plan, status, current_period_end, created_at) VALUES (?,?,?,?,?,?)",
                    (f"sub_{uuid.uuid4().hex[:10]}", user["id"], "free", "active", now + 86400 * 3650, now),
                )
                state.conn.commit()
            self._send_json(200, {"status": "cancelled", "current_plan": "free"})

        def _handle_billing_webhook(self) -> None:
            raw = self._read_raw_body()
            sig = self.headers.get("X-TopMusic-Signature", "")
            if not verify_webhook_signature(raw, sig):
                self._send_json(401, {"error": "Invalid webhook signature"})
                return
            event = json.loads(raw.decode("utf-8"))
            etype = event.get("event")
            if etype == "payment.refunded" and event.get("payment_id"):
                with state.lock:
                    state.conn.execute("UPDATE payments SET status='refunded' WHERE id=?", (event["payment_id"],))
                    state.conn.commit()
            self._send_json(200, {"received": True, "event": etype})

        def _handle_create_report(self) -> None:
            user = self._auth_user(True)
            if not user:
                return
            data = self._read_json()
            ttype = (data.get("target_type") or "").strip()
            tid = (data.get("target_id") or "").strip()
            reason = (data.get("reason") or "").strip()
            if not ttype or not tid or not reason:
                raise ValueError("target_type, target_id, and reason are required")
            rid = f"rep_{uuid.uuid4().hex[:10]}"
            with state.lock:
                state.conn.execute(
                    "INSERT INTO reports(id, reporter_id, target_type, target_id, reason, status, created_at) VALUES (?,?,?,?,?,'open',?)",
                    (rid, user["id"], ttype, tid, reason, int(time.time())),
                )
                state.conn.commit()
            self._send_json(201, {"id": rid, "status": "open"})

        # ======================== ADMIN HANDLERS ========================

        def _handle_admin_analytics(self) -> None:
            if not self._require_admin():
                return
            with state.lock:
                total_users = state.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                active_users = state.conn.execute("SELECT COUNT(*) FROM users WHERE is_active=1").fetchone()[0]
                total_streams = state.conn.execute("SELECT COALESCE(SUM(play_count), 0) FROM songs").fetchone()[0]
                total_revenue = state.conn.execute("SELECT COALESCE(SUM(amount_inr), 0) FROM payments WHERE status='succeeded'").fetchone()[0]
                active_premium = state.conn.execute("SELECT COUNT(*) FROM subscriptions WHERE status='active' AND plan != 'free'").fetchone()[0]
                open_reports = state.conn.execute("SELECT COUNT(*) FROM reports WHERE status='open'").fetchone()[0]
                popular_songs = fetch_songs_query(state.conn, order="s.play_count DESC", limit=5)
                popular_artists = rows_to_list(state.conn.execute("SELECT * FROM artists ORDER BY monthly_listeners DESC LIMIT 5").fetchall())
            self._send_json(
                200,
                {
                    "total_users": total_users,
                    "active_users": active_users,
                    "total_streams": total_streams,
                    "total_revenue_inr": total_revenue,
                    "active_premium": active_premium,
                    "open_reports": open_reports,
                    "popular_songs": popular_songs,
                    "popular_artists": popular_artists,
                },
            )

        def _handle_admin_list_users(self) -> None:
            if not self._require_admin():
                return
            with state.lock:
                rows = rows_to_list(
                    state.conn.execute(
                        """SELECT u.id, u.email, u.username, u.is_active, u.created_at, p.display_name,
                                  (SELECT plan FROM subscriptions s WHERE s.user_id=u.id AND s.status='active' ORDER BY created_at DESC LIMIT 1) AS plan
                           FROM users u LEFT JOIN user_profiles p ON p.user_id=u.id ORDER BY u.created_at DESC LIMIT 100"""
                    ).fetchall()
                )
            self._send_json(200, {"users": rows})

        def _handle_admin_update_user(self, target_uid: str) -> None:
            if not self._require_admin():
                return
            data = self._read_json()
            with state.lock:
                if "is_active" in data:
                    state.conn.execute("UPDATE users SET is_active=? WHERE id=?", (1 if data["is_active"] else 0, target_uid))
                if "role" in data and data["role"] in ("admin", "moderator", "content_editor"):
                    state.conn.execute("INSERT OR IGNORE INTO admin_roles(user_id, role) VALUES (?,?)", (target_uid, data["role"]))
                state.conn.commit()
            self._send_json(200, {"updated": True, "user_id": target_uid})

        def _handle_admin_create_song(self) -> None:
            if not self._require_admin():
                return
            data = self._read_json()
            title = (data.get("title") or "").strip()
            artist_id = (data.get("artist_id") or "").strip()
            if not title or not artist_id:
                raise ValueError("title and artist_id are required")
            sid = f"trk_{uuid.uuid4().hex[:10]}"
            with state.lock:
                state.conn.execute(
                    """INSERT INTO songs(id, title, artist_id, album_id, genre_id, duration_sec, explicit, licensed_download, lyrics_lrc, credits_json, source, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        sid,
                        title,
                        artist_id,
                        data.get("album_id"),
                        data.get("genre_id"),
                        int(data.get("duration_sec") or 180),
                        1 if data.get("explicit") else 0,
                        1 if data.get("licensed_download", True) else 0,
                        data.get("lyrics_lrc", ""),
                        json.dumps(data.get("credits") or {}),
                        data.get("source", "catalog"),
                        int(time.time()),
                    ),
                )
                state.conn.commit()
            self._send_json(201, {"id": sid, "title": title})

        def _handle_admin_delete_song(self, song_id: str) -> None:
            if not self._require_admin():
                return
            with state.lock:
                state.conn.execute("DELETE FROM songs WHERE id=?", (song_id,))
                state.conn.commit()
            self._send_json(200, {"deleted": True, "song_id": song_id})

        def _handle_admin_list_reports(self) -> None:
            if not self._require_admin():
                return
            with state.lock:
                rows = rows_to_list(state.conn.execute("SELECT * FROM reports ORDER BY created_at DESC LIMIT 100").fetchall())
            self._send_json(200, {"reports": rows})

        def _handle_admin_update_report(self, report_id: str) -> None:
            if not self._require_admin():
                return
            data = self._read_json()
            status = data.get("status")
            if status not in ("open", "reviewed", "resolved", "dismissed"):
                raise ValueError("Invalid report status")
            with state.lock:
                state.conn.execute("UPDATE reports SET status=? WHERE id=?", (status, report_id))
                state.conn.commit()
            self._send_json(200, {"id": report_id, "status": status})

        def _handle_admin_banners(self, method: str) -> None:
            if not self._require_admin():
                return
            with state.lock:
                if method == "GET":
                    rows = rows_to_list(state.conn.execute("SELECT * FROM featured_banners ORDER BY created_at DESC").fetchall())
                    self._send_json(200, {"banners": rows})
                    return
                if method == "POST":
                    data = self._read_json()
                    bid = f"ban_{uuid.uuid4().hex[:8]}"
                    state.conn.execute(
                        "INSERT INTO featured_banners(id, title, subtitle, target_type, target_id, active, created_at) VALUES (?,?,?,?,?,1,?)",
                        (bid, data["title"], data.get("subtitle", ""), data.get("target_type", "album"), data.get("target_id", "alb_01"), int(time.time())),
                    )
                    state.conn.commit()
                    self._send_json(201, {"id": bid, "title": data["title"]})

        def _handle_admin_broadcast(self) -> None:
            if not self._require_admin():
                return
            data = self._read_json()
            title = (data.get("title") or "").strip()
            body = (data.get("body") or "").strip()
            if not title or not body:
                raise ValueError("title and body are required")
            now = int(time.time())
            with state.lock:
                uids = [r["id"] for r in state.conn.execute("SELECT id FROM users WHERE is_active=1").fetchall()]
                for uid in uids:
                    state.conn.execute(
                        "INSERT INTO notifications(id, user_id, type, title, body, created_at) VALUES (?,?,?,?,?,?)",
                        (f"ntf_{uuid.uuid4().hex[:10]}", uid, "announcement", title, body, now),
                    )
                state.conn.commit()
            self._send_json(201, {"broadcast_count": len(uids), "title": title})

    return Handler


def create_server(host: str = "0.0.0.0", port: int = 8080, db_path: str = DEFAULT_DB_PATH, rate_limit: Optional[int] = None) -> Tuple[ThreadingHTTPServer, TopMusicAppState]:
    state = TopMusicAppState(db_path=db_path, rate_limit=rate_limit)
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    return httpd, state


if __name__ == "__main__":
    host = os.environ.get("TOPMUSIC_HOST", "0.0.0.0")
    port = int(os.environ.get("TOPMUSIC_PORT", "8080"))
    server, app_state = create_server(host, port)
    log.info("TopMusic API & Admin Console running at http://%s:%d/admin", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app_state.close()
