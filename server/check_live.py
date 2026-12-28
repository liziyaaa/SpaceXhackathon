"""与 test_demo 分进程运行，始终在临时目录使用随机测试凭据。"""
import hashlib
import os
import secrets
import sqlite3
import tempfile
import unittest
import uuid
from urllib.parse import urlencode

from django.test import Client

TMP = tempfile.TemporaryDirectory()
HOST = "slide.example.test"
PASSWORDS = {role: secrets.token_urlsafe(24) for role in ("desk", "ops")}
os.environ.update(STATE_DIRECTORY=TMP.name, SX_HOST=HOST, SX_SECRET=secrets.token_urlsafe(64),
                  **{"SX_"+k.upper(): hashlib.sha256(v.encode()).hexdigest() for k,v in PASSWORDS.items()})
import live


def browser():
    client = Client(enforce_csrf_checks=True, HTTP_HOST=HOST, HTTP_X_FORWARDED_PROTO="https",
                    HTTP_ORIGIN="https://"+HOST)
    client.get("/api/start/")
    return client


def post(client, url, **data):
    return client.post(url, urlencode(data), content_type="application/x-www-form-urlencoded",
                       HTTP_X_CSRFTOKEN=client.cookies["__Host-sxcsrf"].value)


def login(role):
    client = browser()
    response = post(client, live.ROLES[role][1], password=PASSWORDS[role])
    assert response.status_code == 302, response.status_code
    return client


class Live(unittest.TestCase):
    def setUp(self):
        live.DB = live.Path(TMP.name)/(str(uuid.uuid4())+".sqlite3")
        connection = sqlite3.connect(live.DB)
        connection.executescript(live.SCHEMA)
        connection.close()
        self.desk = login("desk")
        self.ops = login("ops")
        self.round = str(uuid.uuid4())
        self.route = "/api/album/"+self.round+"/"

    def issue(self):
        return post(self.desk, "/api/issue/", round=self.round, agree="yes")

    def ticket(self):
        result = self.issue().json()
        self.assertTrue(result["qr"].startswith("iVBOR"))
        self.assertTrue(result["link"].startswith("https://"+HOST+"/take/#"))
        return result["link"].split("#")[1]

    def test_permissions(self):
        for client in (self.desk, browser()):
            self.assertEqual(client.get("/api/overview/").status_code, 401)
        self.assertEqual(self.ops.get("/api/desk/").status_code, 401)
        self.assertIn("生成本局取图码", self.desk.get("/").content.decode())
        self.assertIn("玩法偏好", self.ops.get("/ops/").content.decode())
        self.assertIn("输入口令", browser().get("/ops/").content.decode())
        self.assertEqual(browser().get("/")["Referrer-Policy"], "same-origin")
        self.assertEqual(post(self.ops, "/", password=PASSWORDS["ops"]).status_code, 403)
        self.assertEqual(self.desk.post("/", "logout=1", content_type="application/x-www-form-urlencoded").status_code, 403)
        self.assertEqual(self.desk.post("/api/issue/", {"input": "invalid"}).status_code, 415)
        self.assertEqual(self.desk.get("/health/", HTTP_X_FORWARDED_PROTO="http").status_code, 400)
        self.assertEqual(self.desk.get("/health/", HTTP_HOST="untrusted.example").status_code, 400)
        self.assertEqual(self.ops.get("/ops/")["Cache-Control"], "private, no-store")
        old = self.ops.cookies["__Host-ops"].value
        post(self.ops, "/ops/", logout="1")
        self.ops.cookies["__Host-ops"] = old
        self.assertEqual(self.ops.get("/api/overview/").status_code, 401)

    def test_album(self):
        a, b = browser(), browser()
        ticket = self.ticket()
        self.assertEqual(self.issue().status_code, 409)
        pin = post(a, "/api/pair/", ticket=ticket).json()["pin"]
        self.assertNotEqual(post(b, "/api/pair/", ticket=ticket).json()["pin"], pin)
        self.assertEqual(a.get(self.route+"exit/").status_code, 410)
        self.assertFalse(a.get(self.route).json()["ready"])
        for desk, status in [(login("desk"),410), (self.desk,200), (self.desk,410)]:
            self.assertEqual(post(desk, "/api/confirm/", round=self.round, pin=pin).status_code, status)
        self.assertTrue(a.get(self.route).json()["ready"])
        self.assertEqual(post(b, "/api/pair/", ticket=ticket).status_code, 410)
        for client in (b,self.desk,self.ops):
            self.assertEqual(client.get(self.route+"entry/").status_code, 410)
            self.assertEqual(post(client, self.route+"remove/", confirm="yes").status_code, 410)
        for side in ("entry","exit"):
            res = a.get(self.route+side+"/?download=1")
            self.assertEqual(res["Content-Type"], "image/jpeg")
            self.assertEqual(res.content, (live.BASE/"sample"/(side+".jpg")).read_bytes())
        self.assertEqual(post(a,self.route+"remove/", confirm="yes").status_code, 200)
        self.assertEqual(a.get(self.route).status_code, 410)
        self.assertEqual(self.issue().status_code, 409)
        self.assertEqual(self.ops.get("/api/overview/").json(), {"created":1, "claimed":1, "saved":1})

    def test_expiration(self):
        ticket = self.ticket()
        with live.transaction() as db:
            db.execute("UPDATE albums SET expires=0")
        self.assertEqual(post(browser(), "/api/pair/", ticket=ticket).status_code, 410)
        self.assertEqual(self.issue().status_code, 409)
        with live.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM albums").fetchone()[0], 0)

    def test_cancel_and_login_limit(self):
        self.assertEqual(post(self.desk,"/api/issue/",round=self.round,agree="no").status_code, 400)
        ticket = self.ticket()
        self.assertEqual(post(self.desk, "/api/confirm/", round=self.round, cancel="yes").status_code, 200)
        self.assertEqual(post(browser(), "/api/pair/", ticket=ticket).status_code, 410)
        for i in range(9):
            self.assertEqual(post(browser(), "/", password="invalid").status_code, 403 if i<8 else 429)


if __name__ == "__main__":
    unittest.main()
