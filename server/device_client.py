"""PC reference implementation of the HTTPS device API. No admin cookie needed."""
import hashlib
import http.client
import io
import json
import os
import re
import time
from pathlib import Path

from PIL import Image, ImageDraw

HOST = 'spacex.laowo.online'
PREFIX = '/api/device/v1/'
BLOCK = 12288
KEY_DIR = Path(os.getenv('LOCALAPPDATA', Path.home())) / 'SpaceXAI' / 'devices'


class DeviceError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def demo_image(role, session_id):
    """Fresh synthetic pictures. Mark each role and session so stale photos are obvious."""
    source = Path(__file__).parent / 'sample' / (role + '.jpg')
    with Image.open(source) as image:
        image = image.convert('RGB').resize((640, 640))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 565, 640, 640), fill='#14463c' if role == 'entry' else '#8b351c')
    draw.text((22, 580), ('3F ENTRY' if role == 'entry' else '2F EXIT') + '   ' + session_id[:8],
              fill='white', font_size=34)
    output = io.BytesIO()
    image.save(output, 'JPEG', quality=88)
    return output.getvalue()


class Device:
    def __init__(self, role):
        if role not in ('entry', 'exit'):
            raise ValueError('未知设备')
        self.role = role
        self._token = os.getenv('SX_'+role.upper()+'_TOKEN')
        if not self._token:
            try:
                self._token = (KEY_DIR / (role+'.key')).read_text('ascii').strip()
            except OSError:
                raise DeviceError(401, f'请先配置 {role} 设备密钥') from None
        if not re.fullmatch('[A-Za-z0-9_-]{43}', self._token):
            raise DeviceError(401, f'{role} 密钥格式错误')
        self.connection = http.client.HTTPSConnection(HOST, timeout=10)

    def _call(self, method, path, body=None, headers=None):
        headers = {**(headers or {}), 'Authorization': 'Bearer '+self._token}
        for attempt in range(3):
            try:
                self.connection.request(method, PREFIX+path, body=body, headers=headers)
                response = self.connection.getresponse()
                raw = response.read()
                status = response.status
                if 200 <= status < 300:
                    return json.loads(raw)
                try:
                    message = json.loads(raw)['error']
                except (ValueError, KeyError, TypeError):
                    message = f'服务器返回 HTTP {status}'
                if status not in (429, 502, 503, 504):
                    raise DeviceError(status, message)
            except (OSError, http.client.HTTPException, ValueError):
                status, message = 0, '网络连接失败，请保留本局重试'
            self.connection.close()
            if attempt == 2:
                raise DeviceError(status, message)
            time.sleep(0.5 * 2**attempt)

    def start(self, key):
        return self._call('POST', key+'/start/')

    def pending(self):
        return self._call('GET', 'pending/')

    def arm(self, key):
        return self._call('POST', key+'/arm/')

    def consent(self, key):
        return self._call('POST', key+'/consent/')

    def cancel(self, key):
        return self._call('POST', key+'/cancel/')

    def status(self, key):
        return self._call('GET', key+'/status/'+('?qr=1' if self.role == 'exit' else ''))

    def upload(self, key, jpeg):
        if not 0 < len(jpeg) <= 524288:
            raise DeviceError(413, '照片必须在 1 到 524288 字节之间')
        headers = {'Content-Type': 'application/octet-stream', 'X-Photo-Size': str(len(jpeg)),
                   'X-Photo-SHA256': hashlib.sha256(jpeg).hexdigest()}
        for i, start in enumerate(range(0, len(jpeg), BLOCK)):
            self._call('PUT', f'{key}/parts/{i}/', jpeg[start:start+BLOCK], headers)
        return self.status(key)
