package com.mylivetv.app.branches.tdlib

import android.content.Context
import android.os.Build
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import org.drinkless.tdlib.Client
import org.drinkless.tdlib.TdApi
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume

data class TdlibVideoInfo(
    val fileId: Int,
    val fileSize: Long,
    val durationSec: Int = 0
)

class TdlibBranch(private val context: Context) {
    private var client: Client? = null
    private var readyDeferred = CompletableDeferred<Boolean>()
    private var apiId: Int = 0
    private var apiHash: String = ""
    private var botToken: String = ""
    private var statusCallback: ((String) -> Unit)? = null

    private val trackedFileIds = ConcurrentHashMap.newKeySet<Int>()
    private val activeLatches = ConcurrentHashMap.newKeySet<CountDownLatch>()

    @Volatile
    private var activeDownloadFileId: Int = -1

    @Volatile
    var lastState: String = "not started"
        private set

    fun start(apiId: Int, apiHash: String, botToken: String, onStatus: (String) -> Unit) {
        if (client != null) return
        this.apiId = apiId
        this.apiHash = apiHash
        this.botToken = botToken
        this.statusCallback = onStatus

        val rootDir = File(context.filesDir, "mylivetv_tdlib")
        val mediaDir = File(rootDir, "media")
        if (mediaDir.exists()) {
            clearMediaCacheDir(mediaDir)
        } else {
            mediaDir.mkdirs()
        }

        updateStatus("TDLib: starting client...")
        client = Client.create(
            { obj -> handleUpdate(obj, rootDir.absolutePath, mediaDir.absolutePath) },
            { e -> updateStatus("TDLib update error: ${e.message}") },
            { e -> updateStatus("TDLib error: ${e.message}") }
        )
        client?.send(TdApi.SetLogVerbosityLevel(1), null)
        client?.send(TdApi.GetAuthorizationState()) { res ->
            if (res is TdApi.Error) {
                updateStatus("TDLib state error: ${res.message}")
            }
        }
    }

    private fun clearMediaCacheDir(mediaDir: File) {
        try {
            mediaDir.listFiles()?.forEach { child ->
                child.deleteRecursively()
            }
        } catch (_: Exception) {}
    }

    private fun updateStatus(msg: String) {
        lastState = msg
        statusCallback?.invoke(msg)
    }

    private fun handleUpdate(obj: TdApi.Object, dbDir: String, filesDir: String) {
        if (obj !is TdApi.UpdateAuthorizationState) return
        when (val state = obj.authorizationState) {
            is TdApi.AuthorizationStateWaitTdlibParameters -> {
                updateStatus("TDLib: setting parameters...")
                val params = TdApi.SetTdlibParameters().apply {
                    useTestDc = false
                    databaseDirectory = dbDir
                    filesDirectory = filesDir
                    databaseEncryptionKey = ByteArray(0)
                    useFileDatabase = true
                    useChatInfoDatabase = true
                    useMessageDatabase = true
                    useSecretChats = false
                    apiId = this@TdlibBranch.apiId
                    apiHash = this@TdlibBranch.apiHash
                    systemLanguageCode = "en"
                    deviceModel = Build.MODEL ?: "Android"
                    systemVersion = Build.VERSION.RELEASE ?: "14"
                    applicationVersion = "1.0"
                }
                client?.send(params) { res ->
                    if (res is TdApi.Error) {
                        updateStatus("TDLib params error: ${res.message}")
                        if (!readyDeferred.isCompleted) readyDeferred.complete(false)
                    }
                }
            }
            is TdApi.AuthorizationStateWaitPhoneNumber -> {
                updateStatus("TDLib: authenticating bot...")
                val auth = TdApi.CheckAuthenticationBotToken().apply {
                    token = botToken
                }
                client?.send(auth) { res ->
                    if (res is TdApi.Error) {
                        updateStatus("TDLib auth error: ${res.message}")
                        if (!readyDeferred.isCompleted) readyDeferred.complete(false)
                    }
                }
            }
            is TdApi.AuthorizationStateReady -> {
                updateStatus("TDLib: connected")
                if (!readyDeferred.isCompleted) readyDeferred.complete(true)
            }
            else -> {
                updateStatus("TDLib state: ${state.javaClass.simpleName}")
            }
        }
    }

