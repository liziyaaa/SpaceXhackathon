"""One slide, two authenticated cameras. Only a complete pair becomes an album."""
import hashlib
import io
import re
import time

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from PIL import Image, ImageOps

BLOCK = 12 * 1024
MAX_SIZE = 512 * 1024
WAIT = 180
SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(role TEXT PRIMARY KEY CHECK(role IN ('entry','exit')),
    fingerprint TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS captures(id TEXT PRIMARY KEY, state TEXT NOT NULL,
    lane INTEGER UNIQUE, expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS capture_expiry ON captures(expires);
CREATE TABLE IF NOT EXISTS display(slot INTEGER PRIMARY KEY, session_id TEXT REFERENCES captures(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS frames(session_id TEXT REFERENCES captures(id) ON DELETE CASCADE,
    role TEXT, size INTEGER, sha TEXT, data BLOB, complete INTEGER, parts BLOB,
    PRIMARY KEY(session_id,role));
CREATE TRIGGER IF NOT EXISTS remove_capture AFTER DELETE ON rounds BEGIN
    DELETE FROM captures WHERE id=OLD.id;
END;
"""


def failure(text, status=409):
    return JsonResponse({'error': text}, status=status)


def clean_jpeg(raw):
    # Decode and re-encode pixels. Strip EXIF/GPS, previews, profiles and trailing bytes.
    with Image.open(io.BytesIO(raw), formats=['JPEG']) as source:
        if source.width * source.height > 5_000_000 or max(source.size) > 4096:
            raise ValueError('dimensions')
        image = ImageOps.exif_transpose(source).convert('RGB')
        image.thumbnail((1920, 1920))
        image.info.clear()
        output = io.BytesIO()
        image.save(output, 'JPEG', quality=90)
        return output.getvalue()


def receive(db, request, capture, role, index, publish):
    key = capture['id']
    if capture['state'] not in ('uploading', 'ready'):
        return failure('等待出口到达和游客授权')
    if request.content_type != 'application/octet-stream':
        return failure('请发送 JPEG 二进制分块', 415)
    sha = request.headers.get('X-Photo-SHA256', '')
    size = request.headers.get('X-Photo-Size', '')
    if not re.fullmatch('[a-f0-9]{64}', sha) or not re.fullmatch('[1-9][0-9]{0,6}', size):
        return failure('缺少照片长度或 SHA-256', 400)
    size, offset = int(size), index * BLOCK
    if size > MAX_SIZE:
        return failure('单张 JPEG 最大 512 KiB', 413)
    length = min(BLOCK, size - offset)
    if length <= 0 or request.headers.get('Content-Length') != str(length) or len(request.body) != length:
        return failure('分块长度或编号错误', 400)
    frame = db.execute('SELECT * FROM frames WHERE session_id=? AND role=?', (key, role)).fetchone()
    part_hash = hashlib.sha256(request.body).digest()
    parts, data = b'', b''
    if frame:
        if (frame['sha'], frame['size']) != (sha, size):
            return failure('本局该位置已绑定另一张照片')
        parts, data = frame['parts'], frame['data']
        if index * 32 < len(parts):
            if parts[index*32:(index+1)*32] != part_hash:
                return failure('重传内容不一致')
            return JsonResponse({'ok': True, 'duplicate': True})
    if capture['state'] == 'ready' or len(data) != offset:
        return failure('请按顺序发送分块')
    data += request.body
    complete = len(data) == size
    if complete:
        try:
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError('checksum')
            data = clean_jpeg(data)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            db.execute('DELETE FROM frames WHERE session_id=? AND role=?', (key, role))
            return failure('JPEG 无效、尺寸超限或校验失败，请从第 0 块重传', 422)
        other = db.execute('SELECT 1 FROM frames WHERE session_id=? AND role<>? AND complete=1',
                           (key, role)).fetchone()
        if other:
            expires = publish(db, key)
            if not expires:
                return failure('取图码已用完，请稍后再试', 503)
            db.execute("UPDATE captures SET state='ready',lane=NULL,expires=? WHERE id=?", (expires, key))
            db.execute('INSERT OR REPLACE INTO display VALUES(1,?)', (key,))
    db.execute('INSERT OR REPLACE INTO frames VALUES(?,?,?,?,?,?,?)',
               (key, role, size, sha, data, complete, parts + part_hash))
    return JsonResponse({'ok': True, 'complete': complete})


def endpoint(transaction, digest, publish, pickup):
    # This subtree accepts only device bearer tokens. No browser cookies or admin privilege.
    @csrf_exempt
    def device(request, action, key=None, index=None):
        method = {'status': 'GET', 'pending': 'GET', 'parts': 'PUT'}.get(action, 'POST')
        if request.method != method:
            return failure('请求方法错误', 405)
        token = re.fullmatch(r'Bearer ([A-Za-z0-9_-]{43})', request.headers.get('Authorization', ''))
        if not token:
            return failure('设备认证失败', 401)
        fingerprint = hashlib.sha256(token[1].encode()).hexdigest()
        with transaction() as db:
            device = db.execute('SELECT role FROM devices WHERE fingerprint=?', (fingerprint,)).fetchone()
            if not device:
                return failure('设备认证失败', 401)
            role = device['role']
            required = {'start': 'entry', 'pending': 'exit', 'arm': 'exit', 'consent': 'exit'}
            if role != required.get(action, role):
                return failure('该设备没有此权限', 403)
            if action == 'pending':
                active = db.execute('SELECT id FROM captures WHERE lane=1').fetchone()
                if not active:
                    return JsonResponse({'state': 'idle'})
                key = active['id']
            now = int(time.time())
            row = db.execute('SELECT * FROM captures WHERE id=?', (key,)).fetchone()
            if not row and action == 'start':
                if db.execute('SELECT 1 FROM used WHERE id=?', (digest(key),)).fetchone():
                    return failure('场次已经结束', 410)
                if db.execute('SELECT 1 FROM captures WHERE lane=1').fetchone():
                    return failure('滑道已有未结束场次')
                if db.execute('SELECT coalesce(sum(length(data)),0) FROM frames').fetchone()[0] >= 512*1024**2:
                    return failure('照片暂存空间已满', 507)
                db.execute("INSERT INTO captures VALUES(?,'waiting',1,?)", (key, now+WAIT))
                db.execute('INSERT INTO used VALUES(?,?)', (digest(key), now+WAIT+86400))
            elif not row:
                return failure('场次已结束或过期', 410)
            elif action == 'cancel':
                if row['state'] == 'ready':
                    return failure('已出码，请从领取页删除')
                db.execute('DELETE FROM captures WHERE id=?', (key,))
                return JsonResponse({'state': 'idle'})
            elif action == 'arm' and row['state'] == 'waiting':
                db.execute("UPDATE captures SET state='armed' WHERE id=?", (key,))
            elif action == 'consent':
                if row['state'] == 'waiting':
                    return failure('请先锁定出口场次')
                if row['state'] == 'armed':
                    db.execute("UPDATE captures SET state='uploading' WHERE id=?", (key,))
            elif action == 'parts':
                return receive(db, request, row, role, int(index), publish)
            row = db.execute('SELECT * FROM captures WHERE id=?', (key,)).fetchone()
            info = {'session_id': key, 'state': row['state'], 'seconds': max(0, row['expires']-now)}
            if row['state'] == 'ready':
                info['seconds'] = 0
                if role == 'exit':
                    info.update(pickup(db, key, request.GET.get('qr') == '1'))
            return JsonResponse(info)
    return device
