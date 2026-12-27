"""A mouse-transparent bedside scene, driven by the existing pet and idle clocks."""
from dataclasses import asdict, dataclass, field
import sqlite3
import sys
import time

from PyQt6.QtCore import QRect, Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from .visits import PICKUP, ROUTES, VISITS
from .decor import THEMES, draw_corner
from .floorplan import anchors, bounds, enabled, paint_item, placement, valid_positions

KEY = "living_corner.v1"
ASKED = "living_corner.last_request"
ASK_INTERVAL = 2*60*60
REQUESTS = {"food": "饭盆空啦，点我添粮好吗？", "water": "有点渴啦，点我加水好吗？"}
MODES = {"auto": "按需展开", "pin": "始终展开", "off": "收起"}
SIDES = {"left": "左下角", "right": "右下角"}


@dataclass(frozen=True)
class Layout:
    mode: str = "auto"
    side: str = "right"
    theme: str = "sage"
    rug: bool = True
    toy: bool = True
    autoplay: bool = True
    bowls: bool = True
    automatic: bool = True
    positions: dict = field(default_factory=dict)
    seek: bool = True
    visits: bool = True
    welcome: bool = True

    @classmethod
    def read(cls, save):
        raw = save.get(KEY)
        if not isinstance(raw, dict):
            return cls()
        choices = {"mode": MODES, "side": SIDES, "theme": THEMES}
        valid = {}
        for k, default in asdict(cls()).items():
            v = raw.get(k)
            if type(v) is type(default) and (k not in choices or v in choices[k]):
                valid[k] = v
        valid["positions"] = valid_positions(raw.get("positions"))
        return cls(**valid)


def furniture(p, layout, toy):
    p.save()
    if layout.side == "right":
        p.translate(260, 0)
        p.scale(-1, 1)
    draw_corner(p, theme=layout.theme, rug=layout.rug, toy=layout.toy, with_ball=toy)
    p.restore()


