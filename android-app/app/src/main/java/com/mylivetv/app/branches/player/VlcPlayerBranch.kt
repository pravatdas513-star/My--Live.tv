package com.mylivetv.app.branches.player

import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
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

    private val mainHandler = Handler(Looper.getMainLooper())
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

    @Volatile
    private var pendingSeekMs: Long = 0L
    private var errorListener: ((String) -> Unit)? = null

    init {
        mediaPlayer.setEventListener { event ->
            when (event.type) {
                MediaPlayer.Event.Playing -> {
                    val target = pendingSeekMs
                    if (target > 0L) {
                        pendingSeekMs = 0L
                        mainHandler.post {
                            if (mediaPlayer.isPlaying) {
                                val current = mediaPlayer.time
                                if (current < target - 3000L) {
                                    mediaPlayer.setTime(target)
                                }
                            }
                        }
                    }
                }
                MediaPlayer.Event.EncounteredError -> {
                    mainHandler.post {
                        errorListener?.invoke("VLC playback error")
                    }
                }
            }
        }
    }

    fun setErrorListener(onError: (String) -> Unit) {
        errorListener = onError
    }

    fun stopPlayback() {
        pendingSeekMs = 0L
        mainHandler.removeCallbacksAndMessages(null)
        proxy.resetActiveStream()
        mediaPlayer.stop()
    }

    fun playTdlibStream(tdlibBranch: TdlibBranch, fileId: Int, fileSize: Long, seekSeconds: Long) {
        stopPlayback()
        pendingSeekMs = if (seekSeconds > 0L) seekSeconds * 1000L else 0L
        val url = "${proxy.registerStream(fileId, fileSize)}?t=${System.currentTimeMillis()}"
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
        mainHandler.removeCallbacksAndMessages(null)
        proxy.close()
        mediaPlayer.stop()
        mediaPlayer.detachViews()
        mediaPlayer.release()
        libVlc.release()
    }
}
