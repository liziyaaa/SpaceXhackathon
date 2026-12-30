"""Opt-in public smoke test. Creates and deletes ONLY its own synthetic album."""
import argparse
import http.client
import http.cookiejar
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from PIL import Image, ImageChops, ImageStat

from device_client import DeviceError, HOST
from simulator import Round

ORIGIN = 'https://'+HOST


class Visitor:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.get('/')

    def fetch(self, request):
        for attempt in range(3):
            try:
                with self.http.open(request, timeout=15) as response:
                    return response.read()
            except urllib.error.HTTPError:
                raise
            except (OSError, http.client.HTTPException):
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)

    def get(self, path):
        return self.fetch(ORIGIN+path)

    def post(self, path, **data):
        token = next(c.value for c in self.jar if c.name == '__Host-sxcsrf')
        request = urllib.request.Request(ORIGIN+path, data=urllib.parse.urlencode(data).encode(),
                                         headers={'Origin': ORIGIN, 'X-CSRFToken': token})
        return json.loads(self.fetch(request))


def rejected(expected_status, call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except urllib.error.HTTPError as error:
        if error.code == expected_status:
            return
        raise
    raise AssertionError(f'expected HTTP {expected_status}')


def run(wait):
    from dataclasses import replace
    sid = str(uuid.uuid4())
    current = replace(Round().advance(), phase='first', sid=sid)
    visitor, other = Visitor(), Visitor()
    route = '/api/album/'+sid+'/'
    owner = None
    try:
        while current.phase != 'ready':
            if current.phase == 'armed':
                current = replace(current, phase='second')
            elif current.phase == 'review':
                current = replace(current, phase='consent')  # synthetic, no camera or personal files
            current = current.advance()
            print('stage', current.phase, flush=True)
        assert current.qr is not None and len(current.code) == 4
        ticket = urllib.parse.urlsplit(current.link).fragment
        assert visitor.post('/api/pair/',ticket=ticket)['round'] == sid
        owner = visitor
        rejected(410,other.get,route+'entry/')
        for role, data in [('entry',current.first), ('exit',current.second)]:
            photo = visitor.get(route+role+'/?download=1')
            expected = Image.open(io.BytesIO(data)).convert('RGB')
            actual = Image.open(io.BytesIO(photo)).convert('RGB')
            assert actual.size == expected.size
            score = max(ImageStat.Stat(ImageChops.difference(actual,expected)).mean)
            assert score < 5
            print(role, len(data), '->', len(photo), 'bytes, mean pixel error', round(score,2), flush=True)
        if wait:
            time.sleep(max(0, current.deadline-time.monotonic())+2)
            rejected(410,other.post,'/api/pair/',ticket=ticket)
            print('QR expired', flush=True)
        assert other.post('/api/code/',code=current.code)['round'] == sid
        assert other.get(route+'exit/') == visitor.get(route+'exit/')
        print('second visitor: same album by code', flush=True)
    finally:
        if owner is not None:
            owner.post(route+'remove/', confirm='yes')
            rejected(410,other.get,route+'exit/')
            rejected(410,visitor.get,route)
            rejected(404,other.post,'/api/code/',code=current.code)
            print('deleted, both visitors and code revoked', flush=True)
        else:
            try:
                current.entry.cancel(sid)
            except DeviceError as exc:
                if exc.status != 410:
                    raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='用生成的两张测试图走公网流程，会增加一局统计。')
    parser.add_argument('--live', required=True, action='store_true')
    parser.add_argument('--wait-qr', action='store_true', help='实等二维码失效后再凭码领取')
    run(parser.parse_args().wait_qr)
