package com.topmusic.app.vm

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.Player
import com.topmusic.app.data.AccountSession
import com.topmusic.app.data.AudioQuality
import com.topmusic.app.data.DownloadManager
import com.topmusic.app.data.LocalLibraryStore
import com.topmusic.app.data.LyricLine
import com.topmusic.app.data.RepeatMode
import com.topmusic.app.data.TopMusicApiClient
import com.topmusic.app.data.Track
import com.topmusic.app.data.UserPlaylist
import com.topmusic.app.data.UserSettingsState
import com.topmusic.app.data.YtRepository
import com.topmusic.app.player.PlayerHolder
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.File
import java.util.UUID

class MainViewModel(app: Application) : AndroidViewModel(app) {

    private val repo = YtRepository()
    private val downloads = DownloadManager(app, repo)
    private val store = LocalLibraryStore(app)
    private val playerHolder = PlayerHolder(app)
    private val api = TopMusicApiClient(store.loadSettings().apiBaseUrl)

    // Search & Discovery
    var query by mutableStateOf("")
        private set
    var suggestions by mutableStateOf<List<String>>(emptyList())
        private set
    var recentSearches by mutableStateOf(store.loadRecentSearches())
        private set
    var searchSort by mutableStateOf("Relevance")
        private set
    var tracks by mutableStateOf<List<Track>>(emptyList())
        private set
    var loading by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var statusBanner by mutableStateOf<String?>(null)
        private set

    // Playback State
    var nowPlaying by mutableStateOf<Track?>(null)
        private set
    var isPlaying by mutableStateOf(false)
        private set
    var positionMs by mutableLongStateOf(0L)
        private set
    var durationMs by mutableLongStateOf(0L)
        private set
    var queue by mutableStateOf<List<Track>>(emptyList())
        private set
    var queueIndex by mutableStateOf(-1)
        private set
    var shuffleEnabled by mutableStateOf(false)
        private set
    var repeatMode by mutableStateOf(RepeatMode.OFF)
        private set
    var playbackSpeed by mutableFloatStateOf(1.0f)
        private set
    var volume by mutableFloatStateOf(1.0f)
        private set
    var sleepTimerMinutes by mutableStateOf<Int?>(null)
        private set
    var lyrics by mutableStateOf<List<LyricLine>>(emptyList())
        private set
    var showFullPlayer by mutableStateOf(false)
        private set

    // Library, Playlists, Likes, History & Downloads
    var likedTracks by mutableStateOf(store.loadLiked())
        private set
    var historyTracks by mutableStateOf(store.loadHistory())
        private set
    var playlists by mutableStateOf(store.loadPlaylists())
        private set
    var downloading = mutableStateMapOf<String, Float>()
        private set
    var savedFiles by mutableStateOf<List<File>>(emptyList())
        private set

    // Account & Settings
    var settings by mutableStateOf(store.loadSettings())
        private set
    var session by mutableStateOf(store.loadSession())
        private set

    private var sleepJob: Job? = null

