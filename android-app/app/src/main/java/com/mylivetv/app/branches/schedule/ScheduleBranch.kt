package com.mylivetv.app.branches.schedule

import com.mylivetv.app.branches.security.SecurityBranch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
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
    val botToken: String,
    val tgApiId: Int,
    val tgApiHash: String
)

class ScheduleBranch(private val baseUrl: String) {
    suspend fun fetchAssignedBot(viewerId: String): Result<AssignedBot> = withContext(Dispatchers.IO) {
        try {
            val encodedId = URLEncoder.encode(viewerId, "UTF-8")
            val path = "/api/bots/assign"
            val url = URL("$baseUrl$path?viewer_id=$encodedId&t=${System.currentTimeMillis()}")
            val conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                useCaches = false
                setRequestProperty("Cache-Control", "no-cache")
                SecurityBranch.signRequest(this, "GET", path)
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
                val json = SecurityBranch.decryptResponseJson(reader.readText())
                val token = json.optString("bot_token", "").trim()
                val num = json.optInt("bot_number", 1)
                val apiId = json.optInt("tg_api_id", 0)
                val apiHash = json.optString("tg_api_hash", "").trim()
                if (token.isBlank() || apiId == 0 || apiHash.isBlank()) {
                    Result.failure(IllegalStateException("Incomplete credentials from server"))
                } else {
                    Result.success(
                        AssignedBot(
                            botNumber = num,
                            botToken = token,
                            tgApiId = apiId,
                            tgApiHash = apiHash
                        )
                    )
                }
            }
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun fetchChannels(): List<LiveChannel> = withContext(Dispatchers.IO) {
        val path = "/api/schedule/now"
        val url = URL("$baseUrl$path?t=${System.currentTimeMillis()}")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            useCaches = false
            setRequestProperty("Cache-Control", "no-cache")
            SecurityBranch.signRequest(this, "GET", path)
            connectTimeout = 8000
            readTimeout = 8000
        }
        conn.inputStream.bufferedReader().use { reader ->
            val root = SecurityBranch.decryptResponseJson(reader.readText())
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
                    nextShow = item.optString("next_show", "--"),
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
