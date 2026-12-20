package com.topmusic.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.topmusic.app.ui.TopMusicApp
import com.topmusic.app.ui.theme.TopMusicTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            TopMusicTheme {
                TopMusicApp()
            }
        }
    }
}
