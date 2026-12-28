"""公网插画服务。反向代理须重设协议和来源头，应用只监听本机。"""
import base64
import hashlib
import hmac
import io
import json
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
ROLES = {"desk": ("二楼侧台", "/", os.environ["SX_DESK"]),
         "ops": ("运营看板", "/ops/", os.environ["SX_OPS"])}
if (not re.fullmatch(r"[a-z0-9.-]+", HOST) or len(os.environ["SX_SECRET"]) < 48
        or any(not re.fullmatch("[a-f0-9]{64}", r[2]) for r in ROLES.values())
        or ROLES["desk"][2] == ROLES["ops"][2]):
    raise RuntimeError("请检查服务域名、签名密钥与两个独立的口令摘要")

settings.configure(
    SECRET_KEY=os.environ["SX_SECRET"], ROOT_URLCONF=__name__, DEBUG=False,
    ALLOWED_HOSTS=[HOST], SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    CSRF_COOKIE_NAME="__Host-sxcsrf", CSRF_COOKIE_SECURE=True, CSRF_COOKIE_SAMESITE="Strict",
    DATA_UPLOAD_MAX_MEMORY_SIZE=16384, DATA_UPLOAD_MAX_NUMBER_FIELDS=8,
    DATA_UPLOAD_MAX_NUMBER_FILES=0, FILE_UPLOAD_MAX_MEMORY_SIZE=16384,
    MIDDLEWARE=[__name__+".guard", "django.middleware.csrf.CsrfViewMiddleware"],
)
LOGIN_LIFE, QR_LIFE, ALBUM_LIFE = 12*3600, 90, 24*3600
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, role TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS failures (source TEXT PRIMARY KEY, count INTEGER, expires INTEGER);
CREATE TABLE IF NOT EXISTS albums (id TEXT PRIMARY KEY, station TEXT UNIQUE, ticket TEXT UNIQUE,
    pins TEXT DEFAULT '{}', tries INTEGER DEFAULT 0, owner TEXT, expires INTEGER, saved INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS used (id TEXT PRIMARY KEY, expires INTEGER);
CREATE TABLE IF NOT EXISTS stats (id INTEGER PRIMARY KEY, created INTEGER, claimed INTEGER, saved INTEGER);
INSERT OR IGNORE INTO stats VALUES (1,0,0,0);
"""


@contextmanager
def transaction():
    db = sqlite3.connect(DB, timeout=4)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            for table in ("sessions", "failures", "albums", "used"):
                db.execute(f"DELETE FROM {table} WHERE expires <= ?", (now,))
            yield db
    finally:
        db.close()


def digest(value):
    return hmac.digest(settings.SECRET_KEY.encode(), value.encode(), "sha256").hex()


def error(message="领取已结束，请联系现场工作人员", status=410):
    return JsonResponse({"error": message}, status=status)


def guard(handler):
    def check(request):
        if request.get_host() != HOST or not request.is_secure():
            return HttpResponse(status=400)
        if request.method == "POST" and request.content_type != "application/x-www-form-urlencoded":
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


def session(request, db, role):
    token = digest(request.COOKIES.get("__Host-"+role, ""))
    if db.execute("SELECT 1 FROM sessions WHERE id=? AND role=?", (token, role)).fetchone():
        return token


def access(role):
    def decorate(view):
        @wraps(view)
        def checked(request):
            with transaction() as db:
                token = session(request, db, role)
                if not token:
                    return error("登录已失效，请重新登录", 401)
                return view(request, db, token)
        return checked
    return decorate


@require_http_methods(["GET", "POST", "HEAD"])
@ensure_csrf_cookie
def portal(request, role):
    title, url, password_hash = ROLES[role]
    status, message = 200, ""
    with transaction() as db:
        active = session(request, db, role)
        if request.method in ("GET", "HEAD") and active:
            return page(request, "desk.html" if role == "desk" else "ops/index.html")
        if request.method == "POST":
            if request.POST.get("logout") == "1":
                db.execute("DELETE FROM sessions WHERE id=?", (active,))
                db.execute("DELETE FROM albums WHERE station=?", (active,))
                return cookie(HttpResponseRedirect(url), role, "", 0)
            ip = request.META.get("HTTP_X_REAL_IP") or request.META["REMOTE_ADDR"]
            source = digest(role+":"+ip)
            row = db.execute("SELECT count FROM failures WHERE source=?", (source,)).fetchone()
            if row and row[0] >= 8:
                status, message = 429, "尝试过多，请稍后再试。"
            elif hmac.compare_digest(hashlib.sha256(request.POST.get("password", "").encode()).hexdigest(), password_hash):
                secret = secrets.token_urlsafe(32)
                db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(secret), role, int(time.time())+LOGIN_LIFE))
                db.execute("DELETE FROM failures WHERE source=?", (source,))
                rotate_token(request)
                return cookie(HttpResponseRedirect(url), role, secret, LOGIN_LIFE)
            else:
                db.execute("INSERT INTO failures VALUES (?,1,?) ON CONFLICT(source) DO UPDATE SET count=count+1",
                           (source, int(time.time())+300))
                status, message = 403, "口令有误，请确认你选择了正确的入口。"
    html = (BASE/"public/login.html").read_text(encoding="utf-8")
    other = ROLES["ops" if role == "desk" else "desk"]
    return HttpResponse(html.replace("@title@", title).replace("@csrf@", get_token(request))
                        .replace("@other@", other[0]).replace("@url@", other[1]).replace("@error@", message),
                        status=status)


@require_http_methods(["GET", "HEAD"])
def page(request, name):
    file = BASE/"public"/name
    if not file.is_file():
        return HttpResponse(status=404)
    kind = {".webmanifest": "application/manifest+json", ".js": "text/javascript",
            ".html": "text/html; charset=utf-8"}.get(file.suffix) or mimetypes.guess_type(name)[0]
    return HttpResponse(file.read_bytes(), content_type=kind)


@require_GET
@ensure_csrf_cookie
def boot(request):
    return JsonResponse({"ok": True})


@require_GET
@access("desk")
def desk(request, db, token):
    return JsonResponse({"ok": True, "sampleOnly": True})


@require_POST
@access("desk")
def issue(request, db, token):
    key = request.POST.get("round", "")
    if (set(request.POST) != {"round", "agree"} or request.POST.get("agree") != "yes"
            or not re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", key)):
        return error("请核对场次和领取意愿", 400)
    if db.execute("SELECT 1 FROM used WHERE id=?", (digest(key),)).fetchone():
        return error("这一局已受理，不能重复创建", 409)
    if db.execute("SELECT 1 FROM albums WHERE station=?", (token,)).fetchone():
        return error("请先结束上一张待领取的码，或等它过期", 409)
    now = int(time.time())
    raw = secrets.token_urlsafe(32)
    link = f"https://{HOST}/take/#{raw}"
    image = io.BytesIO()
    qrcode.make(link, box_size=8, border=4).save(image, format="PNG")
    db.execute("INSERT INTO albums(id,station,ticket,expires) VALUES(?,?,?,?)",
               (key, token, digest(raw), now+QR_LIFE))
    db.execute("INSERT INTO used VALUES(?,?)", (digest(key), now+ALBUM_LIFE+QR_LIFE))
    db.execute("UPDATE stats SET created=created+1")
    return JsonResponse({"link": link, "qr": base64.b64encode(image.getvalue()).decode(), "seconds": QR_LIFE})


@require_POST
def pair(request):
    with transaction() as db:
        row = db.execute("SELECT id,pins FROM albums WHERE ticket=?", (digest(request.POST.get("ticket", "")),)).fetchone()
        if not row:
            return error()
        pins = json.loads(row["pins"])
        if len(pins) >= 8:
            return error("扫码次数过多，请在侧台重新开始", 429)
        pin = f"{secrets.randbelow(10000):04d}"
        while pin in pins:
            pin = f"{secrets.randbelow(10000):04d}"
        secret = secrets.token_urlsafe(32)
        pins[pin] = digest(secret)
        db.execute("UPDATE albums SET pins=? WHERE id=?", (json.dumps(pins), row["id"]))
        response = JsonResponse({"round": row["id"], "pin": pin})
        return cookie(response, "claim-"+row["id"], secret, ALBUM_LIFE+QR_LIFE)


@require_POST
@access("desk")
def confirm(request, db, token):
    key = request.POST.get("round", "")
    row = db.execute("SELECT pins,tries FROM albums WHERE id=? AND station=?", (key, token)).fetchone()
    if not row:
        return error()
    if request.POST.get("cancel") == "yes":
        db.execute("DELETE FROM albums WHERE id=?", (key,))
        return JsonResponse({"ok": True})
    owner = json.loads(row["pins"]).get(request.POST.get("pin", ""))
    if not owner:
        if row["tries"] >= 4:
            db.execute("DELETE FROM albums WHERE id=?", (key,))
            return error("核对错误过多，已取消本局")
        db.execute("UPDATE albums SET tries=tries+1 WHERE id=?", (key,))
        return error("请核对玩家手机上的四位数字", 400)
    db.execute("UPDATE albums SET owner=?,expires=?,ticket=NULL,station=NULL,pins='{}' WHERE id=?",
               (owner, int(time.time())+ALBUM_LIFE, key))
    db.execute("UPDATE stats SET claimed=claimed+1")
    return JsonResponse({"ok": True})


@require_http_methods(["GET", "POST"])
def album(request, key, side=None):
    if (side == "remove") != (request.method == "POST"):
        return HttpResponse(status=405)
    proof = digest(request.COOKIES.get("__Host-claim-"+key, ""))
    with transaction() as db:
        row = db.execute("SELECT * FROM albums WHERE id=?", (key,)).fetchone()
        if not row:
            return error()
        ready = row["owner"] and hmac.compare_digest(row["owner"], proof)
        if not ready and (side or proof not in json.loads(row["pins"]).values()):
            return error()
        if not side:
            return JsonResponse({"ready": bool(ready), "seconds": max(0, row["expires"]-int(time.time()))})
        if side == "remove":
            db.execute("DELETE FROM albums WHERE id=?", (key,))
            return cookie(JsonResponse({"ok": True}), "claim-"+key, "", 0)
        response = sample(request, side)
        if request.GET.get("download") == "1":
            response["Content-Disposition"] = f'attachment; filename="slide-{side}.jpg"'
            if not row["saved"]:
                db.execute("UPDATE albums SET saved=1 WHERE id=?", (key,))
                db.execute("UPDATE stats SET saved=saved+1")
        return response


@require_GET
@access("ops")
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


urlpatterns = [
    path("", portal, {"role": "desk"}), path("ops/", portal, {"role": "ops"}),
    path("health/", health), path("take/", page, {"name": "take.html"}),
    path("ops/offline.html", page, {"name": "ops/offline.html"}),
    re_path(r"^(?P<name>(?:ops/)?[a-z0-9-]+\.(?:js|css|webmanifest|png))$", page),
    re_path(r"^sample/(?P<side>entry|exit)\.jpg$", sample),
    path("api/start/", boot), path("api/desk/", desk), path("api/overview/", overview),
    path("api/issue/", issue), path("api/pair/", pair), path("api/confirm/", confirm),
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
