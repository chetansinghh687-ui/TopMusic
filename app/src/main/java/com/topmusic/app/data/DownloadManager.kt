package com.topmusic.app.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File

class DownloadManager(
    private val context: Context,
    private val repo: YtRepository,
) {
    private val client = OkHttpClient()

    val downloadDir: File
        get() = File(context.getExternalFilesDir(null) ?: context.filesDir, "TopMusic").apply { mkdirs() }

    fun localFiles(): List<File> =
        downloadDir.listFiles { file -> file.isFile }?.sortedByDescending { it.lastModified() } ?: emptyList()

    /** Gaana download karta hai; progress 0f..1f me callback hota hai. */
    suspend fun download(track: Track, onProgress: (Float) -> Unit = {}): File? =
        withContext(Dispatchers.IO) {
            val url = repo.streamUrl(track.id) ?: return@withContext null
            val request = Request.Builder().url(url).header("User-Agent", "TopMusic/1.0").build()

            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) return@withContext null
                val body = response.body ?: return@withContext null
                val total = body.contentLength()
                val target = File(downloadDir, safeName(track) + ".m4a")

                body.byteStream().use { input ->
                    target.outputStream().use { output ->
                        val buffer = ByteArray(64 * 1024)
                        var written = 0L
                        while (true) {
                            val read = input.read(buffer)
                            if (read < 0) break
                            output.write(buffer, 0, read)
                            written += read
                            if (total > 0) onProgress((written.toFloat() / total).coerceIn(0f, 1f))
                        }
                    }
                }
                onProgress(1f)
                target
            }
        }

    private fun safeName(track: Track): String =
        (track.artist + " - " + track.title)
            .replace(Regex("[^A-Za-z0-9 ._-]"), "_")
            .take(80)
            .trim()
            .ifEmpty { track.id }
}