class LivingCorner(QWidget):
    stock_changed = pyqtSignal()

    def __init__(self, pet, save, fullscreen, busy, life=None):
        flags = Qt.WindowType
        super().__init__(None, flags.Tool | flags.FramelessWindowHint | flags.WindowStaysOnTopHint
                         | flags.WindowTransparentForInput | flags.WindowDoesNotAcceptFocus
                         | flags.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.pet, self.save = pet, save
        self.fullscreen, self.busy = fullscreen, busy
        self.settings = Layout.read(save)
        self.visits = None
        self.life = life
        self.asking = None
        self.request_time = self.save.get(ASKED)
        self.satisfied_until = 0.
        self.served_at = 0.
        self.meal = None
        self.manual_water = False
        self.retry_at = 0.
        self.scene = {}
        self.toy_visible = True
        self.played_since = None
        self.docked = False
        self.arrival = 0.
        self.chasing = False
        self.trip = None
        self.doze_after = next((float(b.trigger.params["s"]) for b in pet.pack.behaviors
                                if b.to_state == "dozy" and b.trigger.type == "idle_time"
                                and isinstance(b.trigger.params.get("s"), (int, float))), 120.)
        pet.corner = self
        pet.sm.idle_action = self.idle
        pet.sm.state_changed.connect(self.changed)

    def full(self, kind):
        return self.life is None or self.life.stock.get(kind, True)

    def refill(self, kind):
        if not self.life or not self.life.refill(kind):
            return False
        self.stock_changed.emit()
        self.update()
        self.retry_at = 0.
        pet = self.pet
        if self.asking == kind:
            pet.sm.force("idle")
        if self.allowed() and not self.asking and pet._press_pos is None and not pet.gait.route:
            if pet.sm.current == "hungry":
                pet.sm.force("idle")
            if pet.sm.current == "idle":
                pet.sm.play_gesture("thanks")
        return True

    def clear_meal(self):
        if self.meal:
            self.meal = None
            self.stock_changed.emit()

    def changed(self, old, new):
        if self.visits and self.visits.offer:
            self.visits.stop()
        if self.asking and new != "hungry":
            if "dismiss_request" in self.pet.actions:
                self.pet.actions["dismiss_request"](self.asking)
            self.asking = None
        if (self.meal and new == "idle" and time.monotonic()-self.served_at >= 3.9
                and self.allowed() and not self.busy()):
            # A short, quiet reaction without resetting the idle clock.
            self.satisfied_until = time.monotonic()+2
            self.pet.sm._start_gesture("savor" if self.meal == "food" else "nuzzle", time.monotonic())
        if (self.meal or self.docked or self.chasing or self.trip) and new == "idle":
            if self.pet.geometry().bottom() < self.pet._current_geo().bottom()-2:
                self.pet._physics.drop()
        if new != "eat":
            self.manual_water = False
            self.clear_meal()
        if new != "walk":
            self.trip = None
        if new not in ("sleep", "dozy"):
            self.docked = False
        if new not in ("walk", "play"):
            self.chasing = False

    def commit(self, settings):
        self.save.set(KEY, asdict(settings))
        self.settings = settings
        if settings.mode == "off":
            self.docked = False
        self.cancel_trip()
        self.sync(self.pet._current_geo())
        self.update()

    def cancel_trip(self):
        if self.visits:
            self.visits.cancel()
        self.satisfied_until = 0.
        if self.trip or self.chasing or self.meal or self.asking:
            self.pet.sm.force("idle")
        self.trip = None
        self.chasing = False

    def allowed(self):
        pet = self.pet
        return (self.settings.mode != "off" and pet.isVisible() and not self.fullscreen()
                and not (pet.focus and pet.focus.on) and not pet.silent.get("on"))

    def ready(self):
        pet = self.pet
        return (self.allowed() and pet.sm.roaming and not self.busy() and pet._press_pos is None
                and pet._physics.mode == "rest" and not pet.gait.route)

    def idle(self, since, elapsed):
        pet = self.pet
        if self.visits and self.visits.offer:
            return True
        if not self.ready():
            return False
        if self.visits and self.visits.welcome_until > time.monotonic() and self.visits.choose(elapsed):
            return True
        if (self.life and self.settings.bowls and self.settings.automatic
                and elapsed >= 5 and time.monotonic() >= self.retry_at):
            kind = self.life.available_need()
            if kind:
                pet.return_home(kind)
                return True
            if (self.settings.seek and self.life.missing_need() and self.can_ask()
                    and "request" in pet.actions):
                pet.return_home("request")
                return True
        if self.visits and self.visits.choose(elapsed):
            return True
        if pet.sm.current != "idle":
            return False
        if elapsed >= self.doze_after:
            pet.return_home("dozy")
            return True
        if (70 <= elapsed < min(99, self.doze_after-15) and self.played_since != since and self.settings.toy
                and self.settings.autoplay and pet.sm.stats_getter
                and (not self.life or not self.life.need())
                and pet.sm.stats_getter().get("hunger", 0) >= 30):
            self.played_since = since
            pet.return_home("toy")
            return True
        return False

    def can_ask(self):
        t = self.request_time
        return not (type(t) in (int, float) and 0 < t <= time.time() < t+ASK_INTERVAL)

    def target(self, geo, purpose):
        width = self.pet.width()
        if purpose in VISITS and self.visits and self.visits.chatting:
            return self.visits.chat.target(geo), geo.bottom()+1
        if purpose == "request" or purpose in VISITS:
            # Approach the front of the desktop without tracking the user's cursor.
            return self.pet._bounded_x(geo.center().x()-width//2, geo), geo.bottom()+1
        pts = anchors(geo, width, self.settings)
        if purpose == PICKUP:
            ball = pts["toy"]
            return self.pet._bounded_x(ball.x()-width//2, geo), ball.y()
        point = pts[purpose if purpose in ("food", "water") else "bed"]
        if purpose == "toy" and ("toy" in self.settings.positions or "bed" in self.settings.positions):
            point = pts["toy"]
            offset = round(width*.58) * (1 if point.x() > geo.center().x() else -1)
            return self.pet._bounded_x(point.x()+offset-width//2, geo), point.y()
        return self.pet._bounded_x(point.x()-width//2, geo), point.y()

    def arrive(self, purpose):
        pet = self.pet
        self.trip = None
        if self.visits and purpose in ROUTES:
            self.visits.arrive(purpose)
            return
        if purpose == "request":
            kind = self.life.missing_need() if self.life else None
            if (kind and self.can_ask() and self.allowed() and pet.sm.roaming and not self.busy()
                    and self.settings.seek and self.settings.automatic and self.settings.bowls
                    and "request" in pet.actions):
                self.request_time = time.time()
                try:
                    self.save.set(ASKED, self.request_time)
                except (sqlite3.Error, OSError):
                    pass  # Still throttle locally on a read-only disk.
                pet.sm.force("hungry", 9)
                self.asking = kind
                pet.actions["request"](kind)
            else:
                pet.sm.force("idle")
            return
        if purpose in ("food", "water"):
            self.retry_at = time.monotonic()+6
            try:
                if (self.allowed() and pet.sm.roaming and self.life and self.settings.automatic
                        and self.settings.bowls and self.life.take_meal(purpose)):
                    pet.sm.force("eat", 4)
                    self.served_at = time.monotonic()
                    self.meal = purpose
                    self.stock_changed.emit()
                    return
            except (sqlite3.Error, OSError):
                self.retry_at = time.monotonic()+120
            pet.sm.force("idle")
            return
        if purpose == "toy":
            toy_x = anchors(pet._current_geo(), pet.width(), self.settings)["toy"].x()
            approaching = pet.sm.current == "walk"
            previous = pet._walk_dir
            self.chasing = pet.play_fetch(toy_x)
            if self.chasing and approaching and previous != pet._walk_dir:
                pet.gait.reverse(time.monotonic(), previous)
            if not self.chasing:
                pet.sm.force("idle")
            return
        self.docked = self.settings.mode != "off"
        self.arrival = time.monotonic()
        if purpose == "bedtime":
            pet.sm.force("sleep")
        elif purpose == "dozy":
            pet.sm.force("dozy")
        else:
            pet.sm.force("sleep", 60)

    def sync(self, geo):
        """Align to the current work area on resize, display change or Dock movement."""
        pet = self.pet
        if not self.allowed():
            self.cancel_trip()
            self.hide()
            return 0
        if self.visits:
            self.visits.tick()
        if self.trip:
            pet._home_x, pet._home_floor = self.target(geo, self.trip)
            if pet._home_x != pet.x():
                pet._walk_dir = 1 if pet._home_x > pet.x() else -1
        resting = self.docked and pet.sm.current in ("sleep", "dozy")
        if self.asking and not pet.sm.roaming:
            self.cancel_trip()
        if not (resting or (self.trip and self.trip not in ("welcome", "cuddle", "paw")) or self.chasing or self.meal or self.asking
                or time.monotonic() < self.satisfied_until or self.settings.mode == "pin"):
            self.hide()
            return 0
        scale = pet.width()/161
        pts = anchors(geo, pet.width(), self.settings)
        self.toy_visible = not (self.chasing or pet.ball.isVisible() or pet.sm.current == "play"
                                or (self.visits and self.visits.carrying))
        scene = {k: pt for k, pt in pts.items() if enabled(self.settings, k)
                 and (k != "toy" or self.toy_visible) and (k != self.meal or pet.gait.route)}
        if self.scene != scene or getattr(self, "scale", None) != scale:
            self.scene, self.scale = scene, scale
            rect = QRect()
            for key, pt in scene.items():
                rect = rect.united(bounds(key, pt, scale))
            self.setGeometry(rect.intersected(geo))
            self.update()
        if not self.isVisible():
            self.show()
            pet.raise_()
        if self.chasing:
            return geo.bottom()+1 - pts["toy"].y()
        if not (resting or self.meal):
            return 0
        x, floor = self.target(geo, self.meal)
        if pet._press_pos is None and pet.x() != x:
            pet.move(x, pet.y())
        progress = min(1., max(0., (time.monotonic()-self.arrival)/.48))
        lift = round(23*scale * progress**2 * (3-2*progress)) if resting else 0
        return geo.bottom()+1-floor+lift

    def paintEvent(self, event):
        painter = QPainter(self)
        for key, point in self.scene.items():
            paint_item(painter, self.settings, key, point-self.geometry().topLeft(), self.scale,
                       full=self.full(key))
