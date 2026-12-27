"""A mouse-transparent bedside scene, driven by the existing pet and idle clocks."""
from dataclasses import asdict, dataclass
import sys
import time

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from .decor import THEMES, draw_corner

KEY = "living_corner.v1"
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
        return cls(**valid)


def placement(geo, width, side):
    """Return layer rect, destination of the pet's left edge, and ball center."""
    scale = min(width / 161, geo.width() / 260, geo.height() / 100)
    w, h = round(260*scale), round(100*scale)
    inset = min(24 + width//2, geo.width()//2)
    left = side == "left"
    anchor = geo.left() + inset if left else geo.right()+1 - inset - width%2
    bed = round((100 if left else 160)*scale)
    x = max(geo.left(), min(geo.right()+1-w, anchor-bed))
    rect = QRect(x, geo.bottom()+1-h, w, h)
    return rect, x+bed-width//2, x+round((214 if left else 46)*scale)


def furniture(p, layout, toy):
    p.save()
    if layout.side == "right":
        p.translate(260, 0)
        p.scale(-1, 1)
    draw_corner(p, theme=layout.theme, rug=layout.rug, toy=layout.toy, with_ball=toy)
    p.restore()


class LivingCorner(QWidget):
    def __init__(self, pet, save, fullscreen, busy):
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

    def changed(self, old, new):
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
        if self.trip or self.chasing:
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
        if not self.ready():
            return False
        if elapsed >= self.doze_after:
            pet.return_home("dozy")
            return True
        if (70 <= elapsed < min(99, self.doze_after-15) and self.played_since != since and self.settings.toy
                and self.settings.autoplay and pet.sm.stats_getter
                and pet.sm.stats_getter().get("hunger", 0) >= 30):
            self.played_since = since
            pet.return_home("toy")
            return True
        return False

    def arrive(self, purpose):
        pet = self.pet
        self.trip = None
        if purpose == "toy":
            _, _, toy_x = placement(pet._current_geo(), pet.width(), self.settings.side)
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
        resting = self.docked and pet.sm.current in ("sleep", "dozy")
        if not (resting or self.trip or self.chasing or self.settings.mode == "pin"):
            self.hide()
            return 0
        rect, target, _ = placement(geo, pet.width(), self.settings.side)
        if self.geometry() != rect:
            self.setGeometry(rect)
        if self.trip:
            pet._home_x = target
            pet._walk_dir = 1 if target > pet.x() else -1
        if resting and pet._press_pos is None and pet.x() != target:
            pet.move(target, pet.y())
        show_toy = not (self.chasing or pet.ball.isVisible() or pet.sm.current == "play")
        if self.toy_visible != show_toy:
            self.toy_visible = show_toy
            self.update()
        if not self.isVisible():
            self.show()
            pet.raise_()
        if not resting:
            return 0
        progress = min(1., max(0., (time.monotonic()-self.arrival)/.48))
        return round(rect.height()*.23 * progress**2 * (3-2*progress))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.scale(self.width()/260, self.height()/100)
        furniture(painter, self.settings, self.toy_visible)
