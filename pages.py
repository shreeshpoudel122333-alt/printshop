"""All page templates."""
LAYOUT = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{{ cfg.shop_name }}</title>{% block head %}{% endblock %}
<style>
body{font-family:system-ui,sans-serif;background:{{ cfg.page_color }};margin:0;color:#172033}
main{max-width:640px;margin:0 auto;padding:16px}
.card{background:#fff;border-radius:14px;padding:18px;margin-bottom:14px;box-shadow:0 1px 4px #0001}
h1{font-size:1.4rem;color:{{ cfg.main_color }}}.logo{display:block;max-height:110px;max-width:100%;margin:0 auto}.text{white-space:pre-line}label{display:block;margin:12px 0 4px;font-weight:600}
input,select,textarea{width:100%;box-sizing:border-box;padding:11px;border:1px solid #c7cfdd;border-radius:9px;font-size:1rem}
input[type=checkbox]{width:auto;margin-right:8px}
button,.btn{background:{{ cfg.main_color }};color:#fff;border:0;border-radius:9px;padding:12px 18px;font-size:1rem;cursor:pointer;text-decoration:none;display:inline-block;margin:4px 4px 0 0}
button.wide{width:100%;margin-top:14px}button.plain{background:#64748b}button.bad{background:#b91c1c}
img.preview{max-width:100%;max-height:260px;border:1px solid #ddd;display:block;margin:8px 0}
.error{background:#fee2e2;color:#991b1b;padding:10px;border-radius:9px}.muted{color:#64748b;font-size:.9rem}
.total{font-size:1.5rem;font-weight:700}
@media print{.noprint{display:none}body{background:#fff}.card{box-shadow:none}}
</style></head><body><main>{% block body %}{% endblock %}</main></body></html>"""

HOME = """{% extends "layout.html" %}{% block body %}
{% if has_logo %}<img class="logo" src="{{ url_for('logo') }}" alt="{{ cfg.shop_name }}">{% endif %}
<h1>{{ cfg.heading or cfg.shop_name }}</h1>
{% if cfg.welcome_text %}<p class="text">{{ cfg.welcome_text }}</p>{% endif %}
{% if cfg.notice %}<p class="card text"><b>{{ cfg.notice }}</b></p>{% endif %}
{% if cfg.show_prices %}<p class="muted">Black &amp; white Rs {{ cfg.price_bw_page }}/page · Colour Rs {{ cfg.price_color_page }}/page ·
4×6 photo Rs {{ cfg.price_photo_4x6 }}{% if cfg.offer_passport %} · 8 passport photos Rs {{ cfg.price_passport_sheet }}{% endif %}{% if bg_enabled %} · Background removal Rs {{ cfg.price_bg_removal }}/photo{% endif %}</p>{% endif %}
{% if error %}<p class="error">{{ error }}</p>{% endif %}
{% if not cfg.accept_orders %}<p class="card text">{{ cfg.closed_message }}</p>{% else %}
<form class="card" method="post" enctype="multipart/form-data"
 onsubmit="var b=this.querySelector('button');b.disabled=true;b.textContent='Uploading and processing, please wait…'">
<label>Files (photo, PDF, Word)</label><input type="file" name="files" multiple required accept=".jpg,.jpeg,.png,.webp,.pdf,.doc,.docx">
<label>Phone number</label><input name="phone" type="tel" required maxlength="20">
<label>Copies of each</label><input name="copies" type="number" value="1" min="1" max="100">
<label>Document colour</label><select name="colour"><option value="bw">Black &amp; white</option><option value="color">Colour</option></select>
<label>Pages in each Word file (skip for PDF and photos)</label><input name="word_pages" type="number" value="1" min="1">
<label>Photo type</label><select name="photo_type"><option value="4x6">4×6 photo</option>{% if cfg.offer_passport %}<option value="passport">Passport size (8 on one sheet)</option>{% endif %}</select>
{% if bg_enabled %}<label><input type="checkbox" name="remove_bg">Remove photo background automatically</label>
<label>New background colour</label><select name="bg"><option value="white">White</option><option value="blue">Blue</option><option value="red">Red</option></select>{% endif %}
{% if cfg.show_note %}<label>Note for the shop</label><textarea name="note" maxlength="300"></textarea>{% endif %}
<button class="wide">Upload and see price</button>
<p class="muted">Your files are deleted after {{ cfg.delete_after_days }} days.</p>
</form>{% endif %}
{% if cfg.footer_text %}<p class="muted text" style="text-align:center">{{ cfg.footer_text }}</p>{% endif %}{% endblock %}"""

ORDER = """{% extends "layout.html" %}
{% block head %}{% if o.status in ['checking','paid'] %}<meta http-equiv="refresh" content="8">{% endif %}{% endblock %}
{% block body %}<h1>Token #{{ o.token }}</h1>
<div class="card">{% for i in o['items'] %}<p><b>{{ i.name }}</b> — Rs {{ i.cost }}
<span class="muted">{% if not i.image %}({{ i.pages }} page(s)){% endif %}</span></p>
{% if i.image %}<img class="preview" src="{{ url_for('file', oid=o.id, n=loop.index0) }}" alt="Print preview">{% endif %}
{% if i.note %}<p class="muted">{{ i.note }}</p>{% endif %}{% endfor %}
<p class="total">Total: Rs {{ o.total }}</p></div>
<div class="card">
{% if o.status in ['unpaid','rejected'] %}
{% if o.status == 'rejected' %}<p class="error">Payment not found. Check the transaction ID and send it again.</p>{% endif %}
<p>Scan and pay <b>Rs {{ o.total }}</b>. Write <b>{{ o.token }}</b> in the remarks.</p>
<img class="preview" src="{{ url_for('shop_qr') }}" alt="Shop payment QR (ask at the counter)">
<form method="post" action="{{ url_for('paid', oid=o.id) }}">
<label>Transaction ID</label><input name="txn" maxlength="60">
<button class="wide">I have paid</button>
{% if cfg.allow_cash %}<button class="wide plain" name="cash" value="1">I will pay cash at the counter</button>{% endif %}</form>
<p><a href="{{ url_for('home') }}">Not happy with the preview? Upload again</a></p>
{% elif o.status == 'checking' %}<p>⏳ Waiting for the shop to confirm your payment. Keep this page open.</p>
{% elif o.status == 'paid' %}<p>✅ Payment confirmed. Your order is being printed.</p>
{% else %}<p>🎉 Ready! Collect it with token #{{ o.token }}.</p>{% endif %}
</div>{% endblock %}"""

LOGIN = """{% extends "layout.html" %}{% block body %}<form class="card" method="post"><h1>Shop login</h1>
{% if error %}<p class="error">{{ error }}</p>{% endif %}<input type="password" name="password" required autofocus>
<button class="wide">Log in</button></form>{% endblock %}"""

ADMIN = """{% extends "layout.html" %}
{% block head %}<meta http-equiv="refresh" content="15">{% endblock %}
{% block body %}<h1>Orders</h1><p><a class="btn" href="{{ url_for('poster') }}">Print QR poster</a>
<a class="btn plain" href="{{ url_for('settings') }}">Settings</a></p>
{% for o in orders %}<div class="card"><b>#{{ o.token }}</b> · {{ o.phone }} · Rs {{ o.total }} · <b>{{ o.status|upper }}</b>
<p class="muted">{{ o.opts.copies }} copies · {{ 'colour' if o.opts.colour=='color' else 'B&W' }} · {{ o.opts.photo_type }}
{% if o.txn %}· Txn: {{ o.txn }}{% endif %}{% if o.note %}<br>Note: {{ o.note }}{% endif %}</p>
{% for i in o['items'] %}<p>{{ i.name }} — {{ i.pages }} page(s)
{% if o.status in ['paid','ready'] %}<a href="{{ url_for('file', oid=o.id, n=loop.index0) }}" target="_blank">Open to print</a>{% endif %}</p>{% endfor %}
{% set buttons = {'checking':[('confirm','Confirm payment',''),('reject','Not received','bad')],'paid':[('ready','Mark ready','')]} %}
{% for a,text,css in buttons.get(o.status, []) + [('delete','Delete','plain')] %}
<form method="post" action="{{ url_for('act', oid=o.id, action=a) }}" style="display:inline">
<input type="hidden" name="csrf" value="{{ session.csrf }}"><button class="{{ css }}">{{ text }}</button></form>{% endfor %}
</div>{% else %}<p>No orders yet.</p>{% endfor %}{% endblock %}"""

POSTER = """{% extends "layout.html" %}{% block body %}<div class="card" style="text-align:center">
<h1 style="font-size:2rem">{{ cfg.shop_name }}</h1>{% if has_logo %}<img class="logo" src="{{ url_for('logo') }}" alt="">{% endif %}<h2>{{ cfg.poster_title }}</h2>
<img src="{{ url_for('qr_png') }}" style="width:80%" alt="QR code">
<p>Upload → Pay → Collect</p><p class="muted">{{ link }}</p>
<button class="noprint" onclick="print()">Print poster</button></div>{% endblock %}"""

SETTINGS = """{% extends "layout.html" %}{% block body %}<h1>Settings</h1>
<p><a href="{{ url_for('admin') }}">← Back to orders</a></p>
{% if message %}<p class="card">✅ {{ message }}</p>{% endif %}{% if error %}<p class="error">{{ error }}</p>{% endif %}
<form class="card" method="post" enctype="multipart/form-data">
<input type="hidden" name="csrf" value="{{ session.csrf }}">
<label>Shop name</label><input name="shop_name" value="{{ cfg.shop_name }}" required maxlength="60">
{% for key, text in prices %}<label>{{ text }} (Rs)</label><input type="number" min="0" name="{{ key }}" value="{{ cfg[key] }}" required>{% endfor %}
<label>Delete customer files after (days)</label><input type="number" min="1" name="delete_after_days" value="{{ cfg.delete_after_days }}" required>
<h2>Look</h2>
<label>Logo</label>{% if has_logo %}<img class="preview" src="{{ url_for('logo') }}" alt="Current logo"><label><input type="checkbox" name="remove_logo">Remove logo</label>{% endif %}
<input type="file" name="logo" accept=".png,.jpg,.jpeg,.webp">
<label>Button and heading colour</label><input type="color" name="main_color" value="{{ cfg.main_color }}" style="height:44px">
<label>Page background colour</label><input type="color" name="page_color" value="{{ cfg.page_color }}" style="height:44px">
<h2>Text</h2>
{% for key, text, limit in texts %}<label>{{ text }}</label><textarea name="{{ key }}" maxlength="{{ limit }}" rows="2">{{ cfg[key] }}</textarea>{% endfor %}
<h2>Services</h2>
{% for key, text in switches %}<label><input type="checkbox" name="{{ key }}" {% if cfg[key] %}checked{% endif %}>{{ text }}</label>{% endfor %}
<h2>Payment</h2>
<label>Payment QR (eSewa / Khalti / Fonepay)</label>
{% if has_qr %}<img class="preview" src="{{ url_for('shop_qr') }}" alt="Current payment QR">{% else %}<p class="muted">No QR uploaded yet.</p>{% endif %}
<input type="file" name="qr" accept=".png,.jpg,.jpeg">
<button class="wide">Save</button></form>{% endblock %}"""

PAGES = {"settings.html": SETTINGS, "layout.html": LAYOUT, "home.html": HOME, "order.html": ORDER, "login.html": LOGIN,
         "admin.html": ADMIN, "poster.html": POSTER}
