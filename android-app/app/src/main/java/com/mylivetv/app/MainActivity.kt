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
    private var lastFetchElapsedMs: Long = 0L
    private var currentChannel: LiveChannel? = null
    private var currentMsgId: Long? = null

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
        playerBranch.setEndReachedListener {
            val ch = currentChannel ?: return@setEndReachedListener
            onChannelTapped(ch, alreadyFresh = false, advanceFromMsgId = currentMsgId)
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
                lastFetchElapsedMs = System.currentTimeMillis()
                uiBranch.renderChannels(channels)
                channels.firstOrNull()?.let { onChannelTapped(it, alreadyFresh = true) }
            } catch (e: Exception) {
                uiBranch.setStatus("Schedule load failed: ${e.message ?: "offline"}")
            }
        }
    }

    private fun onChannelTapped(
        channel: LiveChannel,
        alreadyFresh: Boolean = false,
        advanceFromMsgId: Long? = null
    ) {
        if (!hasCreds) {
            uiBranch.setStatus("Missing GitHub Secrets: TG_API_ID / TG_API_HASH / TG_BOT_TOKEN")
            return
        }

        currentChannel = channel
        playJob?.cancel()
        playerBranch.stopPlayback()

        playJob = lifecycleScope.launch {
            var liveChannel = channel
            if (!alreadyFresh) {
                uiBranch.setStatus(
                    if (advanceFromMsgId != null) "Loading next episode for CH ${channel.id}..."
                    else "Syncing live clock for CH ${channel.id}..."
                )
                try {
                    val freshChannels = scheduleBranch.fetchChannels()
                    lastFetchElapsedMs = System.currentTimeMillis()
                    uiBranch.renderChannels(freshChannels, channel.id)
                    freshChannels.firstOrNull { it.id == channel.id }?.let {
                        liveChannel = it
                    }
                } catch (_: Exception) {
                    val extraSec = ((System.currentTimeMillis() - lastFetchElapsedMs) / 1000L).coerceAtLeast(0L)
                    liveChannel = channel.copy(seekSeconds = channel.seekSeconds + extraSec)
                }
            }
            currentChannel = liveChannel

            val vaultId = liveChannel.vaultId
            if (vaultId == null) {
                uiBranch.setStatus("CH ${liveChannel.id}: no active Telegram vault")
                return@launch
            }

            var effectiveSeekSec = liveChannel.seekSeconds
            val candidates = buildList<Long> {
                if (liveChannel.episodes.isNotEmpty()) {
                    val startIdx = if (advanceFromMsgId != null && liveChannel.messageId == advanceFromMsgId) {
                        effectiveSeekSec = 0L
                        val finishedIdx = liveChannel.episodes.indexOf(advanceFromMsgId)
                        if (finishedIdx >= 0) (finishedIdx + 1) % liveChannel.episodes.size
                        else (liveChannel.episodeIndex + 1) % liveChannel.episodes.size
                    } else {
                        liveChannel.episodeIndex.coerceIn(0, liveChannel.episodes.lastIndex)
                    }
                    for (offset in liveChannel.episodes.indices) {
                        add(liveChannel.episodes[(startIdx + offset) % liveChannel.episodes.size])
                    }
                } else {
                    liveChannel.messageId?.let { add(it) }
                }
            }.distinct()

            if (candidates.isEmpty()) {
                uiBranch.setStatus("CH ${liveChannel.id}: no active Telegram file")
                return@launch
            }

            uiBranch.setStatus("Connecting TDLib for CH ${liveChannel.id}... (${tdlibBranch.lastState})")
            val ready = tdlibBranch.awaitReady(15_000L)
            if (!ready) {
                uiBranch.setStatus("TDLib failed: ${tdlibBranch.lastState}")
                return@launch
            }

            for ((idx, msgId) in candidates.withIndex()) {
                uiBranch.setStatus("Resolving ${liveChannel.show} (#$msgId)...")
                val videoResult = tdlibBranch.resolveVideo(vaultId, msgId)
                if (videoResult.isSuccess) {
                    val info = videoResult.getOrThrow()
                    currentMsgId = msgId
                    uiBranch.setStatus("LIVE • ${liveChannel.show} (${info.fileSize / (1024 * 1024)} MB)")
                    playerBranch.playTdlibStream(
                        tdlibBranch,
                        info.fileId,
                        info.fileSize,
                        effectiveSeekSec,
                        info.durationSec
                    )
                    return@launch
                } else if (idx == candidates.lastIndex) {
                    val err = videoResult.exceptionOrNull()?.message ?: "resolve error"
                    uiBranch.setStatus("Stream error: $err")
                }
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
