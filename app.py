"""Print shop: customer scans QR, uploads, pays; shop confirms, then prints."""
import csv, io, json, os, re, secrets, shutil, sqlite3, time, uuid
from functools import wraps
from pathlib import Path

import qrcode
from flask import Flask, abort, redirect, render_template, request, send_file, session, url_for
from jinja2 import DictLoader
from PIL import Image, ImageOps
from pypdf import PdfReader
from rembg import new_session, remove

from lang import NE
from pages import PAGES

BASE = Path(__file__).parent
# On a host such as Render, set DATA_DIR to the persistent disk so orders and settings survive restarts.
HOME_DIR = Path(os.environ.get("DATA_DIR") or BASE)
DATA = HOME_DIR / "data"
DATA.mkdir(parents=True, exist_ok=True)
CFG_FILE = HOME_DIR / "config.json"

DEFAULTS = {
    "shop_name": "My Stationery Shop",
    "public_url": "",
    "admin_password": "",
    "secret_key": "",
    "price_bw_page": 5,
    "price_color_page": 15,
    "price_photo_4x6": 30,
    "price_passport_sheet": 100,
    "price_bg_removal": 20,
    "delete_after_days": 3,
    "model": "u2net",
    "main_color": "#1d4ed8",
    "page_color": "#f3f5f9",
    "heading": "",
    "welcome_text": "",
    "notice": "",
    "footer_text": "",
    "poster_title": "Scan to print",
    "closed_message": "We are not taking online orders right now.",
    "accept_orders": True,
    "allow_cash": True,
    "offer_bg": True,
    "offer_passport": True,
    "show_prices": True,
    "show_note": True,
    "price_a3_bw": 10,
    "price_a3_color": 30,
    "offer_a3": False,
    "offer_a4_photos": True,
    "price_a4_photo_paper": 100,
    "price_a4_plain_photo": 30,
    "offer_both_sides": True,
    "offer_nepali": True,
    "extra_services": "",
    "wifi_name": "",
    "wifi_password": "",
}
cfg = dict(DEFAULTS)
if CFG_FILE.exists():
    cfg.update(json.loads(CFG_FILE.read_text(encoding="utf-8")))
# Environment variables override the settings file.
for key, env in (("shop_name", "SHOP_NAME"), ("public_url", "PUBLIC_URL"), ("admin_password", "ADMIN_PASSWORD"),
                 ("secret_key", "SECRET_KEY"), ("model", "BG_MODEL")):
    cfg[key] = os.environ.get(env) or cfg[key]
cfg["public_url"] = cfg["public_url"] or os.environ.get("RENDER_EXTERNAL_URL", "")
BG_ENABLED = os.environ.get("BG_REMOVAL", "on") != "off"
if not cfg["admin_password"]:
    cfg["admin_password"] = secrets.token_urlsafe(8)
if not cfg["secret_key"]:
    cfg["secret_key"] = secrets.token_hex(32)
CFG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

app = Flask(__name__)
app.secret_key = cfg["secret_key"]
app.config.update(MAX_CONTENT_LENGTH=40 * 1024 * 1024, SESSION_COOKIE_SAMESITE="Lax")
app.jinja_loader = DictLoader(PAGES)
Image.MAX_IMAGE_PIXELS = 40_000_000

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
DOC_EXT = {".pdf", ".doc", ".docx"}
BG_COLOURS = {"white": (255, 255, 255), "blue": (67, 142, 219), "red": (204, 0, 0)}
_model = None


def db():
    con = sqlite3.connect(DATA / "orders.db", timeout=20)
    con.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, created REAL, body TEXT)")
    return con


def save(order):
    with db() as con:
        con.execute("REPLACE INTO orders VALUES (?,?,?)", (order["id"], order["created"], json.dumps(order)))


def load(oid):
    with db() as con:
        row = con.execute("SELECT body FROM orders WHERE id=?", (oid,)).fetchone()
    if not row:
        abort(404)
    return json.loads(row[0])


