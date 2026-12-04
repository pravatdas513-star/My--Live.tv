plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.mylivetv.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.mylivetv.app"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "1.0"

        val tgApiId = project.findProperty("TG_API_ID")?.toString()?.toIntOrNull() ?: 0
        val tgApiHash = project.findProperty("TG_API_HASH")?.toString() ?: ""
        val tgBotToken = project.findProperty("TG_BOT_TOKEN")?.toString() ?: ""

        buildConfigField("String", "BACKEND_BASE_URL", "\"https://my-live-tv-zrbg.onrender.com\"")
        buildConfigField("int", "TG_API_ID", tgApiId.toString())
        buildConfigField("String", "TG_API_HASH", "\"$tgApiHash\"")
        buildConfigField("String", "TG_BOT_TOKEN", "\"$tgBotToken\"")
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    val media3Version = "1.3.1"
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")
    implementation("com.google.android.material:material:1.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("androidx.media3:media3-exoplayer:$media3Version")
    implementation("androidx.media3:media3-ui:$media3Version")
    implementation("io.github.tdlib-android:core:0.1.1")
}
