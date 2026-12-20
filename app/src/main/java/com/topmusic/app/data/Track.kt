package com.topmusic.app.data

data class Track(
    val id: String,
    val title: String,
    val artist: String,
    val durationSec: Int?,
    val thumbnail: String,
    val album: String = "",
    val genre: String = "",
    val explicit: Boolean = false,
) {
    val durationText: String
        get() {
            val total = durationSec ?: return "--:--"
            val m = total / 60
            val s = total % 60
            return "%d:%02d".format(m, s)
        }
}

data class UserPlaylist(
    val id: String,
    val title: String,
    val description: String = "",
    val isPublic: Boolean = true,
    val isCollaborative: Boolean = false,
    val tracks: List<Track> = emptyList(),
)

data class LyricLine(
    val timeMs: Long,
    val text: String,
)

enum class RepeatMode { OFF, ALL, ONE }

enum class AudioQuality(val label: String, val maxBitrateKbps: Int) {
    LOW("Data Saver (96 kbps)", 96),
    NORMAL("Standard (160 kbps)", 160),
    HIGH("High (256 kbps)", 256),
    VERY_HIGH("Very High / Lossless (320+)", 9999),
}

data class UserSettingsState(
    val darkTheme: Boolean = true,
    val audioQuality: AudioQuality = AudioQuality.HIGH,
    val downloadQuality: AudioQuality = AudioQuality.HIGH,
    val explicitFilter: Boolean = false,
    val privateListening: Boolean = false,
    val carMode: Boolean = false,
    val crossfadeSec: Int = 0,
    val bassBoostLevel: Int = 0, // 0..1000
    val eqPreset: String = "Balanced",
    val apiBaseUrl: String = "http://10.0.2.2:8080",
)

data class AccountSession(
    val username: String = "Guest",
    val email: String = "",
    val displayName: String = "TopMusic Listener",
    val plan: String = "free",
    val accessToken: String = "",
    val refreshToken: String = "",
) {
    val isSignedIn: Boolean get() = accessToken.isNotBlank()
    val isPremium: Boolean get() = plan != "free"
}
