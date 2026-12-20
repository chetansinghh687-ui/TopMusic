package com.topmusic.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val TopGreen = Color(0xFF1DB954)

private val DarkColors = darkColorScheme(
    primary = TopGreen,
    onPrimary = Color.Black,
    background = Color(0xFF0B0B0B),
    surface = Color(0xFF141414),
    onBackground = Color(0xFFF2F2F2),
    onSurface = Color(0xFFF2F2F2),
)

private val LightColors = lightColorScheme(
    primary = Color(0xFF14833B),
    background = Color(0xFFFFFFFF),
    surface = Color(0xFFF5F5F5),
)

@Composable
fun TopMusicTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        content = content,
    )
}
