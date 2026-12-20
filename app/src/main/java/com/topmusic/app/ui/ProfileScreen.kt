package com.topmusic.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.topmusic.app.data.AudioQuality
import com.topmusic.app.vm.MainViewModel

@Composable
fun ProfileScreen(vm: MainViewModel) {
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var username by remember { mutableStateOf("") }
    var apiUrl by remember { mutableStateOf(vm.settings.apiBaseUrl) }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Text("Profile & Settings", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(
                "${vm.session.displayName} (@${vm.session.username}) • ${vm.session.plan.uppercase()}",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.primary,
            )
        }

        // Listening Stats Card
        item {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Listening Recap", fontWeight = FontWeight.Bold)
                    Text("Liked Songs: ${vm.likedTracks.size}")
                    Text("Recently Played Tracks: ${vm.historyTracks.size}")
                    Text("Custom Playlists: ${vm.playlists.size}")
                    Text("Offline Downloads: ${vm.savedFiles.size}")
                }
            }
        }

        // Account Sign In / Register
        item {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Cloud Account Sync", fontWeight = FontWeight.Bold)
                    if (vm.session.isSignedIn) {
                        Text("Signed in as ${vm.session.email}")
                        OutlinedButton(onClick = vm::signOut, modifier = Modifier.fillMaxWidth()) {
                            Text("Sign Out")
                        }
                    } else {
                        OutlinedTextField(value = username, onValueChange = { username = it }, label = { Text("Username (for register)") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                        OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Email") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                        OutlinedTextField(value = password, onValueChange = { password = it }, label = { Text("Password") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { vm.signIn(email, password) }, modifier = Modifier.weight(1f)) { Text("Sign In") }
                            OutlinedButton(onClick = { vm.registerAccount(username, email, password) }, modifier = Modifier.weight(1f)) { Text("Register") }
                        }
                    }
                }
            }
        }

        // Playback & Privacy Settings
        item {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Appearance, Privacy & Audio", fontWeight = FontWeight.Bold)
                    SettingToggle("Dark Theme", vm.settings.darkTheme) { v -> vm.updateSettings { it.copy(darkTheme = v) } }
                    SettingToggle("Explicit Content Filter", vm.settings.explicitFilter) { v -> vm.updateSettings { it.copy(explicitFilter = v) } }
                    SettingToggle("Private Listening Mode", vm.settings.privateListening) { v -> vm.updateSettings { it.copy(privateListening = v) } }
                    SettingToggle("Car Mode (Large Controls)", vm.settings.carMode) { v -> vm.updateSettings { it.copy(carMode = v) } }

                    Text("Streaming Audio Quality", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(AudioQuality.entries) { q ->
                            FilterChip(
                                selected = vm.settings.audioQuality == q,
                                onClick = { vm.updateSettings { it.copy(audioQuality = q) } },
                                label = { Text(q.name) },
                            )
                        }
                    }

                    Spacer(Modifier.height(4.dp))
                    OutlinedTextField(
                        value = apiUrl,
                        onValueChange = { apiUrl = it },
                        label = { Text("Backend API URL") },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                    )
                    OutlinedButton(onClick = { vm.updateSettings { it.copy(apiBaseUrl = apiUrl) } }) {
                        Text("Save Backend URL")
                    }
                }
            }
        }
    }
}

@Composable
private fun SettingToggle(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label)
        Switch(checked = checked, onCheckedChange = onChange)
    }
}
