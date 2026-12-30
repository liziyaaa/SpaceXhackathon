"""公网取图服务。反向代理须重设协议和来源头，应用只监听本机。

流程：管理员在 /ops/ 生成一局取图码（四位码 + 90 秒二维码）。玩家扫码即取图，
错过二维码可在首页凭四位码下载，24 小时内有效。不设工作人员确认环节。
"""
import base64
import hashlib
import hmac
import io
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import time
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

import qrcode
import devices
from django.conf import settings
from django.core.wsgi import get_wsgi_application
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token, rotate_token
from django.urls import path, re_path
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST, require_http_methods

BASE = Path(__file__).resolve().parent
HOST = os.environ["SX_HOST"]
DB = Path(os.environ["STATE_DIRECTORY"]) / "service.sqlite3"
# 侧台与看板共用一个管理员口令，沿用既有 SX_OPS 摘要，无需改服务器配置。
ADMIN = os.environ["SX_OPS"]
ROLE = "admin"
if (not re.fullmatch(r"[a-z0-9.-]+", HOST) or len(os.environ["SX_SECRET"]) < 48
        or not re.fullmatch("[a-f0-9]{64}", ADMIN)):
    raise RuntimeError("请检查服务域名、签名密钥与管理员口令摘要")

settings.configure(
    SECRET_KEY=os.environ["SX_SECRET"], ROOT_URLCONF=__name__, DEBUG=False,
    ALLOWED_HOSTS=[HOST], SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    CSRF_COOKIE_NAME="__Host-sxcsrf", CSRF_COOKIE_SECURE=True, CSRF_COOKIE_SAMESITE="Strict",
    DATA_UPLOAD_MAX_MEMORY_SIZE=16384, DATA_UPLOAD_MAX_NUMBER_FIELDS=8,
    DATA_UPLOAD_MAX_NUMBER_FILES=0, FILE_UPLOAD_MAX_MEMORY_SIZE=16384,
    MIDDLEWARE=[__name__+".guard", "django.middleware.csrf.CsrfViewMiddleware"],
)
LOGIN_LIFE, QR_LIFE, ROUND_LIFE = 12*3600, 90, 24*3600
UUID = r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}"
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, role TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS failures (source TEXT PRIMARY KEY, count INTEGER, expires INTEGER);
CREATE TABLE IF NOT EXISTS rounds (id TEXT PRIMARY KEY, ticket TEXT UNIQUE, qr_expires INTEGER,
    code TEXT UNIQUE, expires INTEGER, claimed INTEGER DEFAULT 0, saved INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS grants (round_id TEXT, proof TEXT, expires INTEGER,
    PRIMARY KEY (round_id, proof));
CREATE TABLE IF NOT EXISTS used (id TEXT PRIMARY KEY, expires INTEGER);
CREATE TABLE IF NOT EXISTS stats (id INTEGER PRIMARY KEY, created INTEGER, claimed INTEGER, saved INTEGER);
INSERT OR IGNORE INTO stats VALUES (1,0,0,0);
CREATE TABLE IF NOT EXISTS held_codes(code TEXT PRIMARY KEY, expires INTEGER);
""" + devices.SCHEMA


@contextmanager
def transaction():
    db = sqlite3.connect(DB, timeout=4)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA secure_delete=ON')
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            for table in ("sessions", "failures", "rounds", "grants", "used", "captures", "held_codes"):
                db.execute(f"DELETE FROM {table} WHERE expires <= ?", (now,))
            db.execute("DELETE FROM grants WHERE round_id NOT IN (SELECT id FROM rounds)")
            yield db
    finally:
        db.close()


def digest(value):
    return hmac.digest(settings.SECRET_KEY.encode(), value.encode(), "sha256").hex()


def error(message="取图已结束或已过期", status=410):
    return JsonResponse({"error": message}, status=status)


def guard(handler):
    def check(request):
        if request.get_host() != HOST or not request.is_secure():
            return HttpResponse(status=400)
        if (request.method == "POST" and not request.path.startswith('/api/device/v1/')
                and request.content_type != "application/x-www-form-urlencoded"):
            return error("仅接收表单，不接收文件", 415)
        response = handler(request)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        # 浏览器表单需要同源 Origin 才能通过 HTTPS CSRF 校验。
        response["Referrer-Policy"] = "same-origin"
        response["X-Frame-Options"] = "DENY"
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'; style-src 'self' 'unsafe-inline'")
        if request.path.startswith("/ops/") and request.path.endswith((".js", ".css", ".png", ".webmanifest", "offline.html")):
            response["Cache-Control"] = "no-cache"
        return response
    return check


def cookie(response, name, secret, lifetime):
    response.set_cookie("__Host-"+name, secret, secure=True, httponly=True,
                        max_age=lifetime, path="/", samesite="Lax")
    return response


def session(request, db):
    token = digest(request.COOKIES.get("__Host-"+ROLE, ""))
    if db.execute("SELECT 1 FROM sessions WHERE id=? AND role=?", (token, ROLE)).fetchone():
        return token


def access(view):
    @wraps(view)
    def checked(request):
        with transaction() as db:
            token = session(request, db)
            if not token:
                return error("登录已失效，请重新登录", 401)
            return view(request, db, token)
    return checked


@require_http_methods(["GET", "POST", "HEAD"])
@ensure_csrf_cookie
def portal(request):
    status, message = 200, ""
    with transaction() as db:
        active = session(request, db)
        if request.method in ("GET", "HEAD") and active:
            return page(request, "console.html")
        if request.method == "POST":
            if request.POST.get("logout") == "1":
                if active:
                    db.execute("DELETE FROM sessions WHERE id=?", (active,))
                return cookie(HttpResponseRedirect("/ops/"), ROLE, "", 0)
            ip = request.META.get("HTTP_X_REAL_IP") or request.META["REMOTE_ADDR"]
            source = digest(ROLE+":"+ip)
            row = db.execute("SELECT count FROM failures WHERE source=?", (source,)).fetchone()
            if row and row[0] >= 8:
                status, message = 429, "尝试过多，请稍后再试。"
            elif hmac.compare_digest(hashlib.sha256(request.POST.get("password", "").encode()).hexdigest(), ADMIN):
                secret = secrets.token_urlsafe(32)
                db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(secret), ROLE, int(time.time())+LOGIN_LIFE))
                db.execute("DELETE FROM failures WHERE source=?", (source,))
                rotate_token(request)
                return cookie(HttpResponseRedirect("/ops/"), ROLE, secret, LOGIN_LIFE)
            else:
                db.execute("INSERT INTO failures VALUES (?,1,?) ON CONFLICT(source) DO UPDATE SET count=count+1",
                           (source, int(time.time())+300))
                status, message = 403, "口令有误，请确认你是管理员。"
    html = (BASE/"public/login.html").read_text(encoding="utf-8")
    return HttpResponse(html.replace("@csrf@", get_token(request)).replace("@error@", message), status=status)


@require_http_methods(["GET", "HEAD"])
def page(request, name):
    file = BASE/"public"/name
    if not file.is_file():
        return HttpResponse(status=404)
    kind = {".webmanifest": "application/manifest+json", ".js": "text/javascript", ".svg": "image/svg+xml",
            ".html": "text/html; charset=utf-8"}.get(file.suffix) or mimetypes.guess_type(name)[0]
    return HttpResponse(file.read_bytes(), content_type=kind)


@require_http_methods(["GET", "HEAD"])
@ensure_csrf_cookie
def home(request):
    return page(request, "home.html")


@require_http_methods(["GET", "HEAD"])
def board(request):
    with transaction() as db:
        if not session(request, db):
            return HttpResponseRedirect("/ops/")
    return page(request, "ops/index.html")


@require_GET
@ensure_csrf_cookie
def boot(request):
    return JsonResponse({"ok": True})


@require_GET
@access
def desk(request, db, token):
    return JsonResponse({"ok": True, "sampleOnly": False})


def ticket(key, qr_expires):
    return digest(f'pickup:{key}:{qr_expires}')


def publish(db, key, now=None):
    if now is None:
        now = int(time.time())
    occupied = {row[0] for row in db.execute('SELECT code FROM rounds UNION SELECT code FROM held_codes')}
    if len(occupied) >= 10000:
        return None
    code = secrets.choice([f'{i:04d}' for i in range(10000) if f'{i:04d}' not in occupied])
    db.execute('INSERT INTO rounds(id,ticket,qr_expires,code,expires) VALUES(?,?,?,?,?)',
               (key, digest(ticket(key, now+QR_LIFE)), now+QR_LIFE, code, now+ROUND_LIFE))
    # Deleted albums must not direct a returning player to a different visitor's pictures.
    db.execute('INSERT INTO held_codes VALUES(?,?)', (code, now+ROUND_LIFE))
    db.execute('INSERT OR REPLACE INTO used VALUES(?,?)', (digest(key), now+ROUND_LIFE))
    db.execute('UPDATE stats SET created=created+1')
    return now+ROUND_LIFE


def pickup(db, key, include_qr=True, now=None):
    if now is None:
        now = int(time.time())
    row = db.execute('SELECT code,qr_expires FROM rounds WHERE id=?', (key,)).fetchone()
    seconds = row['qr_expires'] - now if row else 0
    if seconds <= 0:
        return {'seconds': 0}
    link = f"https://{HOST}/take/#{ticket(key, row['qr_expires'])}"
    result = {'link': link, 'code': row['code'], 'seconds': seconds, 'life': ROUND_LIFE}
    if include_qr:
        image = io.BytesIO()
        qrcode.make(link, box_size=8, border=4).save(image, format='PNG')
        result['qr'] = base64.b64encode(image.getvalue()).decode()
    return result


@require_GET
@access
def screen(request, db, token):
    latest = db.execute("""SELECT r.id FROM rounds r JOIN display d ON r.id=d.session_id
                           WHERE r.qr_expires>?""", (int(time.time()),)).fetchone()
    if not latest:
        return JsonResponse({'seconds': 0})
    key = latest['id']
    if request.GET.get('seen') == key:
        return JsonResponse({'round': key})
    return JsonResponse({'round': key, **pickup(db, key)})


@require_POST
@access
def issue(request, db, token):
    key = request.POST.get("round", "")
    if (set(request.POST) != {"round", "agree"} or request.POST.get("agree") != "yes"
            or not re.fullmatch(UUID, key)):
        return error("请核对场次和领取意愿", 400)
    if db.execute("SELECT 1 FROM used WHERE id=?", (digest(key),)).fetchone():
        return error("这一局已受理，不能重复创建", 409)
    now = int(time.time())
    if not publish(db, key, now):
        return error('取图码已用完', 503)
    return JsonResponse(pickup(db, key, now=now))


@require_POST
@access
def cancel(request, db, token):
    key = request.POST.get("round", "")
    if not db.execute("DELETE FROM rounds WHERE id=?", (key,)).rowcount:
        return error()
    db.execute("DELETE FROM grants WHERE round_id=?", (key,))
    return JsonResponse({"ok": True})


def grant(db, row):
    """给当前浏览器发放本局访问权。同一局可由多个浏览器凭码或二维码领取。"""
    secret = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("INSERT OR IGNORE INTO grants VALUES(?,?,?)", (row["id"], digest(secret), row["expires"]))
    if not row["claimed"]:
        db.execute("UPDATE rounds SET claimed=1 WHERE id=?", (row["id"],))
        db.execute("UPDATE stats SET claimed=claimed+1")
    response = JsonResponse({"round": row["id"], "code": row["code"], "seconds": max(0, row["expires"]-now)})
    return cookie(response, "claim-"+row["id"], secret, max(1, row["expires"]-now))


@require_POST
def pair(request):
    with transaction() as db:
        row = db.execute("SELECT * FROM rounds WHERE ticket=?", (digest(request.POST.get("ticket", "")),)).fetchone()
        if not row or row["qr_expires"] <= int(time.time()):
            return error("二维码已失效，请到网站首页输入四位取图码")
        return grant(db, row)


@require_POST
def claim(request):
    code = request.POST.get("code", "")
    if set(request.POST) != {"code"} or not re.fullmatch(r"[0-9]{4}", code):
        return error("请输入四位数字取图码", 400)
    ip = request.META.get("HTTP_X_REAL_IP") or request.META["REMOTE_ADDR"]
    source = digest("code:"+ip)
    with transaction() as db:
        row = db.execute("SELECT count FROM failures WHERE source=?", (source,)).fetchone()
        if row and row[0] >= 8:
            return error("尝试过多，请稍后再试", 429)
        found = db.execute("SELECT * FROM rounds WHERE code=?", (code,)).fetchone()
        if not found:
            db.execute("INSERT INTO failures VALUES(?,1,?) ON CONFLICT(source) DO UPDATE SET count=count+1",
                       (source, int(time.time())+300))
            return error("没有找到这个取图码，请核对后重试", 404)
        db.execute("DELETE FROM failures WHERE source=?", (source,))
        return grant(db, found)


@require_http_methods(["GET", "POST"])
def album(request, key, side=None):
    if (side == "remove") != (request.method == "POST"):
        return HttpResponse(status=405)
    proof = digest(request.COOKIES.get("__Host-claim-"+key, ""))
    with transaction() as db:
        row = db.execute("SELECT * FROM rounds WHERE id=?", (key,)).fetchone()
        if not row:
            return error()
        if not db.execute("SELECT 1 FROM grants WHERE round_id=? AND proof=?", (key, proof)).fetchone():
            return error("这台设备没有本局的领取权限，请重新扫码或输入取图码")
        paired = bool(db.execute('SELECT 1 FROM captures WHERE id=?', (key,)).fetchone())
        if not side:
            return JsonResponse({"ready": True, "paired": paired, "code": row["code"], "seconds": max(0, row["expires"]-int(time.time()))})
        if side == "remove":
            db.execute("DELETE FROM rounds WHERE id=?", (key,))
            db.execute("DELETE FROM grants WHERE round_id=?", (key,))
            return cookie(JsonResponse({"ok": True}), "claim-"+key, "", 0)
        if paired:
            picture = db.execute('SELECT data FROM frames WHERE session_id=? AND role=? AND complete=1',
                                 (key, side)).fetchone()
            if not picture:
                return error()
            response = HttpResponse(picture['data'], content_type='image/jpeg')
        else:
            response = sample(request, side)
        if request.GET.get("download") == "1":
            response["Content-Disposition"] = f'attachment; filename="SlideX-{side}.jpg"'
            if not row["saved"]:
                db.execute("UPDATE rounds SET saved=1 WHERE id=?", (key,))
                db.execute("UPDATE stats SET saved=saved+1")
        return response


@require_GET
@access
def overview(request, db, token):
    return JsonResponse(dict(db.execute("SELECT created,claimed,saved FROM stats WHERE id=1").fetchone()))


@require_GET
def sample(request, side):
    return HttpResponse((BASE/"sample"/(side+".jpg")).read_bytes(), content_type="image/jpeg")


@require_http_methods(["GET", "HEAD"])
def health(request):
    with transaction() as db:
        db.execute("SELECT 1 FROM stats").fetchone()
    return JsonResponse({"ok": True})


device = devices.endpoint(transaction, digest, publish, pickup)
urlpatterns = [
    path('api/device/v1/pending/', device, {'action': 'pending'}),
    re_path(rf'^api/device/v1/(?P<key>{UUID})/(?P<action>start|arm|consent|cancel|status)/$', device),
    re_path(rf'^api/device/v1/(?P<key>{UUID})/(?P<action>parts)/(?P<index>[0-9]{{1,2}})/$', device),
    path('api/screen/', screen),
    path("", home), path("ops/", portal), path("ops/board/", board),
    path("health/", health), path("take/", page, {"name": "take.html"}),
    path("card/", page, {"name": "take.html"}),
    path("ops/offline.html", page, {"name": "ops/offline.html"}),
    re_path(r"^(?P<name>(?:ops/)?[a-z0-9-]+\.(?:js|css|webmanifest|png|svg))$", page),
    re_path(r"^sample/(?P<side>entry|exit)\.jpg$", sample),
    path("api/start/", boot), path("api/desk/", desk), path("api/overview/", overview),
    path("api/issue/", issue), path("api/cancel/", cancel),
    path("api/pair/", pair), path("api/code/", claim),
    re_path(r"^api/album/(?P<key>[a-f0-9-]{36})/(?:(?P<side>entry|exit|remove)/)?$", album),
]

if __name__ == "__main__":
    if sys.argv[1:] == ["init"]:
        with sqlite3.connect(DB) as connection:
            connection.executescript(SCHEMA)
    elif sys.argv[1:] == ["clean"]:
        with transaction():
            pass
    else:
        raise SystemExit("用法: python live.py init | clean")
else:
    application = get_wsgi_application()