def cleanup():
    limit = time.time() - cfg["delete_after_days"] * 86400
    with db() as con:
        for (oid,) in con.execute("SELECT id FROM orders WHERE created<?", (limit,)).fetchall():
            shutil.rmtree(DATA / oid, ignore_errors=True)
            con.execute("DELETE FROM orders WHERE id=?", (oid,))


def cut_out(img):
    global _model
    if _model is None:
        _model = new_session(cfg["model"])
    return remove(img, session=_model).convert("RGBA")


def passport_sheet(photo):
    """Eight 35x45 mm photos on a 4x6 inch sheet at 300 dpi."""
    w, h = 413, 531
    one = ImageOps.fit(photo, (w, h), Image.LANCZOS, centering=(0.5, 0.2))
    sheet = Image.new("RGB", (1800, 1200), "white")
    for row in range(2):
        for col in range(4):
            sheet.paste(one, (40 + col * (w + 22), 46 + row * (h + 46)))
    return sheet


PHOTO_PRICES = {"4x6": "price_photo_4x6", "passport": "price_passport_sheet",
                "a4_photo": "price_a4_photo_paper", "a4_plain": "price_a4_plain_photo"}


def a4_page(photo):
    """The whole photo, centred on an A4 page at 300 dpi, turned to suit its shape."""
    size = (3508, 2480) if photo.width > photo.height else (2480, 3508)
    page = Image.new("RGB", size, "white")
    fitted = ImageOps.contain(photo, (size[0] - 120, size[1] - 120), Image.LANCZOS)
    page.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
    return page


def process(upload, folder, opts):
    name = Path(upload.filename).name
    ext = Path(name).suffix.lower()
    if ext not in IMAGE_EXT | DOC_EXT:
        raise ValueError(f"{name}: this file type is not accepted.")
    stored = uuid.uuid4().hex
    original = folder / (stored + ext)
    upload.save(original)
    item = {"name": name, "original": original.name, "print": original.name, "image": ext in IMAGE_EXT,
            "pages": 1, "removed": False, "note": ""}
    if ext in IMAGE_EXT:
        try:
            img = ImageOps.exif_transpose(Image.open(original)).convert("RGBA")
        except Exception:
            raise ValueError(f"{name}: this photo could not be opened.")
        img.thumbnail((3000, 3000))
        flat = Image.new("RGB", img.size, "white")
        flat.paste(img, mask=img.split()[3])
        if opts["remove_bg"]:
            try:
                cut = cut_out(flat)
                flat = Image.new("RGB", cut.size, BG_COLOURS[opts["bg"]])
                flat.paste(cut, mask=cut.split()[3])
                item["removed"] = True
            except Exception:
                app.logger.exception("background removal failed")
                item["note"] = "Background could not be removed. The original will be printed."
        if opts["photo_type"] == "passport":
            flat = passport_sheet(flat)
        elif opts["photo_type"].startswith("a4"):
            flat = a4_page(flat)
        item["print"] = stored + "_print.jpg"
        flat.save(folder / item["print"], quality=95, dpi=(300, 300))
    elif ext == ".pdf":
        try:
            item["pages"] = len(PdfReader(original).pages)
        except Exception:
            raise ValueError(f"{name}: this PDF is damaged or password protected.")
    else:
        item["pages"] = opts["word_pages"]
        item["note"] = "Word file: the shop will check the page count."
    return item


def price(item, opts):
    copies = opts["copies"]
    if item["image"]:
        each = cfg[PHOTO_PRICES[opts["photo_type"]]]
        return each * copies + (cfg["price_bg_removal"] if item["removed"] else 0)
    size = "a3_" if opts["paper"] == "A3" else ""
    colour = "color" if opts["colour"] == "color" else "bw"
    rate = cfg[f"price_a3_{colour}"] if size else cfg[f"price_{colour}_page"]
    return rate * item["pages"] * copies


