package com.topmusic.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.topmusic.app.vm.MainViewModel

@Composable
fun LibraryScreen(vm: MainViewModel) {
    var section by remember { mutableIntStateOf(0) } // 0=Playlists, 1=Liked, 2=Downloads, 3=History
    var newPlTitle by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
    ) {
        Text("Your Library", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(10.dp))

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("Playlists", "Liked", "Offline", "History").forEachIndexed { idx, label ->
                FilterChip(selected = section == idx, onClick = { section = idx }, label = { Text(label) })
            }
        }
        Spacer(Modifier.height(14.dp))

        when (section) {
            0 -> {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = newPlTitle,
                        onValueChange = { newPlTitle = it },
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                        placeholder = { Text("New playlist name...") },
                    )
                    Button(onClick = {
                        vm.createPlaylist(newPlTitle)
                        newPlTitle = ""
                    }) {
                        Icon(Icons.Default.Add, contentDescription = "Create")
                    }
                }
                Spacer(Modifier.height(12.dp))
                LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(vm.playlists, key = { it.id }) { pl ->
                        Card(modifier = Modifier.fillMaxWidth()) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(14.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text(pl.title, fontWeight = FontWeight.SemiBold)
                                    Text("${pl.tracks.size} songs", style = MaterialTheme.typography.bodySmall)
                                }
                                IconButton(onClick = { vm.deletePlaylist(pl.id) }) {
                                    Icon(Icons.Default.Delete, contentDescription = "Delete playlist")
                                }
                            }
                        }
                    }
                }
            }

            1 -> {
                if (vm.likedTracks.isEmpty()) {
                    Text("Tap the heart on any song to build your Liked Songs collection.")
                } else {
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        items(vm.likedTracks, key = { it.id }) { track ->
                            TrackRow(
                                track = track,
                                isLiked = true,
                                progress = vm.downloading[track.id],
                                onPlay = { vm.play(track, vm.likedTracks) },
                                onToggleLike = { vm.toggleLike(track) },
                                onDownload = { vm.download(track) },
                            )
                        }
                    }
                }
            }

            2 -> {
                val totalMb = vm.savedFiles.sumOf { it.length() } / (1024.0 * 1024.0)
                Text("Offline Downloads (${vm.savedFiles.size} files • ${"%.1f".format(totalMb)} MB)", style = MaterialTheme.typography.titleSmall)
                Spacer(Modifier.height(10.dp))
                LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(vm.savedFiles, key = { it.absolutePath }) { file ->
                        Card(modifier = Modifier.fillMaxWidth()) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text(file.nameWithoutExtension, fontWeight = FontWeight.Medium)
                                    Text("${"%.1f".format(file.length() / (1024.0 * 1024.0))} MB", style = MaterialTheme.typography.bodySmall)
                                }
                                IconButton(onClick = { vm.deleteDownload(file) }) {
                                    Icon(Icons.Default.Delete, contentDescription = "Remove download")
                                }
                            }
                        }
                    }
                }
            }

            else -> {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(vm.historyTracks, key = { it.id }) { track ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { vm.play(track, vm.historyTracks) }
                                .padding(vertical = 6.dp),
                        ) {
                            Column {
                                Text(track.title, fontWeight = FontWeight.Medium)
                                Text(track.artist, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }
            }
        }
    }
}
