package com.mylivetv.app

import android.os.Bundle
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.mylivetv.app.branches.player.VlcPlayerBranch
import com.mylivetv.app.branches.schedule.LiveChannel
import com.mylivetv.app.branches.schedule.ScheduleBranch
import com.mylivetv.app.branches.tdlib.TdlibBranch
import com.mylivetv.app.branches.ui.ChannelUiBranch
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {
    private lateinit var playerBranch: VlcPlayerBranch
    private lateinit var scheduleBranch: ScheduleBranch
    private lateinit var tdlibBranch: TdlibBranch
    private lateinit var uiBranch: ChannelUiBranch
    private var playJob: Job? = null
    private var hasCreds: Boolean = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tdlibBranch = TdlibBranch(this)
        playerBranch = VlcPlayerBranch(this, tdlibBranch)
        scheduleBranch = ScheduleBranch(BuildConfig.BACKEND_BASE_URL)
        uiBranch = ChannelUiBranch(this, playerBranch.playerView) { channel ->
            onChannelTapped(channel)
        }

        playerBranch.setErrorListener { err ->
            runOnUiThread { uiBranch.setStatus(err) }
        }

        setContentView(uiBranch.rootView)

        hasCreds = BuildConfig.TG_API_ID != 0 &&
            BuildConfig.TG_API_HASH.isNotBlank() &&
            BuildConfig.TG_BOT_TOKEN.isNotBlank()

        if (hasCreds) {
            tdlibBranch.start(
                BuildConfig.TG_API_ID,
                BuildConfig.TG_API_HASH,
                BuildConfig.TG_BOT_TOKEN
            ) { status ->
                runOnUiThread { uiBranch.setStatus(status) }
            }
        } else {
            uiBranch.setStatus("Missing GitHub Secrets: TG_API_ID / TG_API_HASH / TG_BOT_TOKEN")
        }

        lifecycleScope.launch {
            try {
                val channels = scheduleBranch.fetchChannels()
                uiBranch.renderChannels(channels)
                channels.firstOrNull()?.let { onChannelTapped(it) }
            } catch (e: Exception) {
                uiBranch.setStatus("Schedule load failed: ${e.message ?: "offline"}")
            }
        }
    }

    private fun onChannelTapped(channel: LiveChannel) {
        if (!hasCreds) {
            uiBranch.setStatus("Missing GitHub Secrets: TG_API_ID / TG_API_HASH / TG_BOT_TOKEN")
            return
        }

        playJob?.cancel()
        val vaultId = channel.vaultId
        val messageId = channel.messageId
        if (vaultId == null || messageId == null) {
            uiBranch.setStatus("CH ${channel.id}: no active Telegram file")
            return
        }

        playJob = lifecycleScope.launch {
            uiBranch.setStatus("Connecting TDLib for CH ${channel.id}... (${tdlibBranch.lastState})")
            val ready = tdlibBranch.awaitReady(15_000L)
            if (!ready) {
                uiBranch.setStatus("TDLib failed: ${tdlibBranch.lastState}")
                return@launch
            }
            uiBranch.setStatus("Resolving Telegram stream for ${channel.show}...")
            val videoResult = tdlibBranch.resolveVideo(vaultId, messageId)
            videoResult.onSuccess { info ->
                uiBranch.setStatus("Playing ${channel.show} (${info.fileSize / (1024 * 1024)} MB)")
                playerBranch.playTdlibStream(tdlibBranch, info.fileId, info.fileSize, channel.seekSeconds)
            }.onFailure { err ->
                uiBranch.setStatus("Stream error: ${err.message}")
            }
        }
    }

    override fun onDestroy() {
        playJob?.cancel()
        playerBranch.release()
        tdlibBranch.close()
        super.onDestroy()
    }
}
