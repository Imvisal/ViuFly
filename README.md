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
3. Scan the QR code on the PC's **Pair phone** page with the phone camera, or type the code into the app.
4. Add the **ViuFly** tile to Quick Settings.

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
- Anyone with the pairing code can read synced text. Keep it private.
- File transfer uses plain HTTP. Use it only on trusted networks.
- Turn sync off before copying passwords you do not want sent.
