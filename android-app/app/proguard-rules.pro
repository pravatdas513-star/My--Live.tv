# Keep TDLib & LibVLC JNI classes intact while obfuscating app code
-keep class org.drinkless.tdlib.** { *; }
-keep class org.videolan.libvlc.** { *; }
-dontwarn org.drinkless.tdlib.**
-dontwarn org.videolan.libvlc.**
