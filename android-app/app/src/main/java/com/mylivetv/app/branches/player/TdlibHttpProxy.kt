package com.mylivetv.app.branches.player

import com.mylivetv.app.branches.tdlib.TdlibBranch
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStream
import java.io.RandomAccessFile
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

class TdlibHttpProxy(private val tdlibBranch: TdlibBranch) {
    private val serverSocket = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
    private val executor = Executors.newCachedThreadPool()
    private val activeSockets: MutableSet<Socket> =
        Collections.newSetFromMap(ConcurrentHashMap<Socket, Boolean>())

    @Volatile
    private var running = true

    @Volatile
    private var activeFileId: Int = -1
    @Volatile
    private var activeFileSize: Long = 0L

    val port: Int get() = serverSocket.localPort

    init {
        executor.execute {
            while (running) {
                try {
                    val client = serverSocket.accept()
                    executor.execute { handleClient(client) }
                } catch (_: Exception) {
                    if (!running) break
                }
            }
        }
    }

    fun resetActiveStream() {
        val prevFileId = activeFileId
        activeFileId = -1
        activeFileSize = 0L
        if (prevFileId >= 0) {
            tdlibBranch.cancelDownload(prevFileId)
        }
        for (s in activeSockets.toList()) {
            try { s.close() } catch (_: Exception) {}
        }
        activeSockets.clear()
    }

    fun registerStream(fileId: Int, fileSize: Long): String {
        val prevFileId = activeFileId
        if (prevFileId >= 0 && prevFileId != fileId) {
            tdlibBranch.cancelDownload(prevFileId)
        }
        for (s in activeSockets.toList()) {
            try { s.close() } catch (_: Exception) {}
        }
        activeSockets.clear()

        activeFileId = fileId
        activeFileSize = fileSize
        return "http://127.0.0.1:$port/stream/$fileId"
    }

    private fun handleClient(socket: Socket) {
        activeSockets.add(socket)
        try {
            socket.use { s ->
                val reader = BufferedReader(InputStreamReader(s.getInputStream()))
                val out = s.getOutputStream()

                val requestLine = reader.readLine() ?: return
                val isHead = requestLine.startsWith("HEAD ")
                val reqPath = requestLine.split(" ").getOrNull(1)?.substringBefore("?") ?: ""
                val reqFileId = reqPath.removePrefix("/stream/").toIntOrNull()

                var rangeHeader: String? = null
                while (true) {
                    val line = reader.readLine() ?: break
                    if (line.isEmpty()) break
                    if (line.startsWith("Range:", ignoreCase = true)) {
                        rangeHeader = line.substringAfter(":").trim()
                    }
                }

                val fileId = activeFileId
                val totalSize = activeFileSize
                if (fileId < 0 || totalSize <= 0L || (reqFileId != null && reqFileId != fileId)) {
                    writeStatus(out, "404 Not Found")
                    return
                }

                var start = 0L
                var end = totalSize - 1L
                var isPartial = false

                if (rangeHeader != null && rangeHeader.startsWith("bytes=")) {
                    val parts = rangeHeader.removePrefix("bytes=").split("-")
                    start = parts.getOrNull(0)?.toLongOrNull() ?: 0L
                    end = parts.getOrNull(1)?.toLongOrNull() ?: (totalSize - 1L)
                    if (end >= totalSize) end = totalSize - 1L
                    isPartial = true
                }

                if (start > end || start >= totalSize) {
                    writeStatus(out, "416 Range Not Satisfiable")
                    return
                }

                val contentLength = (end - start) + 1L
                val headers = buildString {
                    append(if (isPartial) "HTTP/1.1 206 Partial Content\r\n" else "HTTP/1.1 200 OK\r\n")
                    append("Content-Type: video/mp4\r\n")
                    append("Accept-Ranges: bytes\r\n")
                    append("Content-Length: $contentLength\r\n")
                    if (isPartial) {
                        append("Content-Range: bytes $start-$end/$totalSize\r\n")
                    }
                    append("Connection: close\r\n\r\n")
                }
                out.write(headers.toByteArray())
                out.flush()
                if (isHead) return

                streamRange(out, fileId, totalSize, start, end)
            }
        } catch (_: Exception) {
            // Normal on channel switch
        } finally {
            activeSockets.remove(socket)
        }
    }

    private fun streamRange(out: OutputStream, fileId: Int, totalSize: Long, start: Long, end: Long) {
        val chunkSize = 256L * 1024L
        val buffer = ByteArray(64 * 1024)
        var pos = start
        var raf: RandomAccessFile? = null

        try {
            while (pos <= end && running && fileId == activeFileId) {
                val remaining = (end - pos) + 1L
                val reqLen = minOf(chunkSize, remaining, totalSize - pos)
                val fileInfo = tdlibBranch.downloadChunkBlocking(fileId, pos, reqLen) ?: break
                if (fileId != activeFileId) break
                val path = fileInfo.local?.path
                if (path.isNullOrBlank()) break

                if (raf == null) {
                    raf = RandomAccessFile(path, "r")
                }
                raf.seek(pos)

                var chunkLeft = reqLen
                while (chunkLeft > 0L && running && fileId == activeFileId) {
                    val toRead = minOf(buffer.size.toLong(), chunkLeft).toInt()
                    val n = raf.read(buffer, 0, toRead)
                    if (n <= 0) break
                    out.write(buffer, 0, n)
                    pos += n
                    chunkLeft -= n
                }
                out.flush()
            }
        } catch (_: Exception) {
            // Client closed connection (normal on seek or channel switch)
        } finally {
            try { raf?.close() } catch (_: Exception) {}
        }
    }

    private fun writeStatus(out: OutputStream, status: String) {
        out.write("HTTP/1.1 $status\r\nConnection: close\r\n\r\n".toByteArray())
        out.flush()
    }

    fun close() {
        running = false
        resetActiveStream()
        try { serverSocket.close() } catch (_: Exception) {}
        executor.shutdownNow()
    }
}
