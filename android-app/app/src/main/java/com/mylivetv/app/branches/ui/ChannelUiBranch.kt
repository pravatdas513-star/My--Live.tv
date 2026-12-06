package com.mylivetv.app.branches.ui

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.mylivetv.app.branches.schedule.LiveChannel

class ChannelUiBranch(
    private val context: Context,
    playerView: View,
    private val onChannelClick: (LiveChannel) -> Unit,
    private val onAudioClick: () -> Unit,
    private val onFullscreenToggle: (Boolean) -> Unit
) {
    private val density = context.resources.displayMetrics.density
    private fun dp(value: Int): Int = (value * density).toInt()
    private val uiHandler = Handler(Looper.getMainLooper())

    private val header: TextView
    private val playerContainer: FrameLayout
    private lateinit var controlsOverlay: LinearLayout
    private lateinit var sleepOverlay: LinearLayout
    private lateinit var sleepTitleText: TextView
    private lateinit var sleepSubText: TextView
    private var isOfflineMode: Boolean = false
    private val overlayTitleText: TextView
    private val audioBtn: TextView
    private val fullscreenBtn: TextView
    private val infoBox: LinearLayout
    private val scrollView: ScrollView
    private val nowText: TextView
    private val nextText: TextView
    private val statusText: TextView
    private val channelListLayout: LinearLayout

    private var selectedChannelId: String? = null
    private var currentChannels: List<LiveChannel> = emptyList()
    private var isFullscreen: Boolean = false
    private val portraitPlayerHeight: Int

    private val hideControlsRunnable = Runnable {
        controlsOverlay.visibility = View.GONE
    }

    val rootView: LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(Color.parseColor("#1A1412"))
        layoutParams = ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT
        )
    }

    init {
        val dm = context.resources.displayMetrics
        val portraitWidth = minOf(dm.widthPixels, dm.heightPixels)
        portraitPlayerHeight = (portraitWidth * 9) / 16

        header = TextView(context).apply {
            text = "OldTVs"
            textSize = 22f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.parseColor("#E8C547"))
            setPadding(dp(16), dp(14), dp(16), dp(10))
        }
        rootView.addView(header)

        // Strict 16:9 pixel height in portrait; expands to MATCH_PARENT in fullscreen
        playerContainer = FrameLayout(context).apply {
            setBackgroundColor(Color.BLACK)
            clipChildren = true
            clipToPadding = true
            isClickable = true
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                portraitPlayerHeight
            )
            setOnClickListener {
                toggleControlsOverlay()
            }
        }
        (playerView.parent as? ViewGroup)?.removeView(playerView)
        playerContainer.addView(
            playerView,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT,
                Gravity.CENTER
            )
        )

        // VLC-style bottom control bar overlay
        controlsOverlay = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(12), dp(8), dp(12), dp(8))
            background = GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(Color.TRANSPARENT, Color.parseColor("#CC000000"))
            )
            layoutParams = FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM
            )
        }

        overlayTitleText = TextView(context).apply {
            text = "LIVE"
            textSize = 13f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.WHITE)
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        }

        audioBtn = TextView(context).apply {
            text = "Audio"
            textSize = 13f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.WHITE)
            setPadding(dp(12), dp(6), dp(12), dp(6))
            isFocusable = true
            isClickable = true
            background = makeButtonBg("#E24A33", false)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                marginEnd = dp(10)
            }
            setOnFocusChangeListener { _, hasFocus ->
                background = makeButtonBg("#E24A33", hasFocus)
                if (hasFocus) {
                    controlsOverlay.visibility = View.VISIBLE
                    scheduleHideControls()
                }
            }
            setOnClickListener {
                scheduleHideControls()
                onAudioClick()
            }
        }

        fullscreenBtn = TextView(context).apply {
            text = "⛶"
            textSize = 18f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.WHITE)
            setPadding(dp(10), dp(4), dp(10), dp(4))
            isFocusable = true
            isClickable = true
            background = makeButtonBg("#99000000", false)
            setOnFocusChangeListener { _, hasFocus ->
                background = makeButtonBg("#99000000", hasFocus)
                if (hasFocus) {
                    controlsOverlay.visibility = View.VISIBLE
                    scheduleHideControls()
                }
            }
            setOnClickListener {
                scheduleHideControls()
                onFullscreenToggle(!isFullscreen)
            }
        }

        controlsOverlay.addView(overlayTitleText)
        controlsOverlay.addView(audioBtn)
        controlsOverlay.addView(fullscreenBtn)
        playerContainer.addView(controlsOverlay)
        scheduleHideControls()

        sleepOverlay = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor("#140F0D"))
            setPadding(dp(20), dp(16), dp(20), dp(16))
            visibility = View.GONE
            layoutParams = FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT
            )
        }
        sleepTitleText = TextView(context).apply {
            text = "Go to sleep"
            textSize = 24f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.parseColor("#FFF8E7"))
            gravity = Gravity.CENTER
        }
        sleepSubText = TextView(context).apply {
            text = "Off Air - Broadcast resumes at 07:00 IST"
            textSize = 13f
            setTextColor(Color.parseColor("#D6C7B2"))
            gravity = Gravity.CENTER
            setPadding(0, dp(6), 0, 0)
        }
        sleepOverlay.addView(sleepTitleText)
        sleepOverlay.addView(sleepSubText)
        playerContainer.addView(sleepOverlay)

        rootView.addView(playerContainer)

        infoBox = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(8))
        }

        nowText = TextView(context).apply {
            text = "Now: Loading..."
            textSize = 18f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.WHITE)
        }
        nextText = TextView(context).apply {
            text = "Next: --"
            textSize = 14f
            setTextColor(Color.parseColor("#D6C7B2"))
            setPadding(0, dp(2), 0, dp(4))
        }
        statusText = TextView(context).apply {
            text = "Starting..."
            textSize = 12f
            setTextColor(Color.parseColor("#A89582"))
        }

        infoBox.addView(nowText)
        infoBox.addView(nextText)
        infoBox.addView(statusText)
        rootView.addView(infoBox)

        scrollView = ScrollView(context).apply {
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                0,
                1f
            )
        }
        channelListLayout = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(4), dp(16), dp(16))
        }
        scrollView.addView(channelListLayout)
        rootView.addView(scrollView)
    }

    private fun toggleControlsOverlay() {
        if (isOfflineMode) return
        if (controlsOverlay.visibility == View.VISIBLE) {
            uiHandler.removeCallbacks(hideControlsRunnable)
            controlsOverlay.visibility = View.GONE
        } else {
            controlsOverlay.visibility = View.VISIBLE
            scheduleHideControls()
        }
    }

    private fun scheduleHideControls() {
        uiHandler.removeCallbacks(hideControlsRunnable)
        uiHandler.postDelayed(hideControlsRunnable, 4000L)
    }

    fun setFullscreen(fullscreen: Boolean) {
        isFullscreen = fullscreen
        if (fullscreen) {
            header.visibility = View.GONE
            infoBox.visibility = View.GONE
            scrollView.visibility = View.GONE
            playerContainer.layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.MATCH_PARENT
            )
            fullscreenBtn.text = "✕"
        } else {
            header.visibility = View.VISIBLE
            infoBox.visibility = View.VISIBLE
            scrollView.visibility = View.VISIBLE
            playerContainer.layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                portraitPlayerHeight
            )
            fullscreenBtn.text = "⛶"
        }
        controlsOverlay.visibility = View.VISIBLE
        scheduleHideControls()
    }

    fun setStatus(message: String) {
        statusText.text = message
    }

    fun setOffline(offline: Boolean, title: String = "Go to sleep", resumeAt: String = "07:00 IST") {
        isOfflineMode = offline
        if (offline) {
            uiHandler.removeCallbacks(hideControlsRunnable)
            controlsOverlay.visibility = View.GONE
            sleepTitleText.text = title
            sleepSubText.text = "Off Air - Broadcast resumes at $resumeAt"
            sleepOverlay.visibility = View.VISIBLE
        } else {
            sleepOverlay.visibility = View.GONE
        }
    }

    fun renderChannels(channels: List<LiveChannel>, activeId: String? = selectedChannelId) {
        currentChannels = channels
        if (activeId != null) {
            selectedChannelId = activeId
        } else if (selectedChannelId == null && channels.isNotEmpty()) {
            selectedChannelId = channels.first().id
        }

        val active = channels.firstOrNull { it.id == selectedChannelId } ?: channels.firstOrNull()
        if (active != null) {
            nowText.text = "Now: ${active.show}"
            nextText.text = "Next: ${active.nextShow}"
            overlayTitleText.text = "CH ${active.id} • ${active.show}"
        }

        channelListLayout.removeAllViews()
        for (ch in channels) {
            val isSelected = ch.id == selectedChannelId
            val card = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(14), dp(12), dp(14), dp(12))
                isFocusable = true
                isClickable = true
                background = makeCardBg(isSelected, false)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    bottomMargin = dp(10)
                }
                setOnFocusChangeListener { _, hasFocus ->
                    background = makeCardBg(isSelected, hasFocus)
                }
                setOnClickListener {
                    selectedChannelId = ch.id
                    renderChannels(currentChannels, ch.id)
                    onChannelClick(ch)
                }
            }

            val title = TextView(context).apply {
                text = "CH ${ch.id} • ${ch.name}"
                textSize = 15f
                setTypeface(null, Typeface.BOLD)
                setTextColor(Color.parseColor("#E8C547"))
            }
            val show = TextView(context).apply {
                text = "Now: ${ch.show}"
                textSize = 14f
                setTypeface(null, Typeface.BOLD)
                setTextColor(Color.WHITE)
                setPadding(0, dp(3), 0, 0)
            }
            val next = TextView(context).apply {
                text = "Next: ${ch.nextShow}"
                textSize = 13f
                setTextColor(Color.parseColor("#D6C7B2"))
                setPadding(0, dp(2), 0, 0)
            }

            card.addView(title)
            card.addView(show)
            card.addView(next)
            channelListLayout.addView(card)
        }
    }

    private fun makeButtonBg(colorHex: String, focused: Boolean): GradientDrawable {
        return GradientDrawable().apply {
            cornerRadius = dp(6).toFloat()
            setColor(Color.parseColor(colorHex))
            if (focused) {
                setStroke(dp(2), Color.WHITE)
            }
        }
    }

    private fun makeCardBg(selected: Boolean, focused: Boolean): GradientDrawable {
        return GradientDrawable().apply {
            cornerRadius = dp(12).toFloat()
            setColor(if (selected) Color.parseColor("#3B1E18") else Color.parseColor("#261D19"))
            setStroke(
                if (focused) dp(3) else dp(1),
                when {
                    focused -> Color.parseColor("#E8C547")
                    selected -> Color.parseColor("#E24A33")
                    else -> Color.parseColor("#4A3830")
                }
            )
        }
    }

    fun isFullscreenMode(): Boolean = isFullscreen

    fun isControlsVisible(): Boolean = controlsOverlay.visibility == View.VISIBLE

    fun showControlsAndFocus() {
        if (isOfflineMode) return
        controlsOverlay.visibility = View.VISIBLE
        scheduleHideControls()
        fullscreenBtn.requestFocus()
    }

    fun triggerAudioClick() {
        controlsOverlay.visibility = View.VISIBLE
        scheduleHideControls()
        onAudioClick()
    }

    fun stepChannel(delta: Int) {
        if (currentChannels.isEmpty()) return
        val idx = currentChannels.indexOfFirst { it.id == selectedChannelId }.let { if (it < 0) 0 else it }
        val nextIdx = (idx + delta + currentChannels.size) % currentChannels.size
        val nextCh = currentChannels[nextIdx]
        selectedChannelId = nextCh.id
        renderChannels(currentChannels, nextCh.id)
        onChannelClick(nextCh)
    }
}
