package com.mylivetv.app.branches.schedule

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

data class LiveChannel(
    val id: String,
    val name: String,
    val show: String,
    val nextShow: String,
    val messageId: Long?,
    val vaultId: Long?,
    val seekSeconds: Long,
    val episodes: List<Long> = emptyList(),
    val episodeIndex: Int = 0,
    val isOffline: Boolean = false,
    val offlineMessage: String = "Go to sleep",
    val resumeAt: String = "07:00 IST"
)

data class AssignedBot(
    val botNumber: Int,
    val botToken: String
)

class ScheduleBranch(private val baseUrl: String) {
    suspend fun fetchAssignedBot(viewerId: String): Result<AssignedBot> = withContext(Dispatchers.IO) {
        try {
            val encodedId = URLEncoder.encode(viewerId, "UTF-8")
            val url = URL("$baseUrl/api/bots/assign?viewer_id=$encodedId&t=${System.currentTimeMillis()}")
            val conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                useCaches = false
                setRequestProperty("Cache-Control", "no-cache")
                connectTimeout = 8000
                readTimeout = 8000
            }
            val code = conn.responseCode
            if (code == 503) {
                return@withContext Result.failure(IllegalStateException("Server full: all bots at 10/10 capacity"))
            }
            if (code !in 200..299) {
                return@withContext Result.failure(IllegalStateException("Bot assign failed (HTTP $code)"))
            }
            conn.inputStream.bufferedReader().use { reader ->
                val json = JSONObject(reader.readText())
                val token = json.optString("bot_token", "").trim()
                val num = json.optInt("bot_number", 1)
                if (token.isBlank()) {
                    Result.failure(IllegalStateException("Empty bot token from server"))
                } else {
                    Result.success(AssignedBot(botNumber = num, botToken = token))
                }
            }
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun fetchChannels(): List<LiveChannel> = withContext(Dispatchers.IO) {
        val url = URL("$baseUrl/api/schedule/now?t=${System.currentTimeMillis()}")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            useCaches = false
            setRequestProperty("Cache-Control", "no-cache")
            connectTimeout = 8000
            readTimeout = 8000
        }
        conn.inputStream.bufferedReader().use { reader ->
            val root = JSONObject(reader.readText())
            val channels = root.optJSONObject("channels") ?: return@withContext emptyList()
            channels.keys().asSequence().toList().sorted().mapNotNull { key ->
                val item = channels.optJSONObject(key) ?: return@mapNotNull null
                val epArray = item.optJSONArray("episodes")
                val epList = if (epArray != null) {
                    (0 until epArray.length()).mapNotNull { idx ->
                        val v = epArray.optLong(idx, -1L)
                        if (v > 0L) v else null
                    }
                } else {
                    emptyList()
                }
                LiveChannel(
                    id = key,
                    name = item.optString("channel_name", "CH $key"),
                    show = item.optString("show", "Live"),
                    nextShow = item.optString("next_show", "—"),
                    messageId = if (item.has("message_id") && !item.isNull("message_id")) item.optLong("message_id") else null,
                    vaultId = if (item.has("vault_id") && !item.isNull("vault_id")) item.optLong("vault_id") else null,
                    seekSeconds = item.optLong("seek_seconds", 0L),
                    episodes = epList,
                    episodeIndex = item.optInt("episode_index", 0),
                    isOffline = item.optBoolean("is_offline", false) || item.optString("status", "") == "offline",
                    offlineMessage = item.optString("offline_message", "Go to sleep").ifBlank { "Go to sleep" },
                    resumeAt = item.optString("resume_at", "07:00 IST").ifBlank { "07:00 IST" }
                )
            }
        }
    }
}
