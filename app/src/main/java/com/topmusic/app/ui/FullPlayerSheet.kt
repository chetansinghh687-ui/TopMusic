package com.topmusic.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Repeat
import androidx.compose.material.icons.filled.RepeatOne
import androidx.compose.material.icons.filled.Shuffle
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.topmusic.app.data.RepeatMode
import com.topmusic.app.vm.MainViewModel

@Composable
fun FullPlayerSheet(
    vm: MainViewModel,
    onDismiss: () -> Unit,
) {
    val track = vm.nowPlaying ?: return
    var subTab by remember { mutableIntStateOf(0) } // 0=Controls, 1=Lyrics, 2=Queue, 3=EQ

    Surface(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(16.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("Now Playing", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Default.Close, contentDescription = "Close")
                }
            }

            // Mode Tabs
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("Player", "Lyrics", "Queue", "EQ & Timer").forEachIndexed { idx, label ->
                    FilterChip(selected = subTab == idx, onClick = { subTab = idx }, label = { Text(label) })
                }
            }

            Spacer(Modifier.height(14.dp))

            when (subTab) {
                0 -> {
                    AsyncImage(
                        model = track.thumbnail,
                        contentDescription = track.title,
                        modifier = Modifier
                            .size(250.dp)
                            .align(Alignment.CenterHorizontally)
                            .clip(RoundedCornerShape(16.dp)),
                    )
                    Spacer(Modifier.height(16.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(track.title, style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(
                                track.artist,
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f),
                                maxLines = 1,
                            )
                        }
                        IconButton(onClick = { vm.toggleLike(track) }) {
                            Icon(
                                if (vm.isLiked(track.id)) Icons.Default.Favorite else Icons.Default.FavoriteBorder,
                                contentDescription = "Like",
                                tint = if (vm.isLiked(track.id)) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                            )
                        }
                    }

                    Spacer(Modifier.height(10.dp))
                    val dur = vm.durationMs.coerceAtLeast(1L)
                    Slider(
                        value = (vm.positionMs.toFloat() / dur.toFloat()).coerceIn(0f, 1f),
                        onValueChange = { frac -> vm.seekTo((frac * dur).toLong()) },
                    )
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(formatMs(vm.positionMs), style = MaterialTheme.typography.bodySmall)
                        Text(formatMs(vm.durationMs), style = MaterialTheme.typography.bodySmall)
                    }

                    Spacer(Modifier.height(10.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        IconButton(onClick = vm::toggleShuffle) {
                            Icon(
                                Icons.Default.Shuffle,
                                contentDescription = "Shuffle",
                                tint = if (vm.shuffleEnabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                            )
                        }
                        IconButton(onClick = vm::playPrevious) {
                            Icon(Icons.Default.SkipPrevious, contentDescription = "Previous", modifier = Modifier.size(34.dp))
                        }
                        IconButton(onClick = vm::togglePlay) {
                            Icon(
                                if (vm.isPlaying) Icons.Default.Pause else Icons.Default.PlayArrow,
                                contentDescription = "Play/Pause",
                                modifier = Modifier.size(46.dp),
                                tint = MaterialTheme.colorScheme.primary,
                            )
                        }
                        IconButton(onClick = vm::playNext) {
                            Icon(Icons.Default.SkipNext, contentDescription = "Next", modifier = Modifier.size(34.dp))
                        }
                        IconButton(onClick = vm::cycleRepeatMode) {
                            Icon(
                                if (vm.repeatMode == RepeatMode.ONE) Icons.Default.RepeatOne else Icons.Default.Repeat,
                                contentDescription = "Repeat",
                                tint = if (vm.repeatMode != RepeatMode.OFF) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                            )
                        }
                    }
                }

                1 -> {
                    if (vm.lyrics.isEmpty()) {
                        Text("No synced lyrics found for this track yet.", color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f))
                    } else {
                        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(vm.lyrics) { line ->
                                val active = vm.positionMs >= line.timeMs && vm.positionMs < line.timeMs + 5000L
                                Text(
                                    text = line.text,
                                    style = if (active) MaterialTheme.typography.titleMedium else MaterialTheme.typography.bodyMedium,
                                    fontWeight = if (active) FontWeight.Bold else FontWeight.Normal,
                                    color = if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface.copy(alpha = 0.75f),
                                )
                            }
                        }
                    }
                }

                2 -> {
                    Text("Up Next (${vm.queue.size} tracks)", style = MaterialTheme.typography.titleSmall)
                    Spacer(Modifier.height(8.dp))
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(vm.queue, key = { it.id }) { qTrack ->
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    text = "${qTrack.title} — ${qTrack.artist}",
                                    color = if (qTrack.id == track.id) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }

                else -> {
                    Text("Playback Speed: ${"%.2fx".format(vm.playbackSpeed)}", fontWeight = FontWeight.Medium)
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(listOf(0.75f, 1.0f, 1.25f, 1.5f, 2.0f)) { spd ->
                            FilterChip(selected = vm.playbackSpeed == spd, onClick = { vm.setSpeed(spd) }, label = { Text("${spd}x") })
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text("Sleep Timer: ${vm.sleepTimerMinutes?.let { "$it min" } ?: "Off"}", fontWeight = FontWeight.Medium)
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(listOf(null, 15, 30, 60)) { mins ->
                            FilterChip(
                                selected = vm.sleepTimerMinutes == mins,
                                onClick = { vm.setSleepTimer(mins) },
                                label = { Text(mins?.let { "${it}m" } ?: "Off") },
                            )
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text("Equalizer Preset: ${vm.settings.eqPreset}", fontWeight = FontWeight.Medium)
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(listOf("Balanced", "Bass Boost", "Vocal Clarity", "Electronic", "Acoustic")) { preset ->
                            FilterChip(
                                selected = vm.settings.eqPreset == preset,
                                onClick = { vm.updateSettings { it.copy(eqPreset = preset) } },
                                label = { Text(preset) },
                            )
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text("Bass Boost: ${vm.settings.bassBoostLevel / 10}%", fontWeight = FontWeight.Medium)
                    Slider(
                        value = vm.settings.bassBoostLevel / 1000f,
                        onValueChange = { v -> vm.updateSettings { it.copy(bassBoostLevel = (v * 1000).toInt()) } },
                    )
                    Spacer(Modifier.height(8.dp))
                    Text("Volume: ${(vm.volume * 100).toInt()}%", fontWeight = FontWeight.Medium)
                    Slider(value = vm.volume, onValueChange = vm::setVolumeLevel)
                }
            }
        }
    }
}

private fun formatMs(ms: Long): String {
    val totalSec = (ms / 1000L).coerceAtLeast(0L)
    return "%d:%02d".format(totalSec / 60, totalSec % 60)
}
