package com.topmusic.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.topmusic.app.vm.MainViewModel
import java.util.Calendar

private val DailyMixChips = listOf(
    "Arijit Singh Hits",
    "Lo-Fi Chill India",
    "Punjabi Workout Beats",
    "Indie Acoustic 2026",
    "Bollywood Romantic",
    "Morning Devotional",
)

private val GenreCards = listOf(
    "Bollywood & Hindi" to "Top Hindi Hits 2026",
    "Punjabi Beats" to "Punjabi Trending Songs",
    "Lo-Fi & Focus" to "Indian Lofi Study Beats",
    "Indie & Acoustic" to "Indian Indie Acoustic",
    "Workout & EDM" to "Gym Workout Hindi Mix",
    "Podcasts & Tech" to "Tech Podcast India",
)

@Composable
fun HomeScreen(
    vm: MainViewModel,
    onQuickSearch: (String) -> Unit,
) {
    val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
    val greeting = when {
        hour < 12 -> "Good morning"
        hour < 17 -> "Good afternoon"
        else -> "Good evening"
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(18.dp),
    ) {
        item {
            Column {
                Text(
                    "$greeting, ${vm.session.displayName}",
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    if (vm.session.isPremium) "TopMusic Premium • Ad-free HD" else "TopMusic • Stream & Discover",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
        }

        // Made for You / Daily Mixes
        item {
            Text("Made For You & Daily Mixes", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(8.dp))
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(DailyMixChips) { chip ->
                    AssistChip(onClick = { onQuickSearch(chip) }, label = { Text(chip) })
                }
            }
        }

        // Continue Listening / Recently Played
        if (vm.historyTracks.isNotEmpty()) {
            item {
                Text("Recently Played", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(8.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    items(vm.historyTracks.take(10), key = { it.id }) { track ->
                        Card(
                            modifier = Modifier
                                .width(140.dp)
                                .clickable { vm.play(track, vm.historyTracks) },
                            shape = RoundedCornerShape(12.dp),
                        ) {
                            Column(Modifier.padding(10.dp)) {
                                AsyncImage(
                                    model = track.thumbnail,
                                    contentDescription = track.title,
                                    modifier = Modifier
                                        .size(120.dp)
                                        .clip(RoundedCornerShape(8.dp)),
                                )
                                Spacer(Modifier.height(8.dp))
                                Text(track.title, maxLines = 1, overflow = TextOverflow.Ellipsis, fontWeight = FontWeight.Medium)
                                Text(
                                    track.artist,
                                    style = MaterialTheme.typography.bodySmall,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f),
                                )
                            }
                        }
                    }
                }
            }
        }

        // Genre & Mood Discovery
        item {
            Text("Browse by Genre & Mood", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(8.dp))
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                GenreCards.chunked(2).forEach { pair ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        pair.forEach { (label, query) ->
                            Card(
                                modifier = Modifier
                                    .weight(1f)
                                    .clickable { onQuickSearch(query) },
                                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                                shape = RoundedCornerShape(12.dp),
                            ) {
                                Column(
                                    modifier = Modifier.padding(16.dp),
                                    verticalArrangement = Arrangement.Center,
                                ) {
                                    Text(label, fontWeight = FontWeight.SemiBold)
                                    Text(
                                        "Tap to explore",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.65f),
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
