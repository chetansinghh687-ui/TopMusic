# TopMusic — starter project (demo + plan + engine)

Ye ek zip me teen cheezein hain:

1. **Chalta-phirta demo app** (Kotlin + Jetpack Compose) — YouTube Music se search, ExoPlayer se
   playback, aur gaana download. Ye aapke master prompt ka Phase 1-3 + Phase 10 ka chhota hissa hai.
2. **Song engine** — SimpMusic ka `kotlinYtmusicScraper` module (jahan se gaane aate hain) apne
   dependency modules ke saath.
3. **Do document** — `ARCHITECTURE.md` (poora build plan, DB schema, API list, phase roadmap) aur
   `FEATURES.md` (aapke spec ke 17 phase ka status).

## Folder map

```
TopMusic/
├── app/                    <-- demo app (Compose UI + player + download)
│   └── src/main/java/com/topmusic/app/
│       ├── MainActivity.kt
│       ├── data/           Track.kt, YtRepository.kt (engine wrapper), DownloadManager.kt
│       ├── player/         PlayerHolder.kt (Media3 ExoPlayer)
│       ├── vm/             MainViewModel.kt
│       └── ui/             TopMusicApp.kt, HomeScreen, SearchScreen, DownloadsScreen, theme/
├── engine/                 <-- SimpMusic ka song engine (GPL-3.0)
│   ├── common/  domain/
│   └── service/ktorExt/  service/kotlinYtmusicScraper/
├── gradle/                 version catalog + wrapper
├── settings.gradle.kts  build.gradle.kts  gradle.properties  gradlew
├── ARCHITECTURE.md         build plan + DB schema + API list
├── FEATURES.md             spec ka status
└── BUILD-APK.md            APK kaise banaye (step by step)
```

## Sabse chhota raasta (Android Studio)

1. Android Studio (Ladybug ya naya) install karo, SDK Platform 36 download karo.
2. `File > Open` → is `TopMusic` folder ko select karo.
3. Gradle sync hone do (pehli baar 5-15 min, dependencies download hongi).
4. Phone ko USB se jodo (USB debugging on) ya emulator chalao.
5. Green **Run** ▶ dabao — app install ho jayegi.
6. APK file yahan banegi: `app/build/outputs/apk/debug/app-debug.apk`

Detail + errors ka hal: `BUILD-APK.md`.

## Jo maine check nahi kiya

- Ye project **maine compile nahi kiya** — is sandbox me Android SDK aur Maven network nahi hai.
  Code engine ke asli API ke against likha gaya hai (`Ytmusic.search`, `getNewPipePlayer`,
  `SongItem` ke fields), par pehli build me chhoti errors aa sakti hain. Aaye to poora error
  message bhejo, main theek kar dunga.
- App ko asli phone par chalakar nahi dekha. Playback/download tab hi chalega jab engine ko
  stream URL milna shuru ho jaye (YouTube kabhi-kabhi extractor tod deta hai).
- Backend, login, payments, admin panel, podcasts — ye sab **nahi** hai. `FEATURES.md` me status hai,
  `ARCHITECTURE.md` me plan.

## License

`engine/` folder SimpMusic ka code hai — **GPL-3.0** (uska LICENSE `engine/` ke andar hai).
Agar aap TopMusic ko kisi ko distribute karo (APK, Play Store, GitHub), to poora source bhi
GPL-3.0 me dena hoga. Apna naya code (`app/` folder) aap apni marzi ka license de sakte ho,
par engine ke saath juda hone ki wajah se practical roop me poori app GPL-3.0 banegi.
