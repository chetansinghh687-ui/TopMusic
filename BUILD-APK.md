# APK kaise banaye — step by step

## A. Android Studio se (aasaan raasta)

1. **Android Studio** install karo: https://developer.android.com/studio
2. Pehli baar khulte hi **SDK Manager** se ye install karo:
   - SDK Platform **36** (Android 16)
   - Build-Tools 36.x
   - Platform-Tools
3. `File > Open` → `TopMusic` folder chuno (jisme `settings.gradle.kts` hai).
4. Upar "Gradle sync" chalega. Pehli baar internet chahiye (dependencies download hongi).
   Sync fail ho to `File > Invalidate Caches / Restart` karo.
5. Phone: `Settings > About phone > Build number` 7 baar tap → Developer options → **USB debugging** on.
   USB se jodo, phone par "Allow debugging" dabao.
6. Upar **Run ▶** dabao. App install aur khul jayegi.

**Debug APK yahan milegi:** `app/build/outputs/apk/debug/app-debug.apk`
Ise phone me bhej kar install kar sakte ho (Play Protect warning par "Install anyway").

## B. Command line se (Studio ke terminal me ya Linux/Mac par)

```bash
cd TopMusic
./gradlew :app:assembleDebug        # debug APK
./gradlew :app:assembleRelease      # release APK (keystore chahiye)
```

Windows par: `gradlew.bat :app:assembleDebug`

## C. Release APK (signed — share/Play Store ke liye)

1. Keystore banao (ek baar):
```bash
keytool -genkeypair -v -keystore topmusic-release.keystore -alias topmusic \
  -keyalg RSA -keysize 2048 -validity 10000
```
2. `app/build.gradle.kts` me add karo:
```kotlin
android {
    signingConfigs {
        create("release") {
            storeFile = file("../topmusic-release.keystore")
            storePassword = System.getenv("TOP_KEYSTORE_PASS")
            keyAlias = "topmusic"
            keyPassword = System.getenv("TOP_KEY_PASS")
        }
    }
    buildTypes {
        release { signingConfig = signingConfigs.getByName("release") }
    }
}
```
3. Build: `./gradlew :app:assembleRelease`
   APK: `app/build/outputs/apk/release/app-release.apk`

Keystore aur passwords kabhi repo me commit na karo.

## D. Aane wale common errors aur unka hal

| Error | Matlab / hal |
|---|---|
| `SDK location not found` | `local.properties` me `sdk.dir=/path/to/Android/Sdk` daalo |
| `compileSdk 36 not found` | SDK Manager se Platform 36 install karo |
| `Unresolved reference: SongItem` | engine module sync nahi hua — `settings.gradle.kts` me `:kotlinYtmusicScraper` include hai ya nahi dekho |
| `Duplicate class com.google.protobuf...` | `app/build.gradle.kts` ke `configurations.all { exclude(group = "com.google.protobuf", module = "protobuf-java") }` add karo (engine ke gradle me bhi hai) |
| `Execution failed for task ':kotlinYtmusicScraper:...'` | engine ko SimpMusic ke exact Gradle setup par bana hai; tab SimpMusic repo kholo aur `app/` module wahan copy karo |
| App khulti hai par search khaali | Internet ya YouTube ne response badal diya — extractor update karna padega |
| Download fail | stream URL nahi mila; `YtRepository.streamUrl()` me log add karke dekho |

## E. Jo phone par test karna hai

1. Search tab → "Arijit Singh" → result list aani chahiye.
2. Play ▶ → gaana bajna chahiye (audio only).
3. Download ⬇ → progress bar, phir Downloads tab me file dikhni chahiye.
4. App band karke kholo → Downloads list bani rahni chahiye.

Kuch bhi fail ho to **poora error message** (Logcat ka red text) bhejo.
