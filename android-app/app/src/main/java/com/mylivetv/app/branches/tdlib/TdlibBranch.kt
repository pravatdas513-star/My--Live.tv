package com.mylivetv.app.branches.tdlib

import android.content.Context
import android.os.Build
import java.io.File

data class TdlibConfig(
    val apiId: Int,
    val apiHash: String,
    val databaseDirectory: String,
    val filesDirectory: String,
    val deviceModel: String,
    val systemVersion: String
)

class TdlibBranch(private val context: Context) {
    fun createConfig(apiId: Int, apiHash: String): TdlibConfig {
        val rootDir = File(context.filesDir, "mylivetv_tdlib")
        val mediaDir = File(rootDir, "media")
        if (!mediaDir.exists()) mediaDir.mkdirs()
        return TdlibConfig(
            apiId = apiId,
            apiHash = apiHash,
            databaseDirectory = rootDir.absolutePath,
            filesDirectory = mediaDir.absolutePath,
            deviceModel = Build.MODEL ?: "Android",
            systemVersion = Build.VERSION.RELEASE ?: "14"
        )
    }
}
