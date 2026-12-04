package com.mylivetv.app.branches.ui

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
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
    private val onChannelClick: (LiveChannel) -> Unit
) {
    private val density = context.resources.displayMetrics.density
    private fun dp(value: Int): Int = (value * density).toInt()

    private val nowText: TextView
    private val nextText: TextView
    private val statusText: TextView
    private val channelListLayout: LinearLayout
    private var selectedChannelId: String? = null
    private var currentChannels: List<LiveChannel> = emptyList()

    val rootView: LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(Color.parseColor("#0B1120"))
        layoutParams = ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT
        )
    }

    init {
        val header = TextView(context).apply {
            text = "MyLiveTV"
            textSize = 22f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.parseColor("#38BDF8"))
            setPadding(dp(16), dp(14), dp(16), dp(10))
        }
        rootView.addView(header)

        // Strict 16:9 pixel height so LibVLC cannot expand over the channel list
        val screenWidth = context.resources.displayMetrics.widthPixels
        val playerHeight = (screenWidth * 9) / 16
        val playerContainer = FrameLayout(context).apply {
            setBackgroundColor(Color.BLACK)
            clipChildren = true
            clipToPadding = true
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                playerHeight
            )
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
        rootView.addView(playerContainer)

        val infoBox = LinearLayout(context).apply {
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
            setTextColor(Color.parseColor("#94A3B8"))
            setPadding(0, dp(2), 0, dp(4))
        }
        statusText = TextView(context).apply {
            text = "Starting..."
            textSize = 12f
            setTextColor(Color.parseColor("#64748B"))
        }

        infoBox.addView(nowText)
        infoBox.addView(nextText)
        infoBox.addView(statusText)
        rootView.addView(infoBox)

        val scrollView = ScrollView(context).apply {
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

    fun setStatus(message: String) {
        statusText.text = message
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
        }

        channelListLayout.removeAllViews()
        for (ch in channels) {
            val isSelected = ch.id == selectedChannelId
            val card = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(14), dp(12), dp(14), dp(12))
                background = GradientDrawable().apply {
                    cornerRadius = dp(12).toFloat()
                    setColor(if (isSelected) Color.parseColor("#172554") else Color.parseColor("#111827"))
                    setStroke(
                        dp(1),
                        if (isSelected) Color.parseColor("#38BDF8") else Color.parseColor("#1E293B")
                    )
                }
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    bottomMargin = dp(10)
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
                setTextColor(Color.parseColor("#38BDF8"))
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
                setTextColor(Color.parseColor("#94A3B8"))
                setPadding(0, dp(2), 0, 0)
            }

            card.addView(title)
            card.addView(show)
            card.addView(next)
            channelListLayout.addView(card)
        }
    }
}