    suspend fun awaitReady(timeoutMs: Long = 15_000L): Boolean {
        return withTimeoutOrNull(timeoutMs) { readyDeferred.await() } ?: false
    }

    private suspend fun sendSuspend(query: TdApi.Function<*>): TdApi.Object =
        suspendCancellableCoroutine { cont ->
            val c = client
            if (c == null) {
                cont.resume(TdApi.Error(500, "TDLib client not started"))
                return@suspendCancellableCoroutine
            }
            c.send(query) { result ->
                if (cont.isActive) cont.resume(result)
            }
        }

    suspend fun resolveVideo(vaultId: Long, botMessageId: Long): Result<TdlibVideoInfo> {
        sendSuspend(TdApi.GetChat().apply { chatId = vaultId })
        val tdlibMsgId = botMessageId shl 20
        val res = sendSuspend(TdApi.GetMessage().apply {
            chatId = vaultId
            messageId = tdlibMsgId
        })
        if (res is TdApi.Error) {
            return Result.failure(IllegalStateException("GetMessage failed: ${res.message}"))
        }
        val msg = res as? TdApi.Message
            ?: return Result.failure(IllegalStateException("Unexpected TDLib response"))

        var durationSec = 0
        val file: TdApi.File? = when (val content = msg.content) {
            is TdApi.MessageVideo -> {
                durationSec = content.video.duration
                content.video.video
            }
            is TdApi.MessageDocument -> content.document.document
            else -> null
        }
        if (file == null) {
            return Result.failure(IllegalStateException("Message has no video/document"))
        }
        val size = if (file.size > 0L) file.size else file.expectedSize
        return Result.success(TdlibVideoInfo(fileId = file.id, fileSize = size, durationSec = durationSec))
    }

    fun cancelDownload(fileId: Int) {
        if (fileId < 0) return
        val req = TdApi.CancelDownloadFile().apply {
            this.fileId = fileId
            this.onlyIfPending = false
        }
        client?.send(req, null)
    }

    fun deleteFile(fileId: Int) {
        if (fileId < 0) return
        val req = TdApi.DeleteFile().apply {
            this.fileId = fileId
        }
        client?.send(req, null)
    }

    fun cancelAllDownloads() {
        activeDownloadFileId = -1
        for (id in trackedFileIds.toList()) {
            cancelDownload(id)
        }
        for (latch in activeLatches.toList()) {
            latch.countDown()
        }
        activeLatches.clear()
    }

    fun setActiveFile(fileId: Int) {
        for (id in trackedFileIds.toList()) {
            if (id != fileId) {
                cancelDownload(id)
                deleteFile(id)
                trackedFileIds.remove(id)
            }
        }
        for (latch in activeLatches.toList()) {
            latch.countDown()
        }
        activeLatches.clear()
        activeDownloadFileId = fileId
        if (fileId >= 0) {
            trackedFileIds.add(fileId)
        }
    }

    fun downloadChunkBlocking(fileId: Int, offset: Long, limit: Long): TdApi.File? {
        if (fileId != activeDownloadFileId) return null
        val c = client ?: return null
        trackedFileIds.add(fileId)

        val latch = CountDownLatch(1)
        activeLatches.add(latch)
        var resultFile: TdApi.File? = null
        try {
            val req = TdApi.DownloadFile().apply {
                this.fileId = fileId
                priority = 32
                this.offset = offset
                this.limit = limit
                synchronous = true
            }
            c.send(req) { obj ->
                if (obj is TdApi.File && fileId == activeDownloadFileId) {
                    resultFile = obj
                }
                latch.countDown()
            }
            latch.await(15, TimeUnit.SECONDS)
        } finally {
            activeLatches.remove(latch)
        }
        return if (fileId == activeDownloadFileId) resultFile else null
    }

    fun close() {
        cancelAllDownloads()
        for (id in trackedFileIds.toList()) {
            deleteFile(id)
        }
        trackedFileIds.clear()
        client?.send(TdApi.Close(), null)
        client = null
    }
}
