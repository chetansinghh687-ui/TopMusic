package com.topmusic.app.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/**
 * Local persistent storage (SharedPreferences + JSON) for liked tracks, playlists,
 * listening history, search history, user settings, and auth session tokens.
 */
class LocalLibraryStore(context: Context) {

    private val prefs = context.getSharedPreferences("topmusic_store_v1", Context.MODE_PRIVATE)

    fun loadLiked(): List<Track> = decodeTracks(prefs.getString("liked_tracks", "[]") ?: "[]")
    fun saveLiked(tracks: List<Track>) = prefs.edit().putString("liked_tracks", encodeTracks(tracks)).apply()

    fun loadHistory(): List<Track> = decodeTracks(prefs.getString("history_tracks", "[]") ?: "[]")
    fun saveHistory(tracks: List<Track>) = prefs.edit().putString("history_tracks", encodeTracks(tracks.take(60))).apply()

    fun loadRecentSearches(): List<String> {
        val arr = runCatching { JSONArray(prefs.getString("recent_searches", "[]") ?: "[]") }.getOrElse { JSONArray() }
        return List(arr.length()) { arr.optString(it) }.filter { it.isNotBlank() }
    }

    fun saveRecentSearches(items: List<String>) {
        val arr = JSONArray()
        items.distinct().take(15).forEach { arr.put(it) }
        prefs.edit().putString("recent_searches", arr.toString()).apply()
    }

    fun loadPlaylists(): List<UserPlaylist> {
        val raw = prefs.getString("playlists", "[]") ?: "[]"
        val arr = runCatching { JSONArray(raw) }.getOrElse { JSONArray() }
        return List(arr.length()) { i ->
            val o = arr.getJSONObject(i)
            UserPlaylist(
                id = o.optString("id"),
                title = o.optString("title"),
                description = o.optString("description"),
                isPublic = o.optBoolean("isPublic", true),
                isCollaborative = o.optBoolean("isCollaborative", false),
                tracks = decodeTracks(o.optJSONArray("tracks")?.toString() ?: "[]"),
            )
        }
    }

    fun savePlaylists(playlists: List<UserPlaylist>) {
        val arr = JSONArray()
        playlists.forEach { pl ->
            arr.put(JSONObject().apply {
                put("id", pl.id)
                put("title", pl.title)
                put("description", pl.description)
                put("isPublic", pl.isPublic)
                put("isCollaborative", pl.isCollaborative)
                put("tracks", JSONArray(encodeTracks(pl.tracks)))
            })
        }
        prefs.edit().putString("playlists", arr.toString()).apply()
    }

    fun loadSettings(): UserSettingsState {
        val o = runCatching { JSONObject(prefs.getString("settings", "{}") ?: "{}") }.getOrElse { JSONObject() }
        return UserSettingsState(
            darkTheme = o.optBoolean("darkTheme", true),
            audioQuality = runCatching { AudioQuality.valueOf(o.optString("audioQuality", "HIGH")) }.getOrDefault(AudioQuality.HIGH),
            downloadQuality = runCatching { AudioQuality.valueOf(o.optString("downloadQuality", "HIGH")) }.getOrDefault(AudioQuality.HIGH),
            explicitFilter = o.optBoolean("explicitFilter", false),
            privateListening = o.optBoolean("privateListening", false),
            carMode = o.optBoolean("carMode", false),
            crossfadeSec = o.optInt("crossfadeSec", 0),
            bassBoostLevel = o.optInt("bassBoostLevel", 0),
            eqPreset = o.optString("eqPreset", "Balanced"),
            apiBaseUrl = o.optString("apiBaseUrl", "http://10.0.2.2:8080"),
        )
    }

    fun saveSettings(s: UserSettingsState) {
        val o = JSONObject().apply {
            put("darkTheme", s.darkTheme)
            put("audioQuality", s.audioQuality.name)
            put("downloadQuality", s.downloadQuality.name)
            put("explicitFilter", s.explicitFilter)
            put("privateListening", s.privateListening)
            put("carMode", s.carMode)
            put("crossfadeSec", s.crossfadeSec)
            put("bassBoostLevel", s.bassBoostLevel)
            put("eqPreset", s.eqPreset)
            put("apiBaseUrl", s.apiBaseUrl)
        }
        prefs.edit().putString("settings", o.toString()).apply()
    }

    fun loadSession(): AccountSession {
        val o = runCatching { JSONObject(prefs.getString("session", "{}") ?: "{}") }.getOrElse { JSONObject() }
        return AccountSession(
            username = o.optString("username", "Guest"),
            email = o.optString("email", ""),
            displayName = o.optString("displayName", "TopMusic Listener"),
            plan = o.optString("plan", "free"),
            accessToken = o.optString("accessToken", ""),
            refreshToken = o.optString("refreshToken", ""),
        )
    }

    fun saveSession(s: AccountSession) {
        val o = JSONObject().apply {
            put("username", s.username)
            put("email", s.email)
            put("displayName", s.displayName)
            put("plan", s.plan)
            put("accessToken", s.accessToken)
            put("refreshToken", s.refreshToken)
        }
        prefs.edit().putString("session", o.toString()).apply()
    }

    private fun encodeTracks(tracks: List<Track>): String {
        val arr = JSONArray()
        tracks.forEach { t ->
            arr.put(JSONObject().apply {
                put("id", t.id)
                put("title", t.title)
                put("artist", t.artist)
                put("durationSec", t.durationSec ?: -1)
                put("thumbnail", t.thumbnail)
                put("album", t.album)
                put("genre", t.genre)
                put("explicit", t.explicit)
            })
        }
        return arr.toString()
    }

    private fun decodeTracks(raw: String): List<Track> {
        val arr = runCatching { JSONArray(raw) }.getOrElse { JSONArray() }
        return List(arr.length()) { i ->
            val o = arr.getJSONObject(i)
            val dur = o.optInt("durationSec", -1)
            Track(
                id = o.optString("id"),
                title = o.optString("title"),
                artist = o.optString("artist"),
                durationSec = if (dur >= 0) dur else null,
                thumbnail = o.optString("thumbnail"),
                album = o.optString("album"),
                genre = o.optString("genre"),
                explicit = o.optBoolean("explicit", false),
            )
        }
    }
}
