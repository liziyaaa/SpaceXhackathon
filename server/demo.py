"""只监听回环的设计验证。单进程、内存状态、固定合成样张。不要作为公网服务。"""
import base64
import hashlib
import hmac
import io
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from wsgiref.simple_server import make_server
import qrcode
from django.conf import settings

PORT = int(os.environ.get("SPACEXAI_DEMO_PORT", "8786"))
if not 1024 <= PORT <= 65535:
    raise ValueError("SPACEXAI_DEMO_PORT 应为 1024 至 65535")
STATION_COOKIE = f"slide_station_{PORT}"
ORIGIN = f"http://127.0.0.1:{PORT}"
BASE = Path(__file__).resolve().parent
PUBLIC = BASE / "public"
SAMPLES = {k: (BASE / "sample" / f"{k}.jpg").read_bytes() for k in ("entry", "exit")}
settings.configure(
    SECRET_KEY=secrets.token_urlsafe(48), ROOT_URLCONF=__name__, DEBUG=False,
    ALLOWED_HOSTS=["127.0.0.1"], DATA_UPLOAD_MAX_MEMORY_SIZE=2500000,
    FILE_UPLOAD_MAX_MEMORY_SIZE=2500000, CSRF_COOKIE_SAMESITE="Strict",
    CSRF_COOKIE_NAME=f"slide_csrf_{PORT}",
    MIDDLEWARE=[__name__+".guards", "django.middleware.csrf.CsrfViewMiddleware"],
)
from django.core.wsgi import get_wsgi_application
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.urls import path, re_path
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST, require_GET

LOCK = threading.RLock()
QR_TIME, LIFE = 90, 24*3600
stats = dict(created=0, claimed=0, saved=0)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def fail(message="取图已结束，请联系现场工作人员", code=410):
    return JsonResponse({"error":message}, status=code)


def guards(handler):
    def guarded(req):
        if req.get_host() not in (f"127.0.0.1:{PORT}", "127.0.0.1"):
            return HttpResponse(status=400)
        res = handler(req)
        res["X-Content-Type-Options"] = "nosniff"
        res["Referrer-Policy"] = "no-referrer"
        res["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; "
           "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; "
           "style-src 'self' 'unsafe-inline'")
        res["Cache-Control"] = "private, no-store" if req.path.startswith("/api/") or req.path in ("/", "/take/") else "no-cache"
        return res
    return guarded


@dataclass
class Album:
    station: str
    expires: float
    ticket: str
    files: dict
    attempts: dict = field(default_factory=dict)
    owner: str = ""
    tries: int = 0
    saved: bool = False


albums = {}
# 本次运行中使用过的场次保留墓碑。撤回或过期后重试不能复活照片。
used = set()


def cleanup():
    with LOCK:
        now = time.monotonic()
        for key in list(albums):
            if albums[key].expires <= now:
                del albums[key]


def sweep():
    while True:
        time.sleep(2)
        cleanup()


def uid():
    return secrets.token_urlsafe(32)


def bind(res, name, secret, age):
    res.set_cookie(name, secret, httponly=True, samesite="Strict", max_age=age, path="/api/")
    return res


@ensure_csrf_cookie
@require_GET
def boot(req):
    return JsonResponse({"ok": True})


def station(req):
    token = req.COOKIES.get(STATION_COOKIE)
    return digest(token) if token else ""


def issued(req):
    a = albums.get(req.POST.get("round"))
    if a and a.station == station(req):
        return a


@require_POST
def issue(req):
    if not station(req) or req.POST.get("agree")!="yes":
        return fail("请先选择生成云端纪念照",403)
    key = req.POST.get("round","")
    if not re.fullmatch(r"[a-f0-9-]{36}",key):
        return fail("无效场次",400)
    # 只接收仓库自带的两张示例，对个人相片和其他输入一律拒绝。
    if set(req.FILES)!=set(SAMPLES) or any(len(req.FILES.getlist(k))!=1 or
            req.FILES[k].size!=len(sample) or req.FILES[k].read()!=sample for k,sample in SAMPLES.items()):
        return fail("本地演示仅支持两张内置插画",400)
    with LOCK:
        cleanup()
        if key in used:
            return fail("这一局已受理，不能重复创建",409)
        if any(a.station==station(req) and not a.owner for a in albums.values()):
            return fail("请先结束上一张待领取的取图码",409)
        if len(albums)>=100:
            return fail("演示容量已满，请重启本机演示",429)
        raw = uid()
        link = ORIGIN + "/take/#" + raw
        image = io.BytesIO()
        qrcode.make(link,box_size=8,border=4).save(image,format="PNG")
        albums[key] = Album(station(req),time.monotonic()+QR_TIME,digest(raw),dict(SAMPLES))
        stats["created"]+=1
        used.add(key)
        return JsonResponse({"link":link,"qr":base64.b64encode(image.getvalue()).decode(),"seconds":QR_TIME})


