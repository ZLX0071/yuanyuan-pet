"""Local, interruptible invitations. All presence and visit times stay in memory."""
import time

from ..sense.presence import Presence
from ..life.pace import read_pace

PICKUP = "pick_up_ball"
VISITS = ("bring", "cuddle", "welcome", "paw")
ROUTES = (PICKUP, *VISITS)


class Visits:
    def __init__(self, home, quiet, say, dismiss, respond):
        self.home, self.pet, self.life = home, home.pet, home.life
        self.quiet, self.say, self.dismiss, self.respond = quiet, say, dismiss, respond
        self.pace = read_pace(home.save)
        self.unanswered = 0
        self.checkin = None
        self.continuity = None
        self.open_local = None
        self.local_question = False
        self.presence = Presence()
        self.here = False
        self.welcome_until = self.next_invite = self.next_welcome = 0.
        self.offer = None
        self.line = ""
        self.expires = 0.
        self.last = None
        self.streak = 0
        self.chat = None
        home.visits = self

    @property
    def carrying(self):
        return self.home.trip == "bring" or self.offer == "bring"

    @property
    def chatting(self):
        return bool(self.chat and self.chat.active)

    def allowed(self):
        if self.chatting:
            # A submitted message itself establishes presence without global input access.
            return (time.monotonic() < self.chat.until
                    and not self.chat.block_reason(self.chat.active))
        return self.here and self.home.allowed() and self.pet.sm.roaming and not self.quiet()

    def observe(self, idle, now):
        returned = self.presence.update(idle, now)
        self.here = idle is not None and not self.presence.away
        if returned:
            # Don't replace a muted greeting with an unrelated invitation.
            self.next_invite = max(self.next_invite, now + 20*60)
        if self.chatting:
            if not self.allowed() or self.presence.away:
                self.cancel()
            return
        if not self.allowed():
            self.cancel()
        elif (returned and self.home.settings.welcome and now >= self.next_welcome
              and not self.home.busy() and self.pet._press_pos is None):
            self.welcome_until = now + 20

    def choose(self, elapsed):
        now = time.monotonic()
        if not self.allowed():
            return False
        settings = self.home.settings
        if self.welcome_until > now and settings.welcome:
            self.welcome_until = 0.
            self.next_welcome = now + (7200 if self.pace == "light" else 900)
            self.pet.return_home("welcome")
            return True
        if (self.pace == "gesture" or not settings.visits or elapsed < self.life.visit_delay or now < self.next_invite
                or self.life.need() or self.home.asking):
            return False
        if self.continuity and self.continuity.due() and now >= self.next_welcome:
            self.next_invite = now + 3600
            self.next_welcome = now + 15*60
            self.pet.return_home("welcome")
            return True
        can_play = (settings.toy and settings.autoplay and self.life.mood >= 45
                    and self.life.hunger >= 40 and self.life.hydration >= 35)
        play = can_play and (self.last == "cuddle" or (not self.last and self.life.mood >= 70))
        kind = "bring" if play else "cuddle"
        # Keep an occasional alternative, and let hunger, mood and toy settings win.
        journal = self.life.journal
        preference = journal.favorite if journal else None
        # A quiet paw can replace cuddling, but never initiate play when sad.
        if (self.life.mood < 45 and journal and journal.manner.established
                and journal.manner.style == preference == "shake"
                and self.last != "paw"):
            kind = "paw"
        favorite = {"pet": "cuddle", "shake": "paw", "play_ball": "bring"}.get(preference)
        if favorite and self.life.mood >= 45:
            if favorite == self.last and self.streak >= 2:
                kind = "bring" if favorite == "cuddle" and can_play else "cuddle"
            elif favorite != "bring" or can_play:
                kind = favorite
        self.next_invite = now + (7200 if self.pace == "light" else 3600)
        self.pet.return_home(PICKUP if kind == "bring" else kind)
        return True

    def arrive(self, purpose):
        pet = self.pet
        if (not self.allowed() or (not self.chatting and self.home.busy())
                or (purpose != "welcome" and self.life.need())):
            if self.chatting:
                self.chat.finish()
            pet.sm.force("idle")
            return
        if purpose == PICKUP:
            pet.return_home("bring")
            return
        pet.sm.force("idle")
        self.offer = purpose
        self.expires = time.monotonic()+11
        if not self.chatting and purpose != "welcome":
            self.streak = self.streak + 1 if self.last == purpose else 1
            self.last = purpose

    def stop(self):
        self.local_question = False
        if self.chatting:
            self.chat.finish()
        elif self.line:
            self.dismiss(self.line)
        self.offer = None
        self.line = ""

    def cancel(self):
        self.welcome_until = 0.
        if self.chat and self.chat.in_place:
            self.chat.finish()
        if self.offer or self.home.trip in ROUTES:
            self.stop()
            self.pet.sm.force("idle")

    def tick(self):
        if self.chat and self.chat.in_place:
            if self.pet.sm._gesture != self.chat.active or not self.allowed():
                self.chat.finish()
            return
        if not self.offer and self.home.trip not in ROUTES:
            if self.chatting:
                self.chat.finish()
            return
        if not self.allowed() or (not self.chatting and not self.line and self.home.busy()):
            self.cancel()
            return
        if not self.offer:
            return
        now = time.monotonic()
        if now >= self.expires:
            if self.line and not self.chatting and self.offer in ("bring", "cuddle", "paw"):
                self.unanswered = min(2, self.unanswered + 1)
                if self.unanswered == 2:
                    self.next_invite = max(self.next_invite, now + 7200)
            self.cancel()
        elif not self.line and not self.pet.gait.route:
            close = self.life.intimacy >= 40
            if self.offer == "bring":
                self.line = "球球叼来啦，点我一起玩！" if close else "点我扔个球，好吗？"
            elif self.offer == "paw":
                self.line = ("想轻轻握住你的手，点点我好吗？" if self.life.mood < 45
                             else "爪爪准备好啦，点我握个手！")
                self.pet.sm._start_gesture("thanks", now)
            elif self.offer == "welcome":
                if self.pace == "gesture" and not self.chatting:
                    self.pet.sm._start_gesture("wave", now)
                    self.pet._touch_time = now
                    self.stop()
                    return
                self.line = "终于等到你啦，点我抱抱！" if close else "欢迎回来！点我摸摸头吧。"
                event = self.checkin() if self.checkin and self.home.settings.welcome else None
                question = self.continuity.welcome() if not event and self.continuity else None
                self.local_question = bool(question)
                self.line = event or question or self.line
                sm = self.pet.sm
                if not sm.manner.established or not sm._start_gesture("greet", now):
                    sm._start_gesture("wave", now)
                self.pet._touch_time = now
            else:
                self.line = "想靠着你，点我蹭蹭吧。" if self.life.mood < 45 else "想你啦，点我摸摸头吧。"
                if not self.chatting or not self.pet.sm._start_gesture("comfort", now):
                    self.pet.sm._start_gesture("nuzzle", now)
                self.pet._touch_time = now
            if self.chatting:
                self.chat.arrived()
            else:
                self.say(self.line)

    def accept(self):
        if not self.offer:
            return False
        if not self.allowed() or time.monotonic() >= self.expires:
            self.cancel()
            return True
        if self.local_question and self.open_local:
            self.stop()
            self.open_local()
            return True
        kind = self.offer
        chat = self.chat if self.chatting else None
        self.stop()
        if self.respond(kind):
            self.unanswered = 0
            if chat:
                chat.accepted(kind)
        return True
