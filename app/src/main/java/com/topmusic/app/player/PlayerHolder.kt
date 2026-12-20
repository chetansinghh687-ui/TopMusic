package com.topmusic.app.player

import android.content.Context
import android.media.audiofx.BassBoost
import android.media.audiofx.Equalizer
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import com.topmusic.app.data.RepeatMode

/**
 * Full-featured ExoPlayer wrapper with background audio attributes, speed, volume,
 * repeat/shuffle, seek, and Android AudioFX (5-band Equalizer + BassBoost).
 */
class PlayerHolder(context: Context) {

    val player: ExoPlayer = ExoPlayer.Builder(context)
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
                .setUsage(C.USAGE_MEDIA)
                .build(),
            /* handleAudioFocus = */ true,
        )
        .setHandleAudioBecomingNoisy(true)
        .build()

    private var equalizer: Equalizer? = null
    private var bassBoost: BassBoost? = null

    fun play(url: String, title: String, artist: String) {
        val item = MediaItem.Builder()
            .setUri(url)
            .setMediaMetadata(
                MediaMetadata.Builder()
                    .setTitle(title)
                    .setArtist(artist)
                    .build()
            )
            .build()

        player.setMediaItem(item)
        player.prepare()
        player.play()
        ensureAudioFx()
    }

    fun seekTo(positionMs: Long) {
        player.seekTo(positionMs.coerceAtLeast(0L))
    }

    fun setVolume(volume: Float) {
        player.volume = volume.coerceIn(0f, 1f)
    }

    fun setPlaybackSpeed(speed: Float) {
        player.playbackParameters = PlaybackParameters(speed.coerceIn(0.5f, 2.0f))
    }

    fun setRepeatMode(mode: RepeatMode) {
        player.repeatMode = when (mode) {
            RepeatMode.OFF -> Player.REPEAT_MODE_OFF
            RepeatMode.ALL -> Player.REPEAT_MODE_ALL
            RepeatMode.ONE -> Player.REPEAT_MODE_ONE
        }
    }

    fun applyEqualizerPreset(preset: String, bassLevel: Int) {
        ensureAudioFx()
        runCatching {
            bassBoost?.apply {
                enabled = bassLevel > 0
                setStrength(bassLevel.coerceIn(0, 1000).toShort())
            }
            equalizer?.let { eq ->
                eq.enabled = preset != "Balanced"
                val bands = eq.numberOfBands.toInt()
                val gains: List<Short> = when (preset) {
                    "Bass Boost" -> listOf(450, 300, 50, 0, 100)
                    "Vocal Clarity" -> listOf(-100, 100, 350, 300, 150)
                    "Electronic" -> listOf(350, 150, 0, 200, 350)
                    "Acoustic" -> listOf(150, 200, 150, 200, 100)
                    else -> listOf(0, 0, 0, 0, 0)
                }
                for (b in 0 until minOf(bands, gains.size)) {
                    eq.setBandLevel(b.toShort(), gains[b])
                }
            }
        }
    }

    private fun ensureAudioFx() {
        val sessionId = player.audioSessionId
        if (sessionId == C.AUDIO_SESSION_ID_UNSET) return
        if (equalizer == null) {
            runCatching { equalizer = Equalizer(0, sessionId) }
        }
        if (bassBoost == null) {
            runCatching { bassBoost = BassBoost(0, sessionId) }
        }
    }

    fun release() {
        runCatching { equalizer?.release() }
        runCatching { bassBoost?.release() }
        player.release()
    }
}