@require_POST
def pair(req):
    token = digest(req.POST.get("ticket",""))
    with LOCK:
        cleanup()
        found = next(((k,a) for k,a in albums.items() if a.ticket and hmac.compare_digest(a.ticket,token)),None)
        if not found:
            return fail()
        key,a = found
        if len(a.attempts)>=8:
            return fail("请求过多，请在侧台重新开始",429)
        pin = f"{secrets.randbelow(10000):04d}"
        while pin in a.attempts:
            pin = f"{secrets.randbelow(10000):04d}"
        secret = uid()
        a.attempts[pin] = digest(secret)
        res = JsonResponse({"pin":pin, "round":key})
        return bind(res,"claim_"+key,secret,LIFE+QR_TIME)


@require_POST
def confirm(req):
    with LOCK:
        cleanup()
        a = issued(req)
        if not a or a.owner:
            return fail()
        key=req.POST["round"]
        if req.POST.get("cancel")=="yes":
            del albums[key]
            return JsonResponse({"ok":True})
        pin=req.POST.get("pin","")
        if pin not in a.attempts:
            a.tries+=1
            if a.tries>=5:
                del albums[key]
                return fail("核对失败次数过多，本局已取消")
            return fail("核对码不匹配，请查看玩家手机上的四位数字",400)
        a.owner=a.attempts[pin]
        a.ticket=""
        a.attempts.clear()
        a.expires=time.monotonic()+LIFE
        stats["claimed"]+=1
        return JsonResponse({"ok":True})


def check(req,key):
    a=albums.get(key)
    token=req.COOKIES.get("claim_"+key,"")
    if a and token:
        proof=digest(token)
        if a.owner and hmac.compare_digest(proof,a.owner):
            return a
        if proof in a.attempts.values():
            return a
    return None


@ensure_csrf_cookie
@require_GET
def desk_boot(req):
    res = JsonResponse({"ok":True})
    if not req.COOKIES.get(STATION_COOKIE):
        bind(res,STATION_COOKIE,uid(),LIFE)
    return res


@require_GET
def state(req,key):
    with LOCK:
        cleanup()
        a=check(req,key)
        if not a:
            return fail()
        return JsonResponse({"ready":bool(a.owner),"seconds":max(0,int(a.expires-time.monotonic()))})


@require_GET
def picture(req,key,side):
    with LOCK:
        cleanup()
        a=check(req,key)
        if not a or not a.owner or side not in a.files:
            return fail()
        res=HttpResponse(a.files[side],content_type="image/jpeg")
        if req.GET.get("download")=="1":
            res["Content-Disposition"]='attachment; filename="slide-'+side+'.jpg"'
            if not a.saved:
                a.saved=True
                stats["saved"]+=1
        return res


@require_POST
def remove(req,key):
    with LOCK:
        cleanup()
        a=check(req,key)
        if not a or not a.owner:
            return fail()
        del albums[key]
        res=JsonResponse({"ok":True})
        res.delete_cookie("claim_"+key,path="/api/")
        return res


@require_GET
def overview(req):
    # 演示接口只返回测试计数。真实管理端上线前必须启用独立登录与场地授权。
    with LOCK:
        cleanup()
        return JsonResponse(dict(stats))


@require_GET
def page(req,name):
    # 限定静态文件，任何相册对象都不在 public/
    kinds={".html":"text/html; charset=utf-8",".css":"text/css",".js":"text/javascript",
           ".webmanifest":"application/manifest+json",".png":"image/png",".svg":"image/svg+xml"}
    f=PUBLIC/name
    if not f.is_file() or f.suffix not in kinds:
        return HttpResponse(status=404)
    return HttpResponse(f.read_bytes(),content_type=kinds[f.suffix])


@require_GET
def sample(req,side):
    return HttpResponse(SAMPLES[side],content_type="image/jpeg")


urlpatterns=[
    path("",lambda request: HttpResponseRedirect('/card/')),
    path("card/",page,{"name":"take.html"}),path("take/",page,{"name":"take.html"}),
    path("ops/",page,{"name":"ops/index.html"}),
    re_path(r"^(?P<name>(?:ops/)?[a-z0-9-]+\.(?:js|css|webmanifest|png|svg))$",page),
    re_path(r"^sample/(?P<side>entry|exit)\.jpg$",sample),
    path("api/start/",boot),path("api/desk/",desk_boot),
    path("api/issue/",issue),path("api/pair/",pair),
    path("api/confirm/",confirm),path("api/overview/",overview),
    path("api/album/<slug:key>/",state),path("api/album/<slug:key>/remove/",remove),
    path("api/album/<slug:key>/<slug:side>/",picture),
]

application = get_wsgi_application()
if __name__=="__main__":
    threading.Thread(target=sweep,daemon=True).start()
    with make_server("127.0.0.1",PORT,application) as server:
        print("SlideX • 纪念卡 "+ORIGIN+"/card/   运营看板 "+ORIGIN+"/ops/   Ctrl+C 关闭",flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(ORIGIN+"/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
