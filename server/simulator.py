"""SlideX 双端模拟器。运行 py server/simulator.py，照片只在本局内存中暂存。"""

import base64
import io
import math
import queue
import threading
import time
import tkinter as tk
import uuid
import webbrowser
from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import filedialog, messagebox
from urllib.parse import urlsplit

from PIL import Image, ImageOps, ImageTk

from device_client import Device, DeviceError, HOST, demo_image


class Notice(Exception):
    """可以直接展示的本地提示。"""


def capture(role, sid, path):
    if not path:
        return demo_image(role, sid)
    # 仅发送重新编码的像素，避免上传相机位置等 EXIF 信息。
    with Image.open(path, formats=['JPEG']) as source:
        source.thumbnail((1280, 1280))
        image = ImageOps.exif_transpose(source).convert('RGB')
        image.info.clear()
        for quality in (88, 76, 64, 50):
            output = io.BytesIO()
            image.save(output, 'JPEG', quality=quality)
            if output.tell() <= 512 * 1024:
                return output.getvalue()
            image.thumbnail((960, 960))
        raise Notice('压缩后照片仍超过 512 KiB，请换一张。')


def checked(reply, sid, *states):
    if reply.get('session_id') != sid:
        raise Notice('局号不匹配，已停止本局操作。请核对两端配置。')
    if reply.get('state') not in states:
        raise Notice('设备状态尚未就绪，请稍后重试。')
    return reply


@dataclass(frozen=True)
class Round:
    # 每个后台任务只前进一步。网络异常时保留上个成功步骤的快照。
    phase: str = 'setup'
    entry: Device | None = None
    exit: Device | None = None
    sid: str = ''
    first: bytes = b''
    second: bytes = b''
    deadline: float = 0
    code: str = ''
    link: str = ''
    qr: Image.Image | None = None

    def fresh(self):
        return Round('idle', self.entry, self.exit)

    def advance(self, path=None):
        sid = self.sid
        if self.phase == 'setup':
            return Round('idle', Device('entry'), Device('exit'))
        if self.phase == 'first':
            return replace(self, phase='start', first=capture('entry', sid, path))
        if self.phase == 'start':
            checked(self.entry.start(sid), sid, 'waiting')
            return replace(self, phase='pending')
        if self.phase == 'pending':
            pending = self.exit.pending()
            if pending.get('state') == 'idle':
                raise Notice('出口还未收到本局，请稍后重试。')
            checked(pending, sid, 'waiting')
            return replace(self, phase='arm', deadline=time.monotonic() + pending['seconds'])
        if self.phase == 'arm':
            checked(self.exit.arm(sid), sid, 'armed')
            return replace(self, phase='armed')
        if self.phase == 'second':
            return replace(self, phase='review', second=capture('exit', sid, path))
        if self.phase == 'consent':
            status = checked(self.exit.consent(sid), sid, 'uploading', 'ready')
            phase = 'result' if status['state'] == 'ready' else 'verify'
            return replace(self, phase=phase, deadline=0)
        if self.phase == 'verify':
            status = checked(self.entry.status(sid), sid, 'uploading', 'ready')
            return replace(self, phase='result' if status['state'] == 'ready' else 'send_first')
        if self.phase == 'send_first':
            self.entry.upload(sid, self.first)
            return replace(self, phase='send_second')
        if self.phase == 'send_second':
            self.exit.upload(sid, self.second)
            return replace(self, phase='result')
        if self.phase == 'result':
            result = checked(self.exit.status(sid), sid, 'ready')
            seconds = max(0, min(90, result['seconds']))
            if not seconds and not result.get('code'):
                return replace(self, phase='ready', deadline=0)
            link, code = result.get('link', ''), result['code']
            url = urlsplit(link)
            if (seconds or link) and (url.scheme != 'https' or url.netloc != HOST or url.path != '/take/'):
                raise Notice('领取链接无效，请重试。')
            if len(code) != 4 or not code.isascii() or not code.isdigit():
                raise Notice('取图码无效，请重试。')
            qr = None
            if seconds:
                with Image.open(io.BytesIO(base64.b64decode(result['qr'])), formats=['PNG']) as image:
                    qr = image.resize((210, 210), Image.Resampling.NEAREST)
            return replace(self, phase='ready', code=code, link=link, qr=qr,
                           deadline=time.monotonic() + seconds)
        if self.phase == 'cancel':
            self.entry.cancel(sid)
            return self.fresh()
        raise ValueError('当前阶段需要玩家操作')