    init {
        refreshDownloads()
        startProgressTicker()
        playerHolder.player.addListener(object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_ENDED) {
                    if (repeatMode == RepeatMode.ONE) {
                        playerHolder.seekTo(0L)
                        playerHolder.player.play()
                    } else {
                        playNext()
                    }
                }
            }
        })
    }

    private fun startProgressTicker() {
        viewModelScope.launch {
            while (isActive) {
                val p = playerHolder.player
                if (p.playbackState != Player.STATE_IDLE) {
                    positionMs = p.currentPosition.coerceAtLeast(0L)
                    durationMs = p.duration.coerceAtLeast(0L)
                    isPlaying = p.isPlaying
                }
                delay(500)
            }
        }
    }

    fun openFullPlayer(open: Boolean) {
        showFullPlayer = open
    }

    fun onQueryChange(value: String) {
        query = value
        viewModelScope.launch {
            suggestions = if (value.trim().length >= 2) repo.searchSuggestions(value.trim()) else emptyList()
        }
    }

    fun setSearchSortMode(mode: String) {
        searchSort = mode
        tracks = when (mode) {
            "Title A-Z" -> tracks.sortedBy { it.title.lowercase() }
            "Shortest" -> tracks.sortedBy { it.durationSec ?: Int.MAX_VALUE }
            else -> tracks
        }
    }

    fun search(overrideQuery: String? = null) {
        val q = (overrideQuery ?: query).trim()
        if (q.isEmpty()) return
        query = q
        suggestions = emptyList()
        recentSearches = (listOf(q) + recentSearches.filterNot { it.equals(q, ignoreCase = true) }).take(12)
        store.saveRecentSearches(recentSearches)

        viewModelScope.launch {
            loading = true
            error = null
            runCatching { repo.searchSongs(q) }
                .onSuccess { list ->
                    val filtered = if (settings.explicitFilter) list.filterNot { it.explicit } else list
                    tracks = filtered
                    if (filtered.isEmpty()) error = "No tracks found. Try another song or artist."
                }
                .onFailure { error = it.message ?: "Search failed" }
            loading = false
        }
    }

    fun play(track: Track, contextQueue: List<Track> = tracks) {
        if (contextQueue.isNotEmpty()) {
            queue = contextQueue
            queueIndex = contextQueue.indexOfFirst { it.id == track.id }.coerceAtLeast(0)
        } else if (queue.none { it.id == track.id }) {
            queue = queue + track
            queueIndex = queue.lastIndex
        }
        playInternal(track)
    }

    private fun playInternal(track: Track) {
        viewModelScope.launch {
            error = null
            val url = runCatching { repo.streamUrl(track.id, settings.audioQuality) }.getOrNull()
            if (url == null) {
                error = "Stream URL unavailable. Check your internet connection."
                return@launch
            }
            playerHolder.play(url, track.title, track.artist)
            playerHolder.setPlaybackSpeed(playbackSpeed)
            playerHolder.setRepeatMode(repeatMode)
            playerHolder.applyEqualizerPreset(settings.eqPreset, settings.bassBoostLevel)
            nowPlaying = track
            isPlaying = true

            if (!settings.privateListening) {
                historyTracks = (listOf(track) + historyTracks.filterNot { it.id == track.id }).take(60)
                store.saveHistory(historyTracks)
                api.recordHistory(session.accessToken, track.id, (track.durationSec ?: 180) * 1000L, true)
            }

            lyrics = repo.fetchSyncedLyrics(track.title, track.artist)
        }
    }

    fun playNext() {
        if (queue.isEmpty()) return
        val nextIdx = if (shuffleEnabled && queue.size > 1) {
            (queue.indices.filter { it != queueIndex }).random()
        } else {
            queueIndex + 1
        }
        if (nextIdx in queue.indices) {
            queueIndex = nextIdx
            playInternal(queue[nextIdx])
        } else if (repeatMode == RepeatMode.ALL) {
            queueIndex = 0
            playInternal(queue[0])
        }
    }

    fun playPrevious() {
        if (positionMs > 4000L) {
            seekTo(0L)
            return
        }
        if (queue.isEmpty()) return
        val prevIdx = (queueIndex - 1).coerceAtLeast(0)
        queueIndex = prevIdx
        playInternal(queue[prevIdx])
    }

    fun togglePlay() {
        val player = playerHolder.player
        if (player.playbackState == Player.STATE_IDLE) return
        player.playWhenReady = !player.playWhenReady
        isPlaying = player.playWhenReady
    }

    fun seekTo(ms: Long) {
        playerHolder.seekTo(ms)
        positionMs = ms
    }

    fun toggleShuffle() {
        shuffleEnabled = !shuffleEnabled
    }

    fun cycleRepeatMode() {
        repeatMode = when (repeatMode) {
            RepeatMode.OFF -> RepeatMode.ALL
            RepeatMode.ALL -> RepeatMode.ONE
            RepeatMode.ONE -> RepeatMode.OFF
        }
        playerHolder.setRepeatMode(repeatMode)
    }

    fun setSpeed(speed: Float) {
        playbackSpeed = speed
        playerHolder.setPlaybackSpeed(speed)
    }

    fun setVolumeLevel(level: Float) {
        volume = level
        playerHolder.setVolume(level)
    }

    fun setSleepTimer(minutes: Int?) {
        sleepJob?.cancel()
        sleepTimerMinutes = minutes
        if (minutes != null && minutes > 0) {
            sleepJob = viewModelScope.launch {
                delay(minutes * 60_000L)
                playerHolder.player.pause()
                isPlaying = false
                sleepTimerMinutes = null
            }
        }
    }

    // Likes & Playlists
    fun isLiked(trackId: String): Boolean = likedTracks.any { it.id == trackId }

    fun toggleLike(track: Track) {
        likedTracks = if (isLiked(track.id)) {
            likedTracks.filterNot { it.id == track.id }
        } else {
            listOf(track) + likedTracks
        }
        store.saveLiked(likedTracks)
    }

    fun createPlaylist(title: String, description: String = "") {
        val clean = title.trim()
        if (clean.isEmpty()) return
        val pl = UserPlaylist(
            id = "pl_${UUID.randomUUID().toString().take(8)}",
            title = clean,
            description = description.trim(),
        )
        playlists = listOf(pl) + playlists
        store.savePlaylists(playlists)
    }

    fun deletePlaylist(playlistId: String) {
        playlists = playlists.filterNot { it.id == playlistId }
        store.savePlaylists(playlists)
    }

    fun addTrackToPlaylist(playlistId: String, track: Track) {
        playlists = playlists.map { pl ->
            if (pl.id == playlistId && pl.tracks.none { it.id == track.id }) {
                pl.copy(tracks = pl.tracks + track)
            } else pl
        }
        store.savePlaylists(playlists)
        statusBanner = "Added '${track.title}' to playlist"
    }

    // Downloads
    fun download(track: Track) {
        viewModelScope.launch {
            downloading[track.id] = 0f
            error = null
            runCatching {
                downloads.download(track) { progress -> downloading[track.id] = progress }
            }.onFailure { error = it.message ?: "Download failed" }
            downloading.remove(track.id)
            refreshDownloads()
        }
    }

    fun deleteDownload(file: File) {
        runCatching { file.delete() }
        refreshDownloads()
    }

    fun refreshDownloads() {
        savedFiles = downloads.localFiles()
    }

    // Settings & Theme
    fun updateSettings(transform: (UserSettingsState) -> UserSettingsState) {
        settings = transform(settings)
        store.saveSettings(settings)
        api.updateBaseUrl(settings.apiBaseUrl)
        playerHolder.applyEqualizerPreset(settings.eqPreset, settings.bassBoostLevel)
    }

    // Backend Auth & Premium Billing
    fun signIn(email: String, password: String) {
        viewModelScope.launch {
            error = null
            api.login(email, password)
                .onSuccess {
                    session = it
                    store.saveSession(it)
                    statusBanner = "Signed in as ${it.displayName}"
                }
                .onFailure { error = it.message ?: "Login failed" }
        }
    }

    fun registerAccount(username: String, email: String, password: String) {
        viewModelScope.launch {
            error = null
            api.register(username, email, password)
                .onSuccess {
                    session = it
                    store.saveSession(it)
                    statusBanner = "Account created for @${it.username}"
                }
                .onFailure { error = it.message ?: "Registration failed" }
        }
    }

    fun signOut() {
        session = AccountSession()
        store.saveSession(session)
    }

    fun subscribePlan(planId: String) {
        viewModelScope.launch {
            if (!session.isSignedIn) {
                session = session.copy(plan = planId)
                store.saveSession(session)
                statusBanner = "Activated $planId locally (sign in to sync billing)"
                return@launch
            }
            api.subscribe(session.accessToken, planId)
                .onSuccess { newPlan ->
                    session = session.copy(plan = newPlan)
                    store.saveSession(session)
                    statusBanner = "Upgraded to $newPlan"
                }
                .onFailure { error = it.message ?: "Upgrade failed" }
        }
    }

    fun cancelPremium() {
        viewModelScope.launch {
            if (session.isSignedIn) {
                api.cancelSubscription(session.accessToken)
            }
            session = session.copy(plan = "free")
            store.saveSession(session)
            statusBanner = "Subscription reverted to Free"
        }
    }

    override fun onCleared() {
        sleepJob?.cancel()
        playerHolder.release()
        super.onCleared()
    }
}
