package com.mylivetv.app.branches.ui

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.mylivetv.app.branches.schedule.LiveChannel

class ChannelUiBranch(
    private val context: Context,
    playerView: View,
    private val onChannelSelected: (LiveChannel) -> Unit
) {
    val rootView: LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(Color.parseColor("#0B1120"))
        layoutParams = ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT
        )
    }

    private val nowText: TextView
    private val nextText: TextView
    private val statusText: TextView
    private val channelListContainer: LinearLayout
    private var activeChannelId: String? = null

    init {
        val density = context.resources.displayMetrics.density
        val pad = (16 * density).toInt()
        val playerHeight = (context.resources.displayMetrics.widthPixels * 9) / 16

        val header = TextView(context).apply {
            text = "MyLiveTV"
            textSize = 20f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.parseColor("#38BDF8"))
            setPadding(pad, (14 * density).toInt(), pad, (10 * density).toInt())
        }
        rootView.addView(header)

        playerView.layoutParams = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            playerHeight
        )
        rootView.addView(playerView)

        nowText = TextView(context).apply {
            text = "Now: Loading schedule..."
            textSize = 17f
            setTypeface(null, Typeface.BOLD)
            setTextColor(Color.WHITE)
            setPadding(pad, (12 * density).toInt(), pad, (2 * density).toInt())
        }
        nextText = TextView(context).apply {
            text = "Next: —"
            textSize = 14f
            setTextColor(Color.parseColor("#94A3B8"))
            setPadding(pad, 0, pad, (6 * density).toInt())
        }
        statusText = TextView(context).apply {
            text = "TDLib ready — waiting for stream wiring"
            textSize = 12f
            setTextColor(Color.parseColor("#64748B"))
            setPadding(pad, 0, pad, (12 * density).toInt())
        }

        rootView.addView(nowText)
        rootView.addView(nextText)
        rootView.addView(statusText)

        channelListContainer = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, (4 * density).toInt(), pad, pad)
        }

        val scroll = ScrollView(context).apply {
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                0,
                1f
            )
            addView(channelListContainer)
        }
        rootView.addView(scroll)
    }

    fun setStatus(message: String) {
        statusText.text = message
    }

    fun renderChannels(channels: List<LiveChannel>, selectedId: String? = null) {
        activeChannelId = selectedId ?: channels.firstOrNull()?.id
        channelListContainer.removeAllViews()
        val density = context.resources.displayMetrics.density

        channels.forEach { ch ->
            val isSelected = ch.id == activeChannelId
            if (isSelected) {
                nowText.text = "Now: ${ch.show}"
                nextText.text = "Next: ${ch.nextShow}"
            }

            val card = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                val bg = GradientDrawable().apply {
                    cornerRadius = 12 * density
                    setColor(Color.parseColor(if (isSelected) "#172554" else "#111827"))
                    setStroke((if (isSelected) 2 else 1) * density.toInt(), Color.parseColor(if (isSelected) "#38BDF8" else "#1E293B"))
                }
                background = bg
                setPadding((14 * density).toInt(), (12 * density).toInt(), (14 * density).toInt(), (12 * density).toInt())
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    bottomMargin = (10 * density).toInt()
                }
                setOnClickListener {
                    renderChannels(channels, ch.id)
                    onChannelSelected(ch)
                }
            }

            val title = TextView(context).apply {
                text = "CH ${ch.id} • ${ch.name}"
                textSize = 15f
                setTypeface(null, Typeface.BOLD)
                setTextColor(Color.parseColor("#38BDF8"))
            }
            val now = TextView(context).apply {
                text = "Now: ${ch.show}"
                textSize = 14f
                setTypeface(null, Typeface.BOLD)
                setTextColor(Color.WHITE)
            }
            val next = TextView(context).apply {
                text = "Next: ${ch.nextShow}"
                textSize = 13f
                setTextColor(Color.parseColor("#94A3B8"))
            }

            card.addView(title)
            card.addView(now)
            card.addView(next)
            channelListContainer.addView(card)
        }
    }
}
