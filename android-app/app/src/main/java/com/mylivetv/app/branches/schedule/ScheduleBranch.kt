package com.mylivetv.app.branches.schedule

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class LiveChannel(
    val id: String,
    val name: String,
    val show: String,
    val nextShow: String,
    val messageId: Long?,
    val vaultId: Long?,
    val seekSeconds: Long
)

class ScheduleBranch(private val baseUrl: String) {
    suspend fun fetchChannels(): List<LiveChannel> = withContext(Dispatchers.IO) {
        val conn = (URL("$baseUrl/api/schedule/now").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 8000
            readTimeout = 8000
        }
        conn.inputStream.bufferedReader().use { reader ->
            val root = JSONObject(reader.readText())
            val channels = root.optJSONObject("channels") ?: return@withContext emptyList()
            channels.keys().asSequence().toList().sorted().mapNotNull { key ->
                val item = channels.optJSONObject(key) ?: return@mapNotNull null
                LiveChannel(
                    id = key,
                    name = item.optString("channel_name", "CH $key"),
                    show = item.optString("show", "Live"),
                    nextShow = item.optString("next_show", "—"),
                    messageId = if (item.has("message_id") && !item.isNull("message_id")) item.optLong("message_id") else null,
                    vaultId = if (item.has("vault_id") && !item.isNull("vault_id")) item.optLong("vault_id") else null,
                    seekSeconds = item.optLong("seek_seconds", 0L)
                )
            }
        }
    }
}
