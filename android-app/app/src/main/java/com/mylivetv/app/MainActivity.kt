package com.mylivetv.app

import android.view.KeyEvent

import android.app.AlertDialog
import android.content.Context
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.os.Bundle
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.lifecycleScope
import com.mylivetv.app.branches.player.VlcPlayerBranch
import com.mylivetv.app.branches.schedule.LiveChannel
import com.mylivetv.app.branches.schedule.ScheduleBranch
import com.mylivetv.app.branches.tdlib.TdlibBranch
import com.mylivetv.app.branches.ui.ChannelUiBranch
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import java.util.UUID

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
    private var isFullscreen: Boolean = false
    private var stoppedInBackground: Boolean = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tdlibBranch = TdlibBranch(this)
        playerBranch = VlcPlayerBranch(this, tdlibBranch)
        scheduleBranch = ScheduleBranch(BuildConfig.BACKEND_BASE_URL)
        uiBranch = ChannelUiBranch(
            context = this,
            playerView = playerBranch.playerView,
            onChannelClick = { channel ->
                if (isTvDevice() && currentChannel?.id == channel.id && !isFullscreen) {
                    setFullscreenMode(true)
                } else {
                    onChannelTapped(channel)
                }
            },
            onAudioClick = { showAudioTrackDialog() },
            onFullscreenToggle = { enable -> setFullscreenMode(enable) }
        )

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (isFullscreen) {
                    setFullscreenMode(false)
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })

        playerBranch.setErrorListener { err ->
            runOnUiThread { uiBranch.setStatus(err) }
        }
        playerBranch.setEndReachedListener {
            val ch = currentChannel ?: return@setEndReachedListener
            onChannelTapped(ch, alreadyFresh = false, advanceFromMsgId = currentMsgId)
        }

        setContentView(uiBranch.rootView)

        lifecycleScope.launch {
            val assigned = resolveAssignedBot() ?: return@launch
            hasCreds = true
            tdlibBranch.start(
                assigned.tgApiId,
                assigned.tgApiHash,
                assigned.botToken
            ) { status ->
                runOnUiThread { uiBranch.setStatus(status) }
            }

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

    override fun onStop() {
        super.onStop()
        playJob?.cancel()
        playerBranch.stopPlayback()
        stoppedInBackground = true
    }

    override fun onStart() {
        super.onStart()
        if (stoppedInBackground) {
            stoppedInBackground = false
            val ch = currentChannel
            if (hasCreds && ch != null) {
                onChannelTapped(ch, alreadyFresh = false)
            }
        }
    }

    private suspend fun resolveAssignedBot(): com.mylivetv.app.branches.schedule.AssignedBot? {
        val prefs = getSharedPreferences("mylivetv_bot_prefs", Context.MODE_PRIVATE)
        var viewerId = prefs.getString("viewer_id", null)
        if (viewerId.isNullOrBlank()) {
            viewerId = "v_${UUID.randomUUID()}"
            prefs.edit().putString("viewer_id", viewerId).apply()
        }

        uiBranch.setStatus("Connecting securely...")
        val res = scheduleBranch.fetchAssignedBot(viewerId)
        if (res.isSuccess) {
            val assigned = res.getOrThrow()
            uiBranch.setStatus("Connected (Slot #${assigned.botNumber})")
            return assigned
        }

        val errMsg = res.exceptionOrNull()?.message ?: "Connection failed"
        uiBranch.setStatus(errMsg)
        return null
    }

    private fun showAudioTrackDialog() {
        val tracks = playerBranch.getAudioTracks()
        if (tracks.isEmpty()) {
            Toast.makeText(this, "No audio tracks loaded yet", Toast.LENGTH_SHORT).show()
            return
        }
        val names = tracks.map { it.name }.toTypedArray()
        val checkedIdx = tracks.indexOfFirst { it.isSelected }.coerceAtLeast(0)

        AlertDialog.Builder(this)
            .setTitle("Audio Language")
            .setSingleChoiceItems(names, checkedIdx) { dialog, which ->
                val picked = tracks[which]
                playerBranch.setAudioTrack(picked.id)
                Toast.makeText(this, "Audio: ${picked.name}", Toast.LENGTH_SHORT).show()
                dialog.dismiss()
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun isTvDevice(): Boolean {
        val uiModeType = resources.configuration.uiMode and Configuration.UI_MODE_TYPE_MASK
        return uiModeType == Configuration.UI_MODE_TYPE_TELEVISION ||
            packageManager.hasSystemFeature(PackageManager.FEATURE_LEANBACK)
    }

    private fun setFullscreenMode(enable: Boolean) {
        isFullscreen = enable
        val controller = WindowCompat.getInsetsController(window, window.decorView)
        if (enable) {
            if (!isTvDevice()) {
                requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
            }
            controller.systemBarsBehavior =
                WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            controller.hide(WindowInsetsCompat.Type.systemBars())
        } else {
            if (!isTvDevice()) {
                requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
            }
            controller.show(WindowInsetsCompat.Type.systemBars())
        }
        uiBranch.setFullscreen(enable)
    }

    private fun onChannelTapped(
        channel: LiveChannel,
        alreadyFresh: Boolean = false,
        advanceFromMsgId: Long? = null
    ) {
        if (!hasCreds) {
            uiBranch.setStatus("Waiting for bot slot assignment...")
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

            if (liveChannel.isOffline) {
                playerBranch.stopPlayback()
                uiBranch.setOffline(true, liveChannel.offlineMessage, liveChannel.resumeAt)
                uiBranch.setStatus("Off Air - Broadcast resumes at ${liveChannel.resumeAt}")
                return@launch
            }
            uiBranch.setOffline(false)

            val vaultId = liveChannel.vaultId
            if (vaultId == null) {
                uiBranch.setStatus("CH ${liveChannel.id}: no active Telegram vault")
                return@launch
            }

            var effectiveSeekSec = liveChannel.seekSeconds
            val candidates = buildList<Long> {
                if (liveChannel.episodes.isNotEmpty()) {
                    val finishedIdx = if (advanceFromMsgId != null) liveChannel.episodes.indexOf(advanceFromMsgId) else -1
                    val startIdx = if (finishedIdx >= 0) {
                        effectiveSeekSec = 0L
                        (finishedIdx + 1) % liveChannel.episodes.size
                    } else if (advanceFromMsgId != null && liveChannel.messageId == advanceFromMsgId) {
                        effectiveSeekSec = 0L
                        (liveChannel.episodeIndex + 1) % liveChannel.episodes.size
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

    override fun onKeyDown(keyCode: Int, event: KeyEvent?): Boolean {
        when (keyCode) {
            KeyEvent.KEYCODE_CHANNEL_UP, KeyEvent.KEYCODE_PAGE_UP -> {
                uiBranch.stepChannel(1)
                return true
            }
            KeyEvent.KEYCODE_CHANNEL_DOWN, KeyEvent.KEYCODE_PAGE_DOWN -> {
                uiBranch.stepChannel(-1)
                return true
            }
            KeyEvent.KEYCODE_MENU, KeyEvent.KEYCODE_MEDIA_AUDIO_TRACK -> {
                uiBranch.triggerAudioClick()
                return true
            }
            KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_INFO -> {
                if (!uiBranch.isControlsVisible()) {
                    uiBranch.showControlsAndFocus()
                    return true
                }
            }
            KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER -> {
                if (uiBranch.isFullscreenMode() && !uiBranch.isControlsVisible()) {
                    uiBranch.showControlsAndFocus()
                    return true
                }
            }
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onDestroy() {
        playJob?.cancel()
        playerBranch.release()
        tdlibBranch.close()
        super.onDestroy()
    }
}
