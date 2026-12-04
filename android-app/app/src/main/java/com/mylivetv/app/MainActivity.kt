package com.mylivetv.app

import android.os.Bundle
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.mylivetv.app.branches.player.ExoPlayerBranch
import com.mylivetv.app.branches.schedule.ScheduleBranch
import com.mylivetv.app.branches.tdlib.TdlibBranch
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {
    private lateinit var playerBranch: ExoPlayerBranch
    private lateinit var scheduleBranch: ScheduleBranch
    private lateinit var tdlibBranch: TdlibBranch

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        playerBranch = ExoPlayerBranch(this)
        scheduleBranch = ScheduleBranch(BuildConfig.BACKEND_BASE_URL)
        tdlibBranch = TdlibBranch(this)

        setContentView(playerBranch.playerView, playerBranch.playerView.layoutParams)

        lifecycleScope.launch {
            try {
                scheduleBranch.fetchChannels()
            } catch (_: Exception) {
                // Keep UI alive even if offline on initial launch
            }
        }
    }

    override fun onDestroy() {
        playerBranch.release()
        super.onDestroy()
    }
}
