package com.topmusic.app.data

import com.maxrave.kotlinytmusicscraper.Ytmusic
import com.maxrave.kotlinytmusicscraper.models.SongItem
import com.maxrave.kotlinytmusicscraper.models.YouTubeClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder

/**
 * Thin wrapper around the kotlinYtmusicScraper engine + YouTube autocomplete + LRCLIB synced lyrics.
 */
class YtRepository {

    private val yt = Ytmusic()
    private val http = OkHttpClient()

    /** Search YouTube Music for songs. */
    suspend fun searchSongs(query: String): List<Track> = withContext(Dispatchers.IO) {
        val result = yt.search(client = YouTubeClient.WEB_REMIX, query = query)
        val page = result.getOrNull() ?: return@withContext emptyList()
        page.items
            .filterIsInstance<SongItem>()
            .map { it.toTrack() }
    }

    /** Live search autocomplete suggestions via YouTube suggest API. */
    suspend fun searchSuggestions(query: String): List<String> = withContext(Dispatchers.IO) {
        if (query.isBlank()) return@withContext emptyList()
        runCatching {
            val encoded = URLEncoder.encode(query, "UTF-8")
            val req = Request.Builder()
                .url("https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q=$encoded")
                .header("User-Agent", "TopMusic/1.0 (Android)")
                .build()
            http.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@runCatching emptyList()
                val root = JSONArray(resp.body?.string().orEmpty())
                val arr = root.optJSONArray(1) ?: return@runCatching emptyList()
                List(arr.length()) { i -> arr.optString(i) }.filter { it.isNotBlank() }.take(8)
            }
        }.getOrDefault(emptyList())
    }

    /** Audio stream URL selected according to user's preferred AudioQuality. */
    fun streamUrl(videoId: String, quality: AudioQuality = AudioQuality.HIGH): String? {
        val streams = yt.getNewPipePlayer(videoId)
        if (streams.isEmpty()) return null
        val sorted = streams.sortedBy { it.first }
        return sorted.lastOrNull { it.first <= quality.maxBitrateKbps * 1000 }?.second
            ?: sorted.last().second
    }

    /** Fetch time-synced LRC lyrics from LRCLIB (free, open lyrics database). */
    suspend fun fetchSyncedLyrics(title: String, artist: String): List<LyricLine> = withContext(Dispatchers.IO) {
        runCatching {
            val t = URLEncoder.encode(title, "UTF-8")
            val a = URLEncoder.encode(artist, "UTF-8")
            val req = Request.Builder()
                .url("https://lrclib.net/api/get?track_name=$t&artist_name=$a")
                .header("User-Agent", "TopMusic/1.0 (Android)")
                .build()
            http.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@runCatching emptyList()
                val json = JSONObject(resp.body?.string().orEmpty())
                val synced = json.optString("syncedLyrics", "")
                if (synced.isNotBlank()) {
                    parseLrc(synced)
                } else {
                    val plain = json.optString("plainLyrics", "")
                    plain.lines().filter { it.isNotBlank() }.mapIndexed { idx, line ->
                        LyricLine(idx * 4000L, line)
                    }
                }
            }
        }.getOrDefault(emptyList())
    }

    private fun parseLrc(lrc: String): List<LyricLine> {
        val regex = Regex("""^\[(\d{2}):(\d{2})(?:\.(\d{2,3}))?](.*)$""")
        return lrc.lines().mapNotNull { raw ->
            val m = regex.matchEntire(raw.trim()) ?: return@mapNotNull null
            val min = m.groupValues[1].toLong()
            val sec = m.groupValues[2].toLong()
            val frac = m.groupValues[3].padEnd(3, '0').take(3).toLongOrNull() ?: 0L
            val text = m.groupValues[4].trim()
            if (text.isEmpty()) null else LyricLine(min * 60_000 + sec * 1_000 + frac, text)
        }
    }
}

private fun SongItem.toTrack(): Track = Track(
    id = id,
    title = title,
    artist = artists.joinToString(", ") { it.name },
    durationSec = duration,
    thumbnail = thumbnail,
    album = album?.name.orEmpty(),
    explicit = explicit,
)
