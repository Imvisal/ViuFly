# ViuFly

Clipboard sync and file transfer between a Windows PC and an Android phone.

- **Clipboard:** over the internet through a small relay on Vercel, end-to-end encrypted (AES-256-GCM).
- **Files:** directly over the same Wi-Fi, PIN protected.

## Download
Open the **Actions** tab, pick the latest successful **Build apps** run and download
`ViuFly-Windows` and `ViuFly-Android`.

## Setup
1. Run `ViuFly.exe` on the PC.
2. Install the APK on the phone.
3. Sign in on both with the same email and password (10+ characters). There is no sign-up or reset;
   a different password simply means the devices will not see each other.
4. In the phone app, tap **Add buttons to top panel** (**ViuFly** on/off and **ViuFly Send**).

File transfer needs no sign-in. Sign-in is only for clipboard sync. Closing the PC window keeps
ViuFly in the system tray.

## How clipboard sync behaves
- PC to phone is automatic while both are on.
- Phone to PC needs one tap (**Send clipboard** in the notification, or **Send to ViuFly** on selected text),
  because Android 10+ does not let background apps read the clipboard.
- Messages are not stored. Both devices must be online.

## Server (Vercel)
Import this repository in Vercel and add a Redis database from the Marketplace, so that
`REDIS_URL` (or `KV_URL`) is set, then redeploy. `https://<your-app>.vercel.app/api/ws` shows
`"redis": true` when it is configured.

## Run the PC app from source
    pip install -r pc/requirements.txt
    python pc/viufly.py

## Security
- Anyone who knows your email and password can read synced text. Use a long password you use nowhere else.
- File transfer uses plain HTTP. Use it only on trusted networks.
- Turn sync off before copying passwords you do not want sent.
