"""只用 Django 测试客户端与内置插画。无需数据库、摄像头或网络。"""
import io
import unittest
import uuid
from unittest.mock import patch

import demo
from django.test import Client


def client(desk=False):
    c = Client(HTTP_HOST="127.0.0.1")
    c.get("/api/desk/" if desk else "/api/start/")
    return c


class AlbumTest(unittest.TestCase):
    def setUp(self):
        demo.used.clear()
        demo.albums.clear()
        demo.stats.update(created=0,claimed=0,saved=0)
        self.kiosk=client(True)
        self.id=str(uuid.uuid4())
        self.path="/api/album/"+self.id+"/"

    def issue(self, agree="yes", corrupt=False):
        files={key:io.BytesIO(buf) for key,buf in demo.SAMPLES.items()}
        if corrupt:
            files["exit"]=io.BytesIO(b"not an illustration")
        return self.kiosk.post("/api/issue/",{"round":self.id,"agree":agree,**files})

    def ticket(self):
        return self.issue().json()["link"].split("#")[1]

    def pair(self, visitor, ticket):
        return visitor.post("/api/pair/",{"ticket":ticket})

    def confirm(self, pin):
        return self.kiosk.post("/api/confirm/",{"round":self.id,"pin":pin})

    def test_no_consent_or_non_sample(self):
        self.assertEqual(self.issue("no").status_code,403)
        self.assertEqual(self.issue(corrupt=True).status_code,400)
        self.assertFalse(demo.albums)
        self.assertEqual(demo.stats["created"],0)

    def test_two_scans_and_delete(self):
        a,b=client(),client()
        code=self.ticket()
        p1=self.pair(a,code).json()["pin"]
        p2=self.pair(b,code).json()["pin"]
        self.assertNotEqual(p1,p2)
        self.assertFalse(a.get(self.path).json()["ready"])
        self.assertEqual(a.get(self.path+"entry/").status_code,410)
        self.assertEqual(client(True).post("/api/confirm/",{"round":self.id,"pin":p2}).status_code,410)
        self.assertEqual(self.confirm(p2).status_code,200)
        self.assertEqual(self.confirm(p1).status_code,410)
        self.assertEqual(self.pair(a,code).status_code,410)
        self.assertEqual(a.get(self.path+"entry/").status_code,410)
        self.assertEqual(a.post(self.path+"remove/").status_code,410)
        for key,data in demo.SAMPLES.items():
            r=b.get(self.path+key+"/?download=1")
            self.assertEqual(r.content,data)
            self.assertIn("no-store",r.headers["Cache-Control"])
        self.assertEqual(b.post(self.path+"remove/").status_code,200)
        self.assertEqual(b.get(self.path+"exit/").status_code,410)
        self.assertEqual(self.issue().status_code,409)
        self.assertEqual(client().get("/api/overview/").json(),{"created":1,"claimed":1,"saved":1})

    def test_expiration_and_duplicate(self):
        code=self.ticket()
        self.assertEqual(self.issue().status_code,409)
        end=demo.albums[self.id].expires
        with patch.object(demo.time,"monotonic",return_value=end):
            self.assertEqual(self.pair(client(),code).status_code,410)
        self.assertFalse(demo.albums)

    def test_claimed_expiration(self):
        user=client()
        pin=self.pair(user,self.ticket()).json()["pin"]
        self.confirm(pin)
        with patch.object(demo.time,"monotonic",return_value=demo.albums[self.id].expires+1):
            self.assertEqual(user.get(self.path+"entry/").status_code,410)
            self.assertFalse(demo.albums)

    def test_cancel(self):
        code=self.ticket()
        self.kiosk.post("/api/confirm/",{"round":self.id,"cancel":"yes"})
        self.assertEqual(self.pair(client(),code).status_code,410)
        self.assertEqual(self.issue().status_code,409)

    def test_mismatches_cancel(self):
        self.ticket()
        for _ in range(4):
            self.assertEqual(self.confirm("1234").status_code,400)
        self.assertEqual(self.confirm("1234").status_code,410)
        self.assertFalse(demo.albums)


if __name__=="__main__":
    unittest.main(verbosity=2)
