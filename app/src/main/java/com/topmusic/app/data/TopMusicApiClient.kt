package com.topmusic.app.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

/**
 * REST client connecting the Android app to the TopMusic Backend API (backend/server.py).
 */
class TopMusicApiClient(private var baseUrl: String = "http://10.0.2.2:8080") {

    private val client = OkHttpClient()
    private val jsonType = "application/json; charset=utf-8".toMediaType()

    fun updateBaseUrl(url: String) {
        baseUrl = url.trimEnd('/')
    }

    suspend fun login(email: String, password: String): Result<AccountSession> = withContext(Dispatchers.IO) {
        runCatching {
            val payload = JSONObject().put("email", email).put("password", password)
            val res = postJson("/api/v1/auth/login", payload)
            val u = res.getJSONObject("user")
            AccountSession(
                username = u.optString("username", "user"),
                email = u.optString("email", email),
                displayName = u.optString("display_name", u.optString("username")),
                plan = u.optString("plan", "free"),
                accessToken = res.getString("access_token"),
                refreshToken = res.optString("refresh_token", ""),
            )
        }
    }

    suspend fun register(username: String, email: String, password: String): Result<AccountSession> = withContext(Dispatchers.IO) {
        runCatching {
            val payload = JSONObject()
                .put("username", username)
                .put("email", email)
                .put("password", password)
                .put("display_name", username)
            val res = postJson("/api/v1/auth/register", payload)
            val u = res.getJSONObject("user")
            AccountSession(
                username = u.optString("username", username),
                email = u.optString("email", email),
                displayName = u.optString("display_name", username),
                plan = u.optString("plan", "free"),
                accessToken = res.getString("access_token"),
                refreshToken = res.optString("refresh_token", ""),
            )
        }
    }

    suspend fun subscribe(token: String, plan: String): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val res = postJson("/api/v1/billing/subscribe", JSONObject().put("plan", plan).put("payment_method", "upi"), token)
            res.optString("plan", plan)
        }
    }

    suspend fun cancelSubscription(token: String): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val res = postJson("/api/v1/billing/cancel", JSONObject(), token)
            res.optString("current_plan", "free")
        }
    }

    suspend fun recordHistory(token: String, songId: String, msPlayed: Long, completed: Boolean) = withContext(Dispatchers.IO) {
        if (token.isBlank()) return@withContext
        runCatching {
            val payload = JSONObject()
                .put("song_id", songId)
                .put("ms_played", msPlayed)
                .put("completed", completed)
            postJson("/api/v1/history", payload, token)
        }
    }

    private fun postJson(path: String, body: JSONObject, token: String? = null): JSONObject {
        val builder = Request.Builder()
            .url(baseUrl + path)
            .post(body.toString().toRequestBody(jsonType))
        if (!token.isNullOrBlank()) {
            builder.header("Authorization", "Bearer $token")
        }
        client.newCall(builder.build()).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            val json = runCatching { JSONObject(raw) }.getOrElse { JSONObject() }
            if (!resp.isSuccessful) {
                throw IllegalStateException(json.optString("error", "HTTP ${resp.code}"))
            }
            return json
        }
    }
}
