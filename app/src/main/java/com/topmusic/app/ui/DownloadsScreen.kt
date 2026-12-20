package com.topmusic.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.topmusic.app.vm.MainViewModel

@Composable
fun DownloadsScreen(viewModel: MainViewModel) {
    LaunchedEffect(Unit) { viewModel.refreshDownloads() }

    Column(modifier = Modifier.fillMaxSize().padding(16.dp)) {
        Text("Downloads", style = MaterialTheme.typography.headlineSmall)
        Text(
            text = "Yahan downloaded gaane dikhte hain. Folder: Android/data/com.topmusic.app/files/TopMusic",
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(top = 4.dp, bottom = 12.dp),
        )

        if (viewModel.savedFiles.isEmpty()) {
            Text("Abhi koi download nahi hai. Search tab se koi gaana download karo.")
        }

        LazyColumn(
            contentPadding = PaddingValues(vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(viewModel.savedFiles) { file ->
                Column {
                    Text(
                        text = file.nameWithoutExtension,
                        style = MaterialTheme.typography.bodyLarge,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = (file.length() / (1024 * 1024)).toString() + " MB",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
    }
}
