# TopMusic Setup & Deployment Guide

## 1. Backend API & Admin Dashboard (Zero External Dependencies)
Requires Python 3.10+.

```bash
cd TopMusic
export TOPMUSIC_JWT_SECRET="replace-with-32-byte-random-secret"
export TOPMUSIC_WEBHOOK_SECRET="replace-with-payment-webhook-secret"
python3 backend/server.py
```

- **REST API**: `http://localhost:8080/api/v1/...`
- **Health Check**: `http://localhost:8080/health`
- **Admin Dashboard**: `http://localhost:8080/admin`
  - Seeded Admin Login: `admin@topmusic.app` / `Admin@12345`

## 2. Run Automated Integration Test Suite
```bash
cd TopMusic
python3 -m unittest discover -s backend/tests -v
```

## 3. Build & Run the Android App (Jetpack Compose + Media3 + kotlinYtmusicScraper)
1. Open the `TopMusic/` folder in **Android Studio (Ladybug+)** with **JDK 17** and **Android SDK 36**.
2. Wait for Gradle Sync to download Compose BOM, Media3 ExoPlayer, Coil 3, OkHttp, and build `:kotlinYtmusicScraper`.
3. Click **Run** on an Android Emulator or physical Android 8.0+ (API 26+) device.
4. To connect the Android app to your local backend:
   - On Android Emulator, the default URL `http://10.0.2.2:8080` works out of the box.
   - On a physical phone on the same Wi-Fi, open **Profile → Backend API URL** and set `http://<your-pc-lan-ip>:8080`.
