package com.mylivetv.app.branches.player

import android.net.Uri
import androidx.media3.common.C
import androidx.media3.datasource.BaseDataSource
import androidx.media3.datasource.DataSource
import androidx.media3.datasource.DataSpec
import com.mylivetv.app.branches.tdlib.TdlibBranch
import java.io.IOException
import java.io.RandomAccessFile

class TdlibDataSource(
    private val tdlibBranch: TdlibBranch,
    private val fileId: Int,
    private val totalSize: Long
) : BaseDataSource(true) {

    private var uri: Uri? = null
    private var raf: RandomAccessFile? = null
    private var currentPos: Long = 0L
    private var bytesRemaining: Long = 0L
    private var bufferedStart: Long = -1L
    private var bufferedEnd: Long = -1L
    private val chunkSize: Long = 1024L * 1024L

    private fun ensureChunk(pos: Long, minBytes: Long) {
        if (pos in bufferedStart until bufferedEnd) return
        val reqLen = minOf(maxOf(minBytes, chunkSize), (totalSize - pos).coerceAtLeast(1L))
        val downloaded = tdlibBranch.downloadChunkBlocking(fileId, pos, reqLen)
            ?: throw IOException("TDLib chunk timeout at byte $pos")
        val path = downloaded.local?.path
        if (path.isNullOrBlank()) {
            throw IOException("TDLib local file path is empty")
        }
        if (raf == null) {
            raf = RandomAccessFile(path, "r")
        }
        bufferedStart = pos
        bufferedEnd = minOf(pos + reqLen, totalSize)
    }

    override fun open(dataSpec: DataSpec): Long {
        uri = dataSpec.uri
        transferInitializing(dataSpec)
        currentPos = dataSpec.position
        bytesRemaining = if (dataSpec.length != C.LENGTH_UNSET.toLong()) {
            dataSpec.length
        } else {
            (totalSize - currentPos).coerceAtLeast(0L)
        }
        bufferedStart = -1L
        bufferedEnd = -1L

        ensureChunk(currentPos, chunkSize)
        raf?.seek(currentPos)
        transferStarted(dataSpec)
        return bytesRemaining
    }

    override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
        if (length == 0) return 0
        if (bytesRemaining <= 0L) return C.RESULT_END_OF_INPUT

        val maxWanted = minOf(length.toLong(), bytesRemaining)
        ensureChunk(currentPos, maxWanted)

        val availableInChunk = (bufferedEnd - currentPos).coerceAtLeast(1L)
        val toRead = minOf(maxWanted, availableInChunk).toInt()

        val file = raf ?: throw IOException("Stream closed")
        file.seek(currentPos)
        val readCount = file.read(buffer, offset, toRead)
        if (readCount <= 0) return C.RESULT_END_OF_INPUT

        currentPos += readCount
        bytesRemaining -= readCount
        bytesTransferred(readCount)
        return readCount
    }

    override fun getUri(): Uri? = uri

    override fun close() {
        try {
            raf?.close()
        } finally {
            raf = null
            uri = null
            bufferedStart = -1L
            bufferedEnd = -1L
            transferEnded()
        }
    }

    class Factory(
        private val tdlibBranch: TdlibBranch,
        private val fileId: Int,
        private val totalSize: Long
    ) : DataSource.Factory {
        override fun createDataSource(): DataSource = TdlibDataSource(tdlibBranch, fileId, totalSize)
    }
}
