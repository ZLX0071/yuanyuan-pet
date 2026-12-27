"""Local chat invitations. No transcript, sentiment profile or model commands."""
import re
import sqlite3
import time

from PyQt6.QtCore import QTimer

from .visits import PICKUP

KEY = "chat_reactions.v1"
MOVING = {"bring": "缘缘去叼球了", "cuddle": "缘缘过来蹭蹭你", "paw": "缘缘来递爪了"}
READY = {"bring": "点缘缘，一起玩球", "cuddle": "点缘缘，摸摸头", "paw": "点缘缘，握个手"}


SCENES = {"greet": "缘缘探头向你挥爪", "celebrate": "缘缘在为你撒欢"}


def scene_cue(text):
    """仅匹配完整短句，避免把否定、引语、疑问或转述当成庆祝。"""
    phrase = text.strip(" ！!。～~")
    if re.fullmatch(r"(?:缘缘[，, ]*)?(?:你好|早上好|晚上好|我回来啦|我回来了)[呀啊]?", phrase) or phrase == "缘缘":
        return "greet"
    if re.fullmatch(r"(?:缘缘[，, ]*)?(?:我今天|今天我|今天|我)?(?:真|很|好|太|特别|超|挺)?(?:开心|高兴)[啊呀啦了]?", phrase):
        return "celebrate"


class ChatReactions:
    def __init__(self, visits, window, busy):
        self.visits, self.window, self.busy = visits, window, busy
        self.home, self.pet = visits.home, visits.pet
        self.save = self.home.save
        self.enabled = self.save.get(KEY, True) is True
        self.active = None
        self.until = self.last_start = 0.
        self.previous = None
        self.scene_times = {}
        self.pending = None
        self.notice = QTimer(window)
        self.notice.setSingleShot(True)
        self.notice.timeout.connect(self.show)
        visits.chat = self
        window.reactions_requested.connect(self.toggle)
        window.stop_requested.connect(self.stop)
        window.closed.connect(self.stop)
        self.show()

    def show(self, message=""):
        self.notice.stop()
        active = bool(self.active or self.pending)
        self.window.set_reactions(self.enabled, message, active)
        if message and not active:
            self.notice.start(6000)

    def toggle(self, enabled):
        self.stop()
        try:
            self.save.set(KEY, enabled)
        except (OSError, sqlite3.Error):
            # Fail closed even if a read-only profile cannot persist the opt-out.
            self.enabled = False
            self.show("本次已关，设置未保存")
            return
        self.enabled = enabled
        self.show()

    @property
    def in_place(self):
        return self.active in SCENES

    def finish(self):
        if self.in_place and self.pet.sm._gesture == self.active:
            self.pet.sm.note_interaction()
        self.active = None
        self.show()

    def accepted(self, kind):
        self.show({"bring": "接住啦，一起跑！", "paw": "小爪爪交给你啦",
                   "cuddle": "我在，就这样靠一会儿吧"}[kind])

    def clear_pending(self):
        if self.pending:
            self.pending = None
            self.show()

    def anticipate(self, kind):
        if not self.active and kind and not self.block_reason(kind):
            self.pending = (kind, time.monotonic()+12)
            self.show("等回复后一起玩")
            return self.pending

    def check_pending(self):
        if self.pending:
            kind, deadline = self.pending
            if (time.monotonic() >= deadline or self.block_reason(kind)
                    or self.pet._press_pos is not None or self.pet.sm.current == "drag"):
                self.clear_pending()

    def resolve(self, token, success):
        self.check_pending()
        if token is not None and self.pending is token:
            self.clear_pending()
            if success:
                self.start(token[0])

    def stop(self):
        self.clear_pending()
        if self.active:
            self.visits.cancel()
            if self.active:
                self.finish()

    def block_reason(self, kind):
        home, pet, window = self.home, self.pet, self.window
        cfg, life = home.settings, home.life
        if not self.enabled or not window.isVisible() or window.isMinimized():
            return "聊天动作已关"
        if pet.focus and pet.focus.on:
            return "专注中，安静陪你"
        if not home.allowed() or self.visits.quiet() or self.busy():
            return "先安静陪你"
        if not cfg.visits or not pet.sm.roaming:
            return "已关闭主动来访" if not cfg.visits else "原地陪伴中"
        if life.need() or home.asking:
            return "先补充饭水吧"
        if kind == "bring":
            if not cfg.toy or not cfg.autoplay:
                return "生活角里已关闭玩球"
            if life.mood < 45 or life.hunger < 40 or life.hydration < 35:
                return "缘缘想先歇一歇"
        return ""

    def target(self, geo):
        # Keep the dog on its own monitor, beside the chat even if it overlaps the floor.
        frame = self.window.frameGeometry()
        width = self.pet.width()
        if geo.intersects(frame):
            options = [x for x in (frame.left()-width-10, frame.right()+11)
                       if geo.left() <= x <= geo.right()+1-width]
            if options:
                return min(options, key=lambda x: abs(x-self.pet.x()))
        return self.pet._bounded_x(geo.center().x()-width//2, geo)

    def start(self, kind):
        if not self.enabled or (kind not in MOVING and kind not in SCENES):
            return
        now = time.monotonic()
        if self.active:
            # Comfort takes precedence over an invitation to play.
            if kind != "cuddle" or self.active == kind:
                return
            self.stop()
        reason = self.block_reason(kind)
        if reason:
            self.show(reason)
            return
        if (self.previous == kind and now < self.last_start + 25
                or now < self.scene_times.get(kind, -1e9) + 25):
            self.show("刚刚回应过啦")
            return
        home, pet = self.home, self.pet
        if (home.trip or home.meal or home.chasing or pet.ball.isVisible() or self.visits.offer
                or pet._press_pos is not None or pet._physics.mode != "rest"
                or pet.sm.current not in ("idle", "walk", "dozy", "sleep", "excited", "look")):
            self.show("等缘缘忙完再试吧")
            return
        if kind in SCENES:
            if pet.gait.route or not pet.sm.play_gesture(kind):
                self.show("等缘缘坐好再试吧")
                return
            self.active = kind
            self.scene_times[kind] = now
            self.until = now + 6
            self.show(SCENES[kind])
            return
        self.active = self.previous = kind
        self.last_start = now
        self.until = now + 45
        self.visits.welcome_until = 0.
        self.show(MOVING[kind])
        pet.return_home(PICKUP if kind == "bring" else kind)

    def arrived(self):
        self.show(READY[self.active])
