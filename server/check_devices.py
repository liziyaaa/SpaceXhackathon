"""Exercise the device protocol with the production Django middleware and temporary SQLite."""
import hashlib
import io
import secrets
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from check_live import Live, browser, live, post
from device_client import BLOCK, PREFIX, demo_image


class CameraTest(unittest.TestCase):
    def setUp(self):
        Live.setUp(self)
        self.keys = {r: secrets.token_urlsafe(32) for r in ['entry', 'exit']}
        self.photos = {r: demo_image(r, self.round) for r in self.keys}
        with live.transaction() as db:
            for r, token in self.keys.items():
                db.execute('INSERT INTO devices VALUES(?,?)', (r, hashlib.sha256(token.encode()).hexdigest()))

    def call(self, role, action, key=None, **kwargs):
        route = PREFIX + ('' if action == 'pending/' else (key or self.round)+'/') + action
        method = 'PUT' if action.startswith('parts/') else 'GET' if action.startswith(('pending','status')) else 'POST'
        return browser().generic(method, route, HTTP_AUTHORIZATION='Bearer '+self.keys.get(role, 'x'*43), **kwargs)

    def part(self, role, index, raw=None, body=None, size=None):
        raw = raw or self.photos[role]
        return self.call(role, f'parts/{index}/', data=body if body is not None else raw[index*BLOCK:(index+1)*BLOCK],
                         HTTP_X_PHOTO_SIZE=str(size or len(raw)), HTTP_X_PHOTO_SHA256=hashlib.sha256(raw).hexdigest())

    def upload(self, role):
        for i in range((len(self.photos[role])+BLOCK-1)//BLOCK):
            self.assertEqual(self.part(role, i).status_code, 200)

    def start(self):
        self.assertEqual(self.call('entry','start/').json()['state'], 'waiting')
        self.assertEqual(self.call('exit','pending/').json()['session_id'], self.round)
        self.assertEqual(self.call('exit','arm/').json()['state'], 'armed')
        self.assertEqual(self.call('exit','consent/').json()['state'], 'uploading')

    def test_auth_and_consent(self):
        self.assertEqual(self.call('guest','start/').status_code, 401)
        self.assertEqual(self.admin.get(PREFIX+'pending/').status_code, 401)
        self.assertEqual(browser().get('/api/screen/').status_code, 401)
        for role, action in [('entry','pending/'), ('exit','start/'), ('entry','consent/'), ('entry','arm/')]:
            self.assertEqual(self.call(role,action).status_code, 403)
        self.call('entry','start/')
        self.assertEqual(self.call('exit','consent/').status_code, 409)
        self.assertEqual(self.call('exit','arm/',str(uuid.uuid4())).status_code, 410)
        self.call('exit','arm/')
        self.assertEqual(self.part('entry',0).status_code,409)
        self.assertEqual(self.call('entry','start/',str(uuid.uuid4())).status_code,409)
        self.assertEqual(self.call('entry','start/').json()['state'],'armed')
        self.assertEqual(self.admin.get('/api/screen/'+self.round+'/entry/').status_code,410)

    def test_corrupt_or_out_of_order(self):
        self.start()
        self.assertEqual(self.part('entry',1).status_code,409)
        self.assertEqual(self.part('entry',0,size=524289).status_code,413)
        self.assertEqual(self.part('entry',0,raw=b'bad jpeg').status_code,422)
        self.assertEqual(self.part('entry',0,raw=b'abc',body=b'xyz').status_code,422)
        self.assertEqual(self.part('entry',0).status_code,200)
        self.assertEqual(self.part('entry',0,body=b'a'*BLOCK).status_code,409)
        self.assertEqual(self.part('entry',0,raw=self.photos['exit']).status_code,409)
        self.upload('entry')
        self.assertEqual(self.admin.get('/api/screen/').json(),{'seconds':0})
        self.assertEqual(self.admin.get('/api/overview/').json()['created'],0)

    def test_cancel_and_timeout(self):
        self.start()
        self.upload('entry')
        self.assertEqual(self.call('exit','cancel/').json()['state'],'idle')
        self.assertEqual(self.call('entry','start/').status_code,410)
        self.round = str(uuid.uuid4())
        self.start()
        self.part('exit',0)
        with live.transaction() as db:
            db.execute('UPDATE captures SET expires=0')
        self.assertEqual(self.call('exit','pending/').json()['state'],'idle')
        self.assertEqual(self.part('exit',1).status_code,410)
        with live.transaction() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM frames').fetchone()[0],0)

    def test_two_devices_and_pickup(self):
        self.start()
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(self.upload, ['exit','entry']))
        self.upload('exit')
        self.assertEqual(self.call('exit','pending/').json()['state'],'idle')
        self.assertNotIn('code', self.call('entry','status/').json())
        ready = self.call('exit','status/?qr=1').json()
        self.assertEqual(ready['state'],'ready')
        self.assertTrue(ready['qr'].startswith('iVBOR'))
        self.assertEqual(self.admin.get('/api/screen/').json()['code'],ready['code'])
        self.assertEqual(self.call('exit','cancel/').status_code,409)
        self.assertEqual(self.admin.get(self.route+'entry/').status_code,410)
        a,b = browser(),browser()
        ticket = ready['link'].split('#')[1]
        self.assertEqual(post(a,'/api/pair/',ticket=ticket).json()['round'],self.round)
        for role in self.keys:
            image = a.get(self.route+role+'/?download=1')
            self.assertEqual(image.content,live.devices.clean_jpeg(self.photos[role]))
            self.assertIn('no-store',image['Cache-Control'])
        with live.transaction() as db:
            db.execute('UPDATE rounds SET qr_expires=0')
        self.assertNotIn('code',self.call('exit','status/').json())
        self.assertEqual(self.admin.get('/api/screen/').json(),{'seconds':0})
        for role in self.keys:
            self.assertEqual(self.admin.get('/api/screen/'+self.round+'/'+role+'/').status_code,410)
        self.assertEqual(post(b,'/api/pair/',ticket=ticket).status_code,410)
        self.assertEqual(post(b,'/api/code/',code=ready['code']).json()['round'],self.round)
        self.assertEqual(self.admin.get('/api/overview/').json(),{'created':1,'claimed':1,'saved':1})
        self.assertEqual(post(b,self.route+'remove/',confirm='yes').status_code,200)
        self.assertEqual(a.get(self.route+'exit/').status_code,410)
        self.assertEqual(self.part('exit',0).status_code,410)
        with live.transaction() as db:
            for table in ('frames','captures','display','grants'):
                self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0],0)

    def test_current_screen_only(self):
        self.start()
        self.upload('entry'); self.upload('exit')
        root='/api/screen/'
        first=root+self.round+'/'
        guest=browser()
        state=self.admin.get(root).json()
        self.assertEqual(state['round'],self.round)
        self.assertTrue(0 < state['remainingMs'] <= 90000)
        self.assertEqual(state['seconds'],(state['remainingMs']+999)//1000)
        self.assertTrue(state['qr'].startswith('iVBOR'))
        self.assertEqual(self.admin.get(root+'?seen='+self.round).json(),{'round':self.round})
        for role in self.keys:
            url=first+role+'/'
            self.assertEqual(guest.get(url).status_code,401)
            self.assertEqual(post(self.admin,url,download='1').status_code,405)
            picture=self.admin.get(url+'?download=1')
            self.assertEqual(picture['Cache-Control'],'private, no-store')
            self.assertEqual(picture['Content-Type'],'image/jpeg')
            self.assertNotIn('Content-Disposition',picture)
            self.assertEqual(picture.content,live.devices.clean_jpeg(self.photos[role]))
        self.assertEqual(self.admin.get('/api/overview/').json(),{'created':1,'claimed':0,'saved':0})
        with live.transaction() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM grants').fetchone()[0],0)
        self.round=str(uuid.uuid4())
        self.start()
        self.upload('exit'); self.upload('entry')
        second=root+self.round+'/'
        for role in self.keys:
            self.assertEqual(self.admin.get(first+role+'/').status_code,410)
            self.assertEqual(self.admin.get(second+role+'/').status_code,200)
        code=self.admin.get(root).json()['code']
        self.assertEqual(post(guest,'/api/code/',code=code).status_code,200)
        self.assertEqual(guest.get(second+'entry/').status_code,401)
        self.assertEqual(post(guest,'/api/album/'+self.round+'/remove/',confirm='yes').status_code,200)
        self.assertEqual(self.admin.get(root).json(),{'seconds':0})
        for url in (first,second):
            self.assertEqual(self.admin.get(url+'entry/').status_code,410)

    def test_automatic_expiry_and_metadata(self):
        self.start()
        buf = io.BytesIO()
        exif = Image.Exif(); exif[270] = 'PRIVATE-METADATA'
        Image.new('RGB',(50,50),'purple').save(buf,'JPEG',exif=exif)
        self.photos['entry'] = buf.getvalue()
        self.upload('exit'); self.upload('entry')
        with live.transaction() as db:
            self.assertNotIn(b'PRIVATE-METADATA',db.execute("SELECT data FROM frames WHERE role='entry'").fetchone()[0])
            db.execute('UPDATE rounds SET expires=0')
        with live.transaction() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM frames').fetchone()[0],0)


if __name__ == '__main__':
    unittest.main(defaultTest='CameraTest')
