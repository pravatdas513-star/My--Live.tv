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

data class AudioTrackOption(
    val id: Int,
    val name: String,
    val isSelected: Boolean
)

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
    private var endReachedListener: (() -> Unit)? = null

    init {
        mediaPlayer.setEventListener { event ->
            when (event.type) {
                MediaPlayer.Event.Playing -> {
                    val target = pendingSeekMs
                    if (target > 0L) {
                        pendingSeekMs = 0L
                        mainHandler.post {
                            if (mediaPlayer.isPlaying) {
                                val length = mediaPlayer.length
                                val safeTarget = if (length > 5000L) {
                                    (target % length).coerceAtMost(length - 3000L)
                                } else {
                                    target
                                }
                                val current = mediaPlayer.time
                                if (safeTarget > 0L && current < safeTarget - 3000L) {
                                    mediaPlayer.setTime(safeTarget)
                                }
                            }
                        }
                    }
                }
                MediaPlayer.Event.EndReached -> {
                    mainHandler.post {
                        endReachedListener?.invoke()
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

    fun setEndReachedListener(onEndReached: () -> Unit) {
        endReachedListener = onEndReached
    }

    fun getAudioTracks(): List<AudioTrackOption> {
        val tracks = mediaPlayer.audioTracks ?: return emptyList()
        val currentId = mediaPlayer.audioTrack
        return tracks
            .filter { it.id != -1 }
            .mapIndexed { idx, track ->
                val label = track.name?.takeIf { it.isNotBlank() } ?: "Track ${idx + 1}"
                AudioTrackOption(
                    id = track.id,
                    name = label,
                    isSelected = track.id == currentId
                )
            }
    }

    fun setAudioTrack(trackId: Int): Boolean {
        return mediaPlayer.setAudioTrack(trackId)
    }

    fun stopPlayback() {
        pendingSeekMs = 0L
        mainHandler.removeCallbacksAndMessages(null)
        proxy.resetActiveStream()
        mediaPlayer.stop()
    }

    fun playTdlibStream(
        tdlibBranch: TdlibBranch,
        fileId: Int,
        fileSize: Long,
        seekSeconds: Long,
        knownDurationSec: Int = 0
    ) {
        stopPlayback()
        val safeSeekSec = if (knownDurationSec > 10) {
            (seekSeconds % knownDurationSec).coerceAtMost((knownDurationSec - 3).toLong())
        } else {
            seekSeconds
        }
        pendingSeekMs = if (safeSeekSec > 0L) safeSeekSec * 1000L else 0L
        val url = "${proxy.registerStream(fileId, fileSize)}?t=${System.currentTimeMillis()}"
        val media = Media(libVlc, Uri.parse(url)).apply {
            setHWDecoderEnabled(true, false)
            if (knownDurationSec > 10 && safeSeekSec > 0L) {
                addOption(":start-time=$safeSeekSec")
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
