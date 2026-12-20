"""TopMusic Backend — End-to-End Automated Integration Test Suite (Phase 17).

Tests all 16 functional & security phases against a live ThreadingHTTPServer + SQLite DB.
Run: python3 -m unittest discover -s backend/tests -v
"""

import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from security import WEBHOOK_SECRET
from server import create_server


class TopMusicApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        cls._tmp.close()
        cls.server, cls.state = create_server("127.0.0.1", 0, db_path=cls._tmp.name, rate_limit=500)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.state.close()
        if os.path.exists(cls._tmp.name):
            os.unlink(cls._tmp.name)

    def req(self, method: str, path: str, body=None, token: str = None, extra_headers=None):
        url = self.base + path
        raw = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if extra_headers:
            headers.update(extra_headers)
        request = urllib.request.Request(url, data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as resp:
                data = resp.read().decode("utf-8")
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(data) if "application/json" in ctype else data)
        except urllib.error.HTTPError as err:
            data = err.read().decode("utf-8")
            try:
                return err.code, json.loads(data)
            except Exception:
                return err.code, data

    def register_user(self, username: str, email: str, password: str = "TopMusic@2026"):
        code, data = self.req(
            "POST",
            "/api/v1/auth/register",
            {"username": username, "email": email, "password": password, "display_name": username.title()},
        )
        self.assertEqual(code, 201, f"Register failed: {data}")
        return data

    def login_admin(self) -> str:
        code, data = self.req("POST", "/api/v1/auth/login", {"email": "admin@topmusic.app", "password": "Admin@12345"})
        self.assertEqual(code, 200)
        return data["access_token"]

    def test_01_health_and_admin_ui(self):
        code, health = self.req("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")

        code, html = self.req("GET", "/admin")
        self.assertEqual(code, 200)
        self.assertIn("TopMusic Admin Dashboard", html)

    def test_02_auth_register_login_refresh_logout_and_security(self):
        reg = self.register_user("chetan_test", "chetan@example.com")
        access = reg["access_token"]
        refresh = reg["refresh_token"]

        code, me = self.req("GET", "/api/v1/me", token=access)
        self.assertEqual(code, 200)
        self.assertEqual(me["user"]["username"], "chetan_test")
        self.assertEqual(me["subscription"]["plan"], "free")

        # Refresh token flow
        code, ref = self.req("POST", "/api/v1/auth/refresh", {"refresh_token": refresh})
        self.assertEqual(code, 200)
        self.assertTrue(ref["access_token"])

        # Logout revokes current access token
        code, out = self.req("POST", "/api/v1/auth/logout", token=access)
        self.assertEqual(code, 200)
        code, _ = self.req("GET", "/api/v1/me", token=access)
        self.assertEqual(code, 401)

        # Invalid password rejected
        code, _ = self.req("POST", "/api/v1/auth/login", {"email": "chetan@example.com", "password": "wrong"})
        self.assertEqual(code, 401)

    def test_03_home_search_suggestions_lyrics_and_history(self):
        reg = self.register_user("searcher01", "searcher01@example.com")
        tok = reg["access_token"]

        code, home = self.req("GET", "/api/v1/home", token=tok)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(home["trending_songs"]), 5)
        self.assertGreaterEqual(len(home["genres"]), 5)

        code, s = self.req("GET", "/api/v1/search?q=Jaipur&type=all", token=tok)
        self.assertEqual(code, 200)
        self.assertTrue(any(item["id"] == "trk_01" for item in s["songs"]))

        code, lyr_search = self.req("GET", "/api/v1/search?q=chaand&type=lyrics", token=tok)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(lyr_search["lyrics_matches"]), 1)

        code, sug = self.req("GET", "/api/v1/search/suggestions?q=High")
        self.assertEqual(code, 200)
        self.assertTrue(any("Highway" in x for x in sug["suggestions"]))

        code, hist = self.req("GET", "/api/v1/search/history", token=tok)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(hist["history"]), 1)

        code, lyr = self.req("GET", "/api/v1/songs/trk_01/lyrics")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(lyr["synced"]), 4)
        self.assertEqual(lyr["synced"][0]["time_ms"], 0)

    def test_04_artists_albums_and_podcasts(self):
        code, art = self.req("GET", "/api/v1/artists/art_03")
        self.assertEqual(code, 200)
        self.assertEqual(art["artist"]["name"], "Rohan Beats")
        self.assertGreaterEqual(len(art["popular_songs"]), 2)

        code, radio = self.req("GET", "/api/v1/artists/art_03/radio")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(radio["radio_queue"]), 4)

        code, alb = self.req("GET", "/api/v1/albums/alb_03")
        self.assertEqual(code, 200)
        self.assertEqual(alb["album"]["title"], "Midnight Highway")

        code, pods = self.req("GET", "/api/v1/podcasts")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(pods["podcasts"]), 1)
        code, pod_det = self.req("GET", "/api/v1/podcasts/pod_01")
        self.assertEqual(code, 200)
        self.assertEqual(len(pod_det["episodes"]), 1)

    def test_05_playlists_crud_and_drag_drop_reorder(self):
        reg = self.register_user("plmaker", "plmaker@example.com")
        tok = reg["access_token"]

        code, pl = self.req("POST", "/api/v1/playlists", {"title": "Late Night Drive", "description": "Chill vibes"}, token=tok)
        self.assertEqual(code, 201)
        pid = pl["id"]

        for sid in ("trk_01", "trk_02", "trk_03"):
            code, _ = self.req("POST", f"/api/v1/playlists/{pid}/songs", {"song_id": sid}, token=tok)
            self.assertEqual(code, 201)

        # Reorder to [trk_03, trk_01, trk_02]
        code, _ = self.req("PUT", f"/api/v1/playlists/{pid}/reorder", {"song_ids": ["trk_03", "trk_01", "trk_02"]}, token=tok)
        self.assertEqual(code, 200)

        code, detail = self.req("GET", f"/api/v1/playlists/{pid}", token=tok)
        self.assertEqual(code, 200)
        self.assertEqual([s["id"] for s in detail["songs"]], ["trk_03", "trk_01", "trk_02"])

        code, _ = self.req("DELETE", f"/api/v1/playlists/{pid}/songs/trk_02", token=tok)
        self.assertEqual(code, 200)
        code, _ = self.req("DELETE", f"/api/v1/playlists/{pid}", token=tok)
        self.assertEqual(code, 200)

    def test_06_ai_recommendations_history_queue_connect_and_stats(self):
        reg = self.register_user("listener_ai", "ai@example.com")
        tok = reg["access_token"]

        self.req("POST", "/api/v1/likes/trk_04", token=tok)
        self.req("POST", "/api/v1/history", {"song_id": "trk_04", "ms_played": 176000, "completed": True}, token=tok)
        self.req("POST", "/api/v1/recommendations/feedback", {"song_id": "trk_03", "action": "skip"}, token=tok)

        code, rec = self.req("GET", "/api/v1/recommendations?mood=focus&limit=5", token=tok)
        self.assertEqual(code, 200)
        self.assertEqual(rec["daily_mix"][0]["id"], "trk_04")
        self.assertGreaterEqual(len(rec["taste_profile"]["top_genres"]), 1)

        # Queue & Connect session handoff
        code, _ = self.req("PUT", "/api/v1/queue", {"device_id": "pixel_9", "song_ids": ["trk_04", "trk_01"]}, token=tok)
        self.assertEqual(code, 200)
        code, q = self.req("GET", "/api/v1/queue?device_id=pixel_9", token=tok)
        self.assertEqual(code, 200)
        self.assertEqual(len(q["items"]), 2)

        code, ses = self.req(
            "POST",
            "/api/v1/sessions",
            {"device_id": "pixel_9", "device_name": "Pixel 9", "song_id": "trk_04", "position_ms": 42000, "is_playing": True},
            token=tok,
        )
        self.assertEqual(code, 200)
        code, stats = self.req("GET", "/api/v1/stats/recap", token=tok)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(stats["total_plays"], 1)

    def test_07_social_follows_feed_and_share(self):
        u1 = self.register_user("alice_music", "alice@example.com")
        u2 = self.register_user("bob_music", "bob@example.com")

        # Bob plays a song
        self.req("POST", "/api/v1/history", {"song_id": "trk_01", "ms_played": 120000, "completed": True}, token=u2["access_token"])
        # Alice follows Bob
        code, _ = self.req("POST", "/api/v1/follows", {"target_type": "user", "target_id": u2["user"]["id"]}, token=u1["access_token"])
        self.assertEqual(code, 201)

        code, feed = self.req("GET", "/api/v1/social/feed", token=u1["access_token"])
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(feed["activity"]), 1)

        code, share = self.req("GET", "/api/v1/share/song/trk_01")
        self.assertEqual(code, 200)
        self.assertEqual(share["deep_link"], "topmusic://song/trk_01")

    def test_08_downloads_premium_billing_and_webhook_signature(self):
        reg = self.register_user("buyer01", "buyer01@example.com")
        tok = reg["access_token"]

        # Free user blocked from lossless download (HTTP 402)
        code, _ = self.req("POST", "/api/v1/downloads", {"song_id": "trk_01", "quality": "lossless"}, token=tok)
        self.assertEqual(code, 402)

        # Subscribe to Premium Monthly
        code, sub = self.req("POST", "/api/v1/billing/subscribe", {"plan": "premium_monthly", "payment_method": "upi"}, token=tok)
        self.assertEqual(code, 201)
        self.assertEqual(sub["amount_inr"], 119)

        # Now lossless download succeeds
        code, dl = self.req("POST", "/api/v1/downloads", {"song_id": "trk_01", "quality": "lossless", "size_bytes": 9500000}, token=tok)
        self.assertEqual(code, 201)
        code, dl_list = self.req("GET", "/api/v1/downloads", token=tok)
        self.assertEqual(code, 200)
        self.assertEqual(dl_list["total_size_bytes"], 9500000)

        # Webhook rejects bad signature
        payload = {"event": "payment.succeeded", "payment_id": "pay_test"}
        code, _ = self.req("POST", "/api/v1/billing/webhook", payload, extra_headers={"X-TopMusic-Signature": "bad_sig"})
        self.assertEqual(code, 401)

        # Webhook accepts valid HMAC-SHA256 signature
        raw = json.dumps(payload).encode("utf-8")
        sig = hmac.new(WEBHOOK_SECRET.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        code, wh = self.req("POST", "/api/v1/billing/webhook", payload, extra_headers={"X-TopMusic-Signature": sig})
        self.assertEqual(code, 200)
        self.assertTrue(wh["received"])

        # Cancel subscription reverts to free
        code, can = self.req("POST", "/api/v1/billing/cancel", token=tok)
        self.assertEqual(code, 200)
        self.assertEqual(can["current_plan"], "free")

    def test_09_admin_rbac_reports_and_broadcast(self):
        normal = self.register_user("regular01", "regular01@example.com")
        # Regular user forbidden from admin analytics
        code, _ = self.req("GET", "/api/v1/admin/analytics", token=normal["access_token"])
        self.assertEqual(code, 403)

        # Submit a copyright report
        code, rep = self.req(
            "POST",
            "/api/v1/reports",
            {"target_type": "song", "target_id": "trk_06", "reason": "Metadata correction needed"},
            token=normal["access_token"],
        )
        self.assertEqual(code, 201)

        admin_tok = self.login_admin()
        code, analytics = self.req("GET", "/api/v1/admin/analytics", token=admin_tok)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(analytics["total_users"], 2)
        self.assertGreaterEqual(analytics["open_reports"], 1)

        code, upd = self.req("PATCH", f"/api/v1/admin/reports/{rep['id']}", {"status": "resolved"}, token=admin_tok)
        self.assertEqual(code, 200)
        self.assertEqual(upd["status"], "resolved")

        code, bc = self.req(
            "POST",
            "/api/v1/admin/notifications/broadcast",
            {"title": "Weekend Release", "body": "New Indie & Lo-Fi playlists are live!"},
            token=admin_tok,
        )
        self.assertEqual(code, 201)
        self.assertGreaterEqual(bc["broadcast_count"], 2)

        code, ntfs = self.req("GET", "/api/v1/notifications", token=normal["access_token"])
        self.assertEqual(code, 200)
        self.assertTrue(any(n["title"] == "Weekend Release" for n in ntfs["notifications"]))

    def test_10_rate_limiting_enforced(self):
        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        srv, st = create_server("127.0.0.1", 0, db_path=tmp_db.name, rate_limit=3)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            codes = []
            for _ in range(4):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                        codes.append(r.status)
                except urllib.error.HTTPError as e:
                    codes.append(e.code)
            self.assertEqual(codes, [200, 200, 200, 429])
        finally:
            srv.shutdown()
            srv.server_close()
            st.close()
            os.unlink(tmp_db.name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