HINT = {
    'setup': '正在读取入口和出口配置…',
    'idle': '从三楼开始。默认使用合成图，也可选用获准拍摄的本机 JPEG。',
    'first': '入口正在本机模拟拍照…', 'start': '入口正在开局…',
    'pending': '出口正在查找待接收的局号…', 'arm': '局号一致，正在准备出口…',
    'armed': '出口已就绪。等游客到达并站稳，再模拟出口拍照。',
    'second': '出口正在本机模拟拍照…',
    'review': '同意后两图将上传至香港服务器，24 小时内持码者可下载或删除。联调请使用非人像测试图。',
    'consent': '正在记录游客同意…', 'verify': '入口正在核对上传许可…',
    'send_first': '正在上传入口照片…', 'send_second': '正在上传出口照片…',
    'result': '正在出口获取取图码…', 'cancel': '正在取消本局…',
    'ready': '请先记下取图码。开始下一局后，本机将清空本局预览和领取信息。',
}

BG, INK, MUTED, TEAL = '#edf3f5', '#142e3e', '#496574', '#066c62'
FONT = 'Microsoft YaHei UI'


def label(parent, text='', size=15, color=INK, bold=False, **options):
    return tk.Label(parent, text=text, bg=parent['bg'], fg=color,
                    font=(FONT, -size, 'bold' if bold else 'normal'), **options)


def button(parent, text, action, primary=False):
    return tk.Button(parent, text=text, command=action, relief='flat', borderwidth=0,
                     padx=14, pady=8, cursor='hand2', font=(FONT, -15, 'bold'),
                     bg=TEAL if primary else '#e3eef0', fg='white' if primary else INK,
                     disabledforeground='#c1ddd9' if primary else '#647a86')


def preview(parent, width, height):
    box = tk.Frame(parent, bg='#eff4f6', width=width, height=height)
    box.pack_propagate(False)
    box.pack(pady=8)
    picture = label(box, color=MUTED)
    picture.photo = None
    picture.pack(fill='both', expand=True)
    return picture


def display(widget, image, placeholder=''):
    widget.photo = ImageTk.PhotoImage(image) if image is not None else None
    widget.configure(image=widget.photo or '', text=placeholder)


