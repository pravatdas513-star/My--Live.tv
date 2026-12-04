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
    private val chunkSize: Long = 512L * 1024L

    override fun open(dataSpec: DataSpec): Long {
        uri = dataSpec.uri
        transferInitializing(dataSpec)
        currentPos = dataSpec.position
        bytesRemaining = if (dataSpec.length != C.LENGTH_UNSET.toLong()) {
            dataSpec.length
        } else {
            (totalSize - currentPos).coerceAtLeast(0L)
        }

        val initialFile = tdlibBranch.downloadChunkBlocking(fileId, currentPos, chunkSize)
            ?: throw IOException("TDLib failed to fetch initial chunk at $currentPos")
        val path = initialFile.local?.path
        if (path.isNullOrBlank()) {
            throw IOException("TDLib local file path is empty")
        }
        raf = RandomAccessFile(path, "r")
        raf?.seek(currentPos)
        transferStarted(dataSpec)
        return bytesRemaining
    }

    override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
        if (length == 0) return 0
        if (bytesRemaining == 0L) return C.RESULT_END_OF_INPUT

        val toRead = minOf(length.toLong(), bytesRemaining).toInt()
        tdlibBranch.downloadChunkBlocking(fileId, currentPos, maxOf(toRead.toLong(), chunkSize))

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
