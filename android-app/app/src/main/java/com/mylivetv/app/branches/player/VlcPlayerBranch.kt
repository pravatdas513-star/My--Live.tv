package com.mylivetv.app.branches.player

import android.content.Context
import android.net.Uri
import android.widget.FrameLayout
import com.mylivetv.app.branches.tdlib.TdlibBranch
import org.videolan.libvlc.LibVLC
import org.videolan.libvlc.Media
import org.videolan.libvlc.MediaPlayer
import org.videolan.libvlc.util.VLCVideoLayout

class VlcPlayerBranch(context: Context, tdlibBranch: TdlibBranch) {
    val playerView: VLCVideoLayout = VLCVideoLayout(context).apply {
        layoutParams = FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.MATCH_PARENT
        )
        isClickable = false
        isFocusable = false
    }

    private val proxy = TdlibHttpProxy(tdlibBranch)
    private val libVlc = LibVLC(
        context,
        arrayListOf(
            "--no-drop-late-frames",
            "--no-skip-frames",
            "--network-caching=1500",
            "--avcodec-hw=any"
        )
    )
    private val mediaPlayer = MediaPlayer(libVlc).apply {
        // useTextureView = true keeps video clipped inside the 16:9 container
        attachViews(playerView, null, false, true)
        videoScale = MediaPlayer.ScaleType.SURFACE_BEST_FIT
    }

    fun setErrorListener(onError: (String) -> Unit) {
        mediaPlayer.setEventListener { event ->
            if (event.type == MediaPlayer.Event.EncounteredError) {
                onError("VLC playback error")
            }
        }
    }

    fun playTdlibStream(tdlibBranch: TdlibBranch, fileId: Int, fileSize: Long, seekSeconds: Long) {
        mediaPlayer.stop()
        val url = proxy.registerStream(fileId, fileSize)
        val media = Media(libVlc, Uri.parse(url)).apply {
            setHWDecoderEnabled(true, false)
            if (seekSeconds > 0L) {
                addOption(":start-time=$seekSeconds")
            }
        }
        mediaPlayer.media = media
        media.release()
        mediaPlayer.play()
    }

    fun release() {
        proxy.close()
        mediaPlayer.stop()
        mediaPlayer.detachViews()
        mediaPlayer.release()
        libVlc.release()
    }
}
