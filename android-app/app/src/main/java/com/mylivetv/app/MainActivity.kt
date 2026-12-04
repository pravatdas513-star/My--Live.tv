package com.mylivetv.app

import android.os.Bundle
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.mylivetv.app.branches.player.ExoPlayerBranch
import com.mylivetv.app.branches.schedule.LiveChannel
import com.mylivetv.app.branches.schedule.ScheduleBranch
import com.mylivetv.app.branches.tdlib.TdlibBranch
import com.mylivetv.app.branches.ui.ChannelUiBranch
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {
    private lateinit var playerBranch: ExoPlayerBranch
    private lateinit var scheduleBranch: ScheduleBranch
    private lateinit var tdlibBranch: TdlibBranch
    private lateinit var uiBranch: ChannelUiBranch

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        playerBranch = ExoPlayerBranch(this)
        scheduleBranch = ScheduleBranch(BuildConfig.BACKEND_BASE_URL)
        tdlibBranch = TdlibBranch(this)
        uiBranch = ChannelUiBranch(this, playerBranch.playerView) { channel ->
            onChannelTapped(channel)
        }

        setContentView(uiBranch.rootView)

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
        val hasCreds = BuildConfig.TG_API_ID != 0 && BuildConfig.TG_API_HASH.isNotBlank()
        if (!hasCreds) {
            uiBranch.setStatus("Selected CH ${channel.id} (add TG_API_ID & TG_API_HASH secrets to enable TDLib)")
        } else {
            uiBranch.setStatus("Selected CH ${channel.id} • msg ${channel.messageId ?: "none"} • seek ${channel.seekSeconds}s")
        }
    }

    override fun onDestroy() {
        playerBranch.release()
        super.onDestroy()
    }
}
