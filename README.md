# Print shop website

## Start (on the shop computer)
1. Install Python 3.11 or newer from python.org (on Windows tick "Add Python to PATH").
2. In this folder run:  `pip install -r requirements.txt`
3. Run:  `python app.py`
4. The window shows the dashboard password. Open http://localhost:8000/admin

The first background removal downloads the model (about 170 MB), so test one before opening.

## Settings (config.json, created on first run; restart after editing)
- `shop_name`, all prices (Rs), `delete_after_days`
- `public_url`: the address customers use. The QR code points here.
- `admin_password`: change it to your own.

## Your payment QR
Save your eSewa / Khalti / Fonepay QR as `payment_qr.png` in this folder.
Always check the money arrived in your own app before pressing **Confirm payment**.

## Letting customers reach it
- Same Wi-Fi: set `public_url` to `http://YOUR-PC-IP:8000`. Simple, but customers must join your Wi-Fi,
  and the connection is not encrypted.
- Internet (recommended): a domain plus Cloudflare Tunnel to this PC, or a small cloud server with HTTPS
  (at least 2 GB RAM). Set `public_url` to the https address.

## Render
- Build command: `pip install -r requirements.txt`
- Start command: `python app.py`
- Environment variables: `ADMIN_PASSWORD` and `SECRET_KEY` (long random values, never commit them), `SHOP_NAME`.
- Free test: set `BG_REMOVAL=off`. Orders are erased on every restart, so use sample files only.
- Real use: 2 GB instance with a persistent disk, and `DATA_DIR` set to the disk's mount path.
  Put `payment_qr.png` in that folder, or commit it to a private repository.