def extras():
    """Owner-defined services, one 'Name = price' per line."""
    found = []
    for line in cfg["extra_services"].splitlines():
        name, sep, cost = line.rpartition("=")
        if sep and name.strip() and cost.strip().isdecimal():
            found.append((name.strip(), int(cost)))
    return found


def next_token():
    with db() as con:
        rows = con.execute("SELECT body FROM orders").fetchall()
    return f"{max([int(json.loads(r[0])['token']) for r in rows], default=0) + 1:03d}"


def photo_choice(value):
    if value == "passport" and cfg["offer_passport"]:
        return value
    if value in ("a4_photo", "a4_plain") and cfg["offer_a4_photos"]:
        return value
    return "4x6"


def whole(value, high):
    try:
        return max(1, min(int(value), high))
    except (TypeError, ValueError):
        return 1


def admin_only(view):
    @wraps(view)
    def inner(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login"))
        if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
            abort(400)
        return view(*args, **kwargs)
    return inner


@app.context_processor
def common():
    nepali = cfg["offer_nepali"] and session.get("lang") == "ne"
    return {"T": lambda text: NE.get(text, text) if nepali else text, "nepali": nepali, "extras": extras(), "cfg": cfg, "bg_enabled": BG_ENABLED and cfg["offer_bg"], "has_logo": (HOME_DIR / "logo.png").exists()}


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "GET":
        return render_template("home.html", error=None)
    if not cfg["accept_orders"]:
        return render_template("home.html", error=None), 403
    cleanup()
    files = [f for f in request.files.getlist("files") if f.filename]
    phone = request.form.get("phone", "").strip()[:20]
    if not files or len(files) > 10 or not phone:
        return render_template("home.html", error="Add your phone number and 1 to 10 files."), 400
    opts = {
        "copies": whole(request.form.get("copies"), 100),
        "word_pages": whole(request.form.get("word_pages"), 500),
        "colour": "color" if request.form.get("colour") == "color" else "bw",
        "photo_type": photo_choice(request.form.get("photo_type")),
        "remove_bg": BG_ENABLED and cfg["offer_bg"] and "remove_bg" in request.form,
        "bg": request.form.get("bg") if request.form.get("bg") in BG_COLOURS else "white",
        "paper": "A3" if cfg["offer_a3"] and request.form.get("paper") == "A3" else "A4",
        "sides": "both" if cfg["offer_both_sides"] and request.form.get("sides") == "both" else "one",
    }
    oid = secrets.token_urlsafe(12)
    folder = DATA / oid
    folder.mkdir()
    try:
        items = [process(f, folder, opts) for f in files]
    except ValueError as e:
        shutil.rmtree(folder)
        return render_template("home.html", error=str(e)), 400
    for item in items:
        item["cost"] = price(item, opts)
    chosen = request.form.getlist("extra")
    services = [{"name": n, "cost": c * opts["copies"]} for n, c in extras() if n in chosen]
    save({"id": oid, "created": time.time(), "token": next_token(), "services": services, "phone": phone, "opts": opts,
          "items": items, "total": sum(i["cost"] for i in items + services), "status": "unpaid", "txn": "",
          "note": request.form.get("note", "").strip()[:300]})
    return redirect(url_for("order", oid=oid))


@app.route("/order/<oid>")
def order(oid):
    return render_template("order.html", o=load(oid))


@app.post("/order/<oid>/paid")
def paid(oid):
    o = load(oid)
    txn = request.form.get("txn", "").strip()[:60]
    if o["status"] in ("unpaid", "rejected") and (txn or (cfg["allow_cash"] and request.form.get("cash"))):
        o["txn"] = txn or "CASH at counter"
        o["status"] = "checking"
        save(o)
    return redirect(url_for("order", oid=oid))


@app.route("/file/<oid>/<int:n>")
def file(oid, n):
    o = load(oid)
    if n >= len(o["items"]):
        abort(404)
    item = o["items"][n]
    return send_file(DATA / oid / item["print"])


@app.route("/shop-qr")
def shop_qr():
    for path in (folder / name for folder in (HOME_DIR, BASE) for name in ("payment_qr.png", "payment_qr.jpg")):
        if path.exists():
            return send_file(path)
    abort(404)


@app.route("/admin/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if secrets.compare_digest(request.form.get("password", "").encode(), cfg["admin_password"].encode()):
            session["admin"] = True
            session["csrf"] = secrets.token_hex(16)
            return redirect(url_for("admin"))
        time.sleep(2)
        error = "Wrong password."
    return render_template("login.html", error=error)


@app.route("/admin")
@admin_only
def admin():
    with db() as con:
        rows = con.execute("SELECT body FROM orders ORDER BY created DESC").fetchall()
    orders = [json.loads(r[0]) for r in rows]
    midnight = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    today = [o for o in orders if o["created"] >= midnight]
    stats = {"orders": len(today), "sales": sum(o["total"] for o in today if o["status"] in ("paid", "ready")),
             "waiting": sum(o["status"] == "checking" for o in orders)}
    find = request.args.get("find", "").strip().lstrip("#")
    if find:
        orders = [o for o in orders if find in o["phone"] or find in o["token"]]
    return render_template("admin.html", orders=orders, stats=stats, find=find)


@app.route("/admin/orders.csv")
@admin_only
def export():
    with db() as con:
        rows = con.execute("SELECT body FROM orders ORDER BY created").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Token", "Date", "Phone", "Total Rs", "Status", "Transaction"])
    safe = lambda v: "'" + v if v[:1] in ("=", "+", "-", "@") else v
    for o in (json.loads(r[0]) for r in rows):
        writer.writerow([o["token"], time.strftime("%Y-%m-%d %H:%M", time.localtime(o["created"])),
                         safe(o["phone"]), o["total"], o["status"], safe(o["txn"])])
    return send_file(io.BytesIO(out.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                     as_attachment=True, download_name="orders.csv")


@app.route("/lang/<code>")
def language(code):
    session["lang"] = "ne" if code == "ne" else "en"
    return redirect(url_for("home"))


@app.post("/order/<oid>/cancel")
def cancel(oid):
    if load(oid)["status"] in ("unpaid", "rejected"):
        shutil.rmtree(DATA / oid, ignore_errors=True)
        with db() as con:
            con.execute("DELETE FROM orders WHERE id=?", (oid,))
    return redirect(url_for("home"))


@app.route("/admin/wifi.png")
@admin_only
def wifi_png():
    if not cfg["wifi_name"]:
        abort(404)
    esc = lambda v: re.sub(r'([\\;,:"])', r"\\\1", v)
    kind = "WPA" if cfg["wifi_password"] else "nopass"
    buf = io.BytesIO()
    qrcode.make(f"WIFI:T:{kind};S:{esc(cfg['wifi_name'])};P:{esc(cfg['wifi_password'])};;", box_size=10).save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png", max_age=0)


@app.post("/admin/<oid>/<action>")
@admin_only
def act(oid, action):
    o = load(oid)
    moves = {"confirm": ("checking", "paid"), "reject": ("checking", "rejected"), "ready": ("paid", "ready")}
    if action == "delete":
        shutil.rmtree(DATA / oid, ignore_errors=True)
        with db() as con:
            con.execute("DELETE FROM orders WHERE id=?", (oid,))
    elif action in moves and o["status"] == moves[action][0]:
        o["status"] = moves[action][1]
        save(o)
    return redirect(url_for("admin"))


PRICES = [("price_bw_page", "Black & white page"), ("price_color_page", "Colour page"),
          ("price_photo_4x6", "4×6 photo"), ("price_passport_sheet", "Passport sheet (8 photos)"),
          ("price_bg_removal", "Background removal, per photo"),
          ("price_a4_photo_paper", "A4 photo on photo paper"), ("price_a4_plain_photo", "A4 photo on normal paper"),
          ("price_a3_bw", "A3 black & white page"), ("price_a3_color", "A3 colour page")]


TEXTS = [("heading", "Big heading (empty = shop name)", 80), ("welcome_text", "Welcome message", 500),
         ("notice", "Highlighted notice, e.g. holiday hours", 300), ("footer_text", "Footer: address, phone, hours", 300),
         ("poster_title", "QR poster title", 60), ("closed_message", "Message when orders are off", 300),
         ("extra_services", "Extra services, one per line, like: Lamination = 50", 1000),
         ("wifi_name", "Shop Wi-Fi name (adds a Wi-Fi QR to the poster)", 32),
         ("wifi_password", "Shop Wi-Fi password", 63)]
SWITCHES = [("accept_orders", "Accept online orders"), ("allow_cash", "Allow cash at the counter"),
            ("offer_bg", "Offer background removal"), ("offer_passport", "Offer passport photo sheet"),
            ("show_prices", "Show price list"), ("show_note", "Show 'Note for the shop' box"),
            ("offer_a3", "Offer A3 paper"), ("offer_a4_photos", "Offer A4 size photos"), ("offer_both_sides", "Offer printing on both sides"),
            ("offer_nepali", "Let customers choose Nepali")]


@app.route("/logo")
def logo():
    if not (HOME_DIR / "logo.png").exists():
        abort(404)
    return send_file(HOME_DIR / "logo.png", max_age=0)


@app.route("/admin/settings", methods=["GET", "POST"])
@admin_only
def settings():
    message = error = None
    if request.method == "POST":
        try:
            new = {key: int(request.form[key]) for key, _ in PRICES}
            new["delete_after_days"] = int(request.form["delete_after_days"])
            new["shop_name"] = request.form["shop_name"].strip()[:60]
            if not new["shop_name"] or new["delete_after_days"] < 1 or any(new[k] < 0 for k, _ in PRICES):
                raise ValueError
            for key, _, limit in TEXTS:
                new[key] = request.form.get(key, "").strip()[:limit]
            for key, _ in SWITCHES:
                new[key] = key in request.form
            for key in ("main_color", "page_color"):
                new[key] = request.form.get(key, cfg[key])
                if not re.fullmatch("#[0-9a-fA-F]{6}", new[key]):
                    raise ValueError
            logo_file = request.files.get("logo")
            logo_image = None
            if logo_file and logo_file.filename:
                try:
                    logo_image = Image.open(logo_file.stream).convert("RGBA")
                except Exception:
                    raise ValueError
            upload = request.files.get("qr")
            if upload and upload.filename:
                try:
                    picture = Image.open(upload.stream).convert("RGB")
                except Exception:
                    raise ValueError
                picture.thumbnail((1200, 1200))
                picture.save(HOME_DIR / "payment_qr.png")
            if "remove_logo" in request.form:
                (HOME_DIR / "logo.png").unlink(missing_ok=True)
            if logo_image:
                logo_image.thumbnail((600, 600))
                logo_image.save(HOME_DIR / "logo.png")
            cfg.update(new)
            CFG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            message = "Saved."
        except (KeyError, ValueError):
            error = "Not saved. Use whole numbers for prices, at least 1 day, and pictures for the logo and QR."
    has_qr = any((f / n).exists() for f in (HOME_DIR, BASE) for n in ("payment_qr.png", "payment_qr.jpg"))
    return render_template("settings.html", prices=PRICES, texts=TEXTS, switches=SWITCHES, message=message, error=error, has_qr=has_qr)


@app.route("/admin/qr.png")
@admin_only
def qr_png():
    buf = io.BytesIO()
    qrcode.make(cfg["public_url"] or request.url_root, box_size=14).save(buf, "PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/admin/poster")
@admin_only
def poster():
    return render_template("poster.html", link=cfg["public_url"] or request.url_root)


if __name__ == "__main__":
    from waitress import serve
    port = int(os.environ.get("PORT", 8000))
    print(f"\nCustomer page:  http://localhost:{port}/\nShop dashboard: http://localhost:{port}/admin"
          f"\nPassword:       {cfg['admin_password']}\n")
    serve(app, host="0.0.0.0", port=port, threads=4)
