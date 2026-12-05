package com.mylivetv.app.branches.security

import android.util.Base64
import org.json.JSONObject
import java.net.HttpURLConnection
import java.security.MessageDigest
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

object SecurityBranch {
    private const val APP_SECRET = "500b3e949f7312d7ab5b72b5f71b4e00f3002da9bf95335daf3c92dc47702785"

    fun signRequest(conn: HttpURLConnection, method: String, path: String) {
        val ts = (System.currentTimeMillis() / 1000L).toString()
        val msg = "${method.uppercase()}:$path:$ts"
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(APP_SECRET.toByteArray(Charsets.UTF_8), "HmacSHA256"))
        val sigBytes = mac.doFinal(msg.toByteArray(Charsets.UTF_8))
        val sigHex = sigBytes.joinToString("") { "%02x".format(it) }
        conn.setRequestProperty("X-App-Ts", ts)
        conn.setRequestProperty("X-App-Sig", sigHex)
    }

    fun decryptResponseJson(rawBody: String): JSONObject {
        val root = JSONObject(rawBody)
        if (!root.has("enc")) return root
        val blob = Base64.decode(root.getString("enc"), Base64.DEFAULT)
        val nonce = blob.copyOfRange(0, 12)
        val ciphertext = blob.copyOfRange(12, blob.size)
        val keyBytes = MessageDigest.getInstance("SHA-256")
            .digest(APP_SECRET.toByteArray(Charsets.UTF_8))
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(keyBytes, "AES"), GCMParameterSpec(128, nonce))
        val plain = String(cipher.doFinal(ciphertext), Charsets.UTF_8)
        return JSONObject(plain)
    }
}
