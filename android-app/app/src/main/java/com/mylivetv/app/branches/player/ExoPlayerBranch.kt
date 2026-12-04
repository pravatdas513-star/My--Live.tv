package com.mylivetv.app.branches.player

import android.content.Context
import android.net.Uri
import android.widget.FrameLayout
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.TrackSelectionOverride
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.ProgressiveMediaSource
import androidx.media3.ui.PlayerView
import com.mylivetv.app.branches.tdlib.TdlibBranch

class ExoPlayerBranch(context: Context) {
    val playerView: PlayerView = PlayerView(context).apply {
        setShowFastForwardButton(false)
        setShowRewindButton(false)
        setShowNextButton(false)
        setShowPreviousButton(false)
        layoutParams = FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        )
    }

    private val renderersFactory = DefaultRenderersFactory(context)
        .setEnableDecoderFallback(true)

    val player: ExoPlayer = ExoPlayer.Builder(context, renderersFactory)
        .setWakeMode(C.WAKE_MODE_NETWORK)
        .build().also {
            playerView.player = it
        }

    fun setErrorListener(onError: (String) -> Unit) {
        player.addListener(object : Player.Listener {
            override fun onPlayerError(error: PlaybackException) {
                onError("Player error: ${error.errorCodeName} (${error.message ?: "unknown"})")
            }
        })
    }

    fun playTdlibStream(tdlibBranch: TdlibBranch, fileId: Int, fileSize: Long, seekSeconds: Long) {
        val factory = TdlibDataSource.Factory(tdlibBranch, fileId, fileSize)
        val mediaItem = MediaItem.fromUri(Uri.parse("tdlib://file/$fileId"))
        val mediaSource = ProgressiveMediaSource.Factory(factory).createMediaSource(mediaItem)

        player.setMediaSource(mediaSource)
        player.prepare()
        if (seekSeconds > 0L) {
            player.seekTo(seekSeconds * 1000L)
        }
        player.playWhenReady = true
    }

    fun forceAudioTrack(groupIndex: Int, trackIndex: Int) {
        val groups = player.currentTracks.groups
        if (groupIndex !in groups.indices) return
        val group = groups[groupIndex]
        player.trackSelectionParameters = player.trackSelectionParameters
            .buildUpon()
            .setOverrideForType(TrackSelectionOverride(group.mediaTrackGroup, listOf(trackIndex)))
            .build()
    }

    fun release() {
        player.release()
    }
}