class Simulator:
    def __init__(self, root):
        self.root = root
        root.title('SlideX  ·  纪念照双端模拟器')
        root.configure(bg=BG, padx=24, pady=18)
        self.events = queue.SimpleQueue()
        self.round = Round()
        self.paths = [None, None]
        self.busy = False

        header = tk.Frame(root, bg=BG)
        header.pack(fill='x')
        label(header, 'SlideX', 26, bold=True).pack(side='left')
        label(header, '  /  双格纪念照模拟器', 16, MUTED).pack(side='left')
        self.session = label(header, color=MUTED)
        self.session.pack(side='right')

        self.panels = tk.Frame(root, bg=BG)
        self.receipt = tk.Frame(root, bg=BG)
        self.cards, self.source, self.choose, self.photos = [], [], [], []
        for index, title in enumerate(('三楼  ·  入口', '二楼  ·  出口')):
            card = self.card(self.panels, index, title)
            self.cards.append(card)
            self.photos.append(preview(card, 364, 204))
            row = tk.Frame(card, bg='white')
            row.pack(fill='x', pady=(0, 12))
            source = label(row, color=MUTED, size=14)
            source.pack(side='left')
            self.source.append(source)
            choose = button(row, '选择 JPEG', lambda i=index: self.select(i))
            choose.pack(side='right')
            self.choose.append(choose)

        self.start = button(self.cards[0], '1   模拟拍照并开局', self.begin, True)
        self.start.pack(fill='x')
        label(self.cards[0], '获游客同意后，两端才会上传照片。', 14, MUTED).pack(pady=(12, 0))
        # 两个位置固定，避免双击“到达”时误点同意。
        self.arrive = button(self.cards[1], '2   模拟到达并拍照', lambda: self.run('second'), True)
        self.arrive.pack(fill='x')
        self.approve = button(self.cards[1], '3   我同意上传这两张照片', lambda: self.run('consent'), True)
        self.approve.pack(fill='x', pady=(8, 0))

        album = self.card(self.receipt, 0, '本局照片')
        self.album = []
        for title in ('三楼入口', '二楼出口'):
            self.album.append(preview(album, 364, 131))
            label(album, title, 14, MUTED).pack()
        ticket = self.card(self.receipt, 1, '扫码领取纪念照')
        self.qr = preview(ticket, 364, 210)
        self.code = label(ticket, size=23, color=TEAL, bold=True)
        self.code.pack()
        self.validity = label(ticket, size=14, color=MUTED)
        self.validity.pack(pady=(0, 8))
        self.open_page = button(ticket, '打开领取页', self.open_link, True)
        self.open_page.pack(fill='x')

        self.footer = tk.Frame(root, bg=BG)
        self.footer.pack(side='bottom', fill='x')
        self.hint = label(self.footer, anchor='w', justify='left', wraplength=820)
        self.hint.pack(fill='x', pady=(0, 10))
        self.timer = label(self.footer, color=TEAL, bold=True)
        self.timer.pack(side='left')
        self.cancel = button(self.footer, '取消本局', self.stop)
        self.retry = button(self.footer, '重试当前步骤', self.run, True)
        self.run()
        self.tick()

    @staticmethod
    def card(parent, index, title):
        card = tk.Frame(parent, bg='white', padx=18, pady=16)
        card.pack(side='left', padx=(16 * index, 0), fill='both', expand=True)
        label(card, title, 19, bold=True).pack(anchor='w')
        return card

    def select(self, index):
        if self.paths[index]:
            self.paths[index] = None
        else:
            path = filedialog.askopenfilename(parent=self.root, title='选择已获授权的本机照片',
                                              filetypes=[('JPEG 照片', '*.jpg *.jpeg *.jpe')])
            if not path:
                return
            self.paths[index] = Path(path)
        retry = self.round.phase in ('first', 'second')
        self.render('已更换图片来源，请重试拍照。' if retry else '')

    def begin(self):
        self.round = replace(self.round, sid=str(uuid.uuid4()))
        self.run('first')

    def run(self, phase=None):
        if self.busy:
            return
        if phase:
            self.round = replace(self.round, phase=phase)
        current = self.round
        path = self.paths[1 if current.phase == 'second' else 0]
        self.busy = True
        self.render()

        def worker():
            try:
                result = current.advance(path)
            except (DeviceError, Notice) as exc:
                result = exc
            except Exception:
                if current.phase in ('first', 'second'):
                    result = Notice('无法读取照片，请检查 JPEG 或改用合成图。')
                else:
                    result = Notice('操作失败，请检查设备配置和服务响应后重试。')
            self.events.put(result)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(60, self.finish)

    def finish(self):
        try:
            result = self.events.get_nowait()
        except queue.Empty:
            self.root.after(60, self.finish)
            return
        self.busy = False
        if isinstance(result, Exception):
            if isinstance(result, DeviceError) and result.status == 410:
                self.reset('本局已过期或已取消，请重新开局。')
                return
            if isinstance(result, DeviceError) and result.status == 409 and self.round.phase == 'cancel':
                # 上传成功但响应丢失时，已出码的场次只能从领取页删除。
                self.run('result')
                return
            self.render(str(result))
            return
        self.round = result
        if result.phase == 'idle':
            self.reset()
        elif result.phase in ('armed', 'review', 'ready'):
            self.render()
        else:
            self.run()

    def stop(self):
        phase = self.round.phase
        if phase in ('ready', 'first'):
            self.reset()
        elif phase == 'cancel':
            if messagebox.askyesno('清空本机', '取消未确认，服务器可能仍有本局记录。仍要清空本机吗？'):
                self.reset()
        else:
            self.run('cancel')

    def reset(self, note=''):
        self.round = self.round.fresh()
        self.paths = [None, None]
        for view in self.photos + self.album + [self.qr]:
            display(view, None)
        self.code.configure(text='')
        self.render()
        if note:
            self.hint.configure(text=note)

    def render(self, error=''):
        r, phase = self.round, self.round.phase
        ready = phase == 'ready'
        self.hint.configure(text=error or HINT[phase], fg='#ae3820' if error else INK)
        self.session.configure(text=f'本局  {r.sid[:8]}' if r.sid else '等待开局')
        self.retry.pack_forget()
        if error:
            self.retry.pack(side='right', padx=(10, 0))
        action = {'ready': '下一局', 'cancel': '仅清空本机'}.get(phase, '取消本局')
        self.cancel.configure(text=action, state='normal' if r.sid and not self.busy else 'disabled')
        self.cancel.pack(side='right')
        (self.panels if ready else self.receipt).pack_forget()
        (self.receipt if ready else self.panels).pack(fill='both', expand=True, pady=16)
        if ready:
            self.code.configure(text=f'取图码   {r.code}' if r.code else '未能取回四位码')
            self.validity.configure(text='取图码自出码起 24 小时内有效' if r.code else '')
            self.open_page.configure(state='normal' if r.link else 'disabled')
            display(self.qr, r.qr, '二维码已过期')
            if not r.code:
                self.hint.configure(text='照片已上传。恢复连接时二维码已过期，服务端未返回取图码。')
        for i, data in enumerate((r.first, r.second)):
            view = self.album[i] if ready else self.photos[i]
            if data and view.photo is None:
                with Image.open(io.BytesIO(data)) as image:
                    image.thumbnail((364, 131 if ready else 204))
                    display(view, image)
            elif not data:
                display(view, None, ('等待入口拍照', '等待游客到达')[i])
            path = self.paths[i]
            choose = not self.busy and (phase in ('idle', 'first') or (i and phase in ('armed', 'second')))
            self.choose[i].configure(text='改用合成图' if path else '选择 JPEG',
                                     state='normal' if choose else 'disabled')
            self.source[i].configure(text='本机 JPEG' if path else '本局合成图')
        self.start.configure(state='normal' if phase == 'idle' else 'disabled',
                             text='入口已拍照' if r.first else '1   模拟拍照并开局')
        self.arrive.configure(state='normal' if phase == 'armed' else 'disabled',
                              text='出口已拍照' if r.second else '2   模拟到达并拍照')
        self.approve.configure(state='normal' if phase == 'review' else 'disabled')
        self.update_timer()

    def update_timer(self):
        r = self.round
        remaining = max(0, math.ceil(r.deadline - time.monotonic()))
        text = ''
        if r.phase == 'ready':
            text = f'扫码剩余 {remaining} 秒' if remaining else '扫码已结束'
            if not remaining and r.code:
                self.reset('本局已收起。游客仍可在首页凭记下的四位码领取。')
                return
            self.open_page.configure(text='打开领取页' if remaining else '打开取图首页')
        elif r.deadline:
            text = f'等待剩余 {remaining} 秒' if remaining else '等待已超时，请取消本局'
            if not remaining and not self.busy and r.phase in ('armed', 'review'):
                self.reset('本局已超时，本地预览已清空。')
                return
        self.timer.configure(text=text)

    def tick(self):
        self.update_timer()
        self.root.after(250, self.tick)

    def open_link(self):
        link = self.round.link
        if time.monotonic() >= self.round.deadline:
            url = urlsplit(link)
            link = f'{url.scheme}://{url.netloc}/'
        if not webbrowser.open(link):
            messagebox.showwarning('打开失败', '请用手机扫码或在玩家首页输入取图码。')


if __name__ == '__main__':
    window = tk.Tk()
    Simulator(window)
    window.mainloop()
