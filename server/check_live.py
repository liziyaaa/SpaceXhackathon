"""与 test_demo 分进程运行，始终在临时目录使用随机测试凭据。"""
import hashlib
import io
import os
import secrets
import sqlite3
import tempfile
import time
import unittest
import uuid
from urllib.parse import urlencode

from django.test import Client
from PIL import Image, ImageChops

TMP = tempfile.TemporaryDirectory()
HOST = "slide.example.test"
PASSWORD = secrets.token_urlsafe(24)
os.environ.update(STATE_DIRECTORY=TMP.name, SX_HOST=HOST, SX_SECRET=secrets.token_urlsafe(64),
                  SX_OPS=hashlib.sha256(PASSWORD.encode()).hexdigest())
import live


def browser():
    client = Client(enforce_csrf_checks=True, HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO="https",
                    HTTP_ORIGIN="https://"+HOST)
    client.get("/api/start/")
    return client


def post(client, url, **data):
    return client.post(url, urlencode(data), content_type="application/x-www-form-urlencoded",
                       HTTP_X_CSRFTOKEN=client.cookies["__Host-sxcsrf"].value)


def login():
    client = browser()
    response = post(client, "/ops/", password=PASSWORD)
    assert response.status_code == 302, response.status_code
    return client


class Live(unittest.TestCase):
    def setUp(self):
        live.DB = live.Path(TMP.name)/(str(uuid.uuid4())+".sqlite3")
        connection = sqlite3.connect(live.DB)
        connection.executescript(live.SCHEMA)
        connection.close()
        self.admin = login()
        self.round = str(uuid.uuid4())
        self.route = "/api/album/"+self.round+"/"

    def ticket(self):
        # 模拟升级前仍在有效期内的插画相册。正式站只允许设备出码。
        with live.transaction() as db:
            now = int(time.time())
            self.assertTrue(live.publish(db, self.round, now))
            result = live.pickup(db, self.round, now=now)
        self.assertTrue(result["qr"].startswith("iVBOR"))
        self.assertTrue(result["link"].startswith("https://"+HOST+"/take/#"))
        self.assertRegex(result["code"], r"^[0-9]{4}$")
        self.assertEqual(result["seconds"], 90)
        return result["link"].split("#")[1], result["code"]

    def wrong(self, code):
        return "0000" if code != "0000" else "1111"

    def test_pages(self):
        guest = browser()
        home = guest.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("四位取图码", home.content.decode())
        self.assertNotIn("/ops/", home.content.decode())
        self.assertEqual(guest.get("/console.html").status_code, 404)
        self.assertEqual(guest.get("/desk.html").status_code, 404)
        for asset in ("/app.js", "/style.css", "/logout.js", "/ops/main.js", "/ops/main.css",
                      "/ops/app.webmanifest", "/ops/icon-192.png", "/ops/offline.html", "/take/"):
            self.assertEqual(guest.get(asset).status_code, 200, asset)
        self.assertIn("管理员口令", guest.get("/ops/").content.decode())
        self.assertEqual(guest.get("/ops/board/").status_code, 302)
        console = self.admin.get("/ops/").content.decode()
        self.assertIn('id="qr"', console)
        self.assertNotIn('id="issue"', console)
        self.assertNotIn('演示', console)
        self.assertNotIn('累计取图统计', console)
        self.assertEqual(self.admin.get("/ops/board/").status_code, 200)

    def test_card(self):
        guest = browser()
        self.assertIn(b'/card/', guest.get('/').content)
        for url in ('/card/', '/take/'):
            page = guest.get(url).content
            self.assertIn(b'SlideX', page)
            self.assertIn(b'/card.js', page)
            self.assertIn(b'width="2800" height="2100"', page)
        for name in ('frame', 'night', 'dusk', 'koi', 'single', 'portrait', 'solo', 'swim', 'cloud0', 'cloud1', 'cloud2'):
            self.assertEqual(guest.get('/'+name+'.png')['Content-Type'], 'image/png')
        self.assertEqual(guest.get('/brand.svg')['Content-Type'], 'image/svg+xml')
        for asset in ('/admin.css', '/card.js', '/sky.js', '/sky.css', '/screen.js', '/screen.css', '/layout.js'):
            self.assertEqual(guest.get(asset).status_code, 200)

    def test_city_templates(self):
        guest = browser()

        def template(name):
            return Image.open(io.BytesIO(guest.get('/'+name+'.png').content)).convert('RGB')

        for single, pair, size, slot, divider in (
            ('single', 'frame', (2800, 2100), (200, 280, 2600, 1630), (1380, 280, 1420, 1630)),
            ('solo', 'portrait', (2160, 3440), (160, 240, 2000, 2720), (160, 1460, 2000, 1500)),
        ):
            with self.subTest(name=pair):
                base, dual = template(single), template(pair)
                self.assertEqual(base.size, size)
                self.assertEqual(dual.size, size)
                area = (slot[2] - slot[0]) * (slot[3] - slot[1])
                self.assertEqual(base.crop(slot).getcolors(), [(area, (244, 242, 255))])
                base.paste('black', divider)
                self.assertIsNone(ImageChops.difference(base, dual).getbbox())

    def test_permissions(self):
        guest = browser()
        self.assertEqual(guest.get("/api/overview/").status_code, 401)
        self.assertEqual(self.admin.get("/api/overview/").status_code, 200)
        self.assertEqual(self.admin.post("/api/code/", {"input": "invalid"}).status_code, 415)
        self.assertEqual(self.admin.get("/health/", HTTP_X_FORWARDED_PROTO="http").status_code, 400)
        self.assertEqual(self.admin.get("/health/", HTTP_HOST="untrusted.example").status_code, 400)
        self.assertEqual(self.admin.get("/ops/")["Cache-Control"], "private, no-store")
        old = self.admin.cookies["__Host-admin"].value
        post(self.admin, "/ops/", logout="1")
        self.admin.cookies["__Host-admin"] = old
        self.assertEqual(self.admin.get("/api/overview/").status_code, 401)
        self.assertEqual(self.admin.get("/ops/board/").status_code, 302)
        self.assertIn("管理员口令", self.admin.get("/ops/").content.decode())

    def test_demo_removed(self):
        for client in (self.admin, browser()):
            for url in ('/sample/entry.jpg', '/sample/exit.jpg', '/api/desk/'):
                self.assertEqual(client.get(url).status_code, 404)
            self.assertEqual(post(client, '/api/issue/', round=self.round, agree='yes').status_code, 404)
            self.assertEqual(post(client, '/api/cancel/', round=self.round).status_code, 404)
        self.assertEqual(self.admin.get("/api/overview/").json(), {"created": 0, "claimed": 0, "saved": 0})

    def test_scan_then_code(self):
        a, b = browser(), browser()
        ticket, code = self.ticket()
        result = post(a, "/api/pair/", ticket=ticket).json()
        self.assertEqual(result["round"], self.round)
        self.assertEqual(result["code"], code)
        # 扫码即可取图，没有工作人员确认环节。
        state = a.get(self.route).json()
        self.assertTrue(state["ready"])
        self.assertEqual(state["code"], code)
        # 另一台设备没有本局凭据。
        self.assertEqual(b.get(self.route).status_code, 410)
        self.assertEqual(b.get(self.route+"entry/").status_code, 410)
        # 凭四位码，任意浏览器都能取图。
        self.assertEqual(post(b, "/api/code/", code=code).status_code, 200)
        self.assertTrue(b.get(self.route).json()["ready"])
        self.assertEqual(post(browser(), "/api/code/", code=self.wrong(code)).status_code, 404)
        for side in ("entry", "exit"):
            res = b.get(self.route+side+"/?download=1")
            self.assertEqual(res["Content-Type"], "image/jpeg")
            self.assertEqual(res.content, (live.BASE/"sample"/(side+".jpg")).read_bytes())
        # 同一局多次领取只计一次领取。
        self.assertEqual(self.admin.get("/api/overview/").json(), {"created": 1, "claimed": 1, "saved": 1})
        self.assertEqual(post(a, self.route+"remove/", confirm="yes").status_code, 200)
        self.assertEqual(a.get(self.route).status_code, 410)
        self.assertEqual(b.get(self.route+"exit/").status_code, 410)
        self.assertEqual(post(browser(), "/api/code/", code=code).status_code, 404)

    def test_qr_expiry_keeps_code(self):
        ticket, code = self.ticket()
        with live.transaction() as db:
            db.execute("UPDATE rounds SET qr_expires=0")
        self.assertEqual(post(browser(), "/api/pair/", ticket=ticket).status_code, 410)
        self.assertEqual(post(browser(), "/api/code/", code=code).status_code, 200)

    def test_round_expiry(self):
        ticket, code = self.ticket()
        with live.transaction() as db:
            db.execute("UPDATE rounds SET expires=0")
        self.assertEqual(post(browser(), "/api/pair/", ticket=ticket).status_code, 410)
        self.assertEqual(post(browser(), "/api/code/", code=code).status_code, 404)
        with live.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM rounds").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM grants").fetchone()[0], 0)

    def test_code_limit(self):
        ticket, code = self.ticket()
        guest = browser()
        for i in range(9):
            self.assertEqual(post(guest, "/api/code/", code=self.wrong(code)).status_code, 404 if i < 8 else 429)
        self.assertEqual(post(guest, "/api/code/", code=code).status_code, 429)

    def test_code_success_resets_limit(self):
        ticket, code = self.ticket()
        guest = browser()
        for _ in range(3):
            self.assertEqual(post(guest, "/api/code/", code=self.wrong(code)).status_code, 404)
        self.assertEqual(post(guest, "/api/code/", code=code).status_code, 200)
        self.assertEqual(post(guest, "/api/code/", code=self.wrong(code)).status_code, 404)

    def test_legacy_album_is_private(self):
        ticket, code = self.ticket()
        self.assertEqual(self.admin.get('/api/screen/').json(), {'seconds': 0})
        self.assertEqual(self.admin.get('/api/screen/'+self.round+'/entry/').status_code, 410)
        self.assertEqual(self.admin.get(self.route+'exit/').status_code, 410)
        visitor = browser()
        self.assertEqual(post(visitor, self.route+'remove/', confirm='yes').status_code, 410)
        self.assertEqual(post(visitor, '/api/code/', code=code).status_code, 200)
        self.assertEqual(post(visitor, self.route+'remove/', confirm='yes').status_code, 200)
        self.assertEqual(post(browser(), "/api/pair/", ticket=ticket).status_code, 410)
        self.assertEqual(post(browser(), "/api/code/", code=code).status_code, 404)

    def test_login_limit(self):
        for i in range(9):
            self.assertEqual(post(browser(), "/ops/", password="invalid").status_code, 403 if i < 8 else 429)


if __name__ == "__main__":
    unittest.main()
