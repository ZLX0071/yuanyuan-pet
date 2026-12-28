"""鼠标抛接球。只在本轮保留屏幕坐标，由桌宠的动画时钟驱动。"""
import time

from .body_motion import chase_progress
from .throw_toy import ThrowToy


class FetchGame:
    def __init__(self, pet):
        self.pet = pet
        self.toy = ThrowToy()
        self.toy.limit_target = self.limit_target
        self.toy.thrown.connect(self.launch)
        self.toy.cancelled.connect(self.stop)
        self.phase = ""
        self.switching = False

    @property
    def carrying(self):
        return self.phase in ("return", "drop")

    def _force(self, state, duration):
        self.switching = True
        try:
            return self.pet.sm.force(state, duration)
        finally:
            self.switching = False

    def stop(self, reset=True):
        if not self.phase:
            return
        self.phase = ""
        self.origin = self.pickup = self.geo = None
        self.toy.hide()
        self.pet.ball.hide()
        if reset:
            self._force("idle", None)
        self.pet.update()

    def available(self):
        pet = self.pet
        return (pet.isVisible() and not pet.silent.get("on") and not pet._moved
                and not (pet.focus and pet.focus.on) and "carry_run" in pet.sm.pixmaps)

    def prepare(self):
        pet = self.pet
        self.stop()
        if not self.available():
            return False
        if pet.corner:
            pet.corner.cancel_trip()
        pet.sm.note_interaction()
        if not self._force("idle", 32):
            return False
        self.geo = pet._current_geo()
        self.origin = pet._bounded_x(pet.x(), self.geo)
        pet._physics.mode = "rest"
        pet.move(self.origin, self.geo.bottom()+1-pet.height())
        self.phase = "aim"
        self.until = time.monotonic()+30
        pet.ball.diameter = max(12, round(pet.width()*74/pet.gait.WIDTH))
        self.toy.present(self.geo, pet.geometry().center(), pet.ball.diameter, pet_rect=pet.geometry())
        return True

    def limit_target(self, target):
        pet = self.pet
        cx = self.origin + pet.width()//2
        sign = 1 if target >= cx else -1
        # Leave room for at least one stride and the muzzle, even at the Dock.
        margin = max(16, round(pet.width()*.24))
        lo, hi = self.geo.left()+margin, self.geo.right()-margin
        if (hi-cx if sign > 0 else cx-lo) < pet.width()*.7:
            sign = -sign
        return min(hi, max(lo, cx+sign*max(round(pet.width()*.7), abs(target-cx))))

    def launch(self, point, target):
        pet = self.pet
        if self.phase != "aim":
            return
        if not self.available() or self.geo != pet._current_geo():
            self.stop()
            return
        self.toy.hide()
        now = time.monotonic()
        target = self.limit_target(target)
        sign = 1 if target >= self.origin + pet.width()//2 else -1
        pet._walk_dir = sign
        pet.sm.note_interaction()
        if not self._force("walk", 12):
            self.stop()
            return
        self.phase = "chase"
        pet.ball.throw_from(self.geo, point, target, now)
        reach = round(pet.width()*126/pet.gait.WIDTH)
        self.pickup = pet._bounded_x(pet.ball.end-pet.width()//2-sign*reach, self.geo)
        self.travel = min(5., abs(self.pickup-self.origin)/max(240, pet.width()*3.2))
        self.duration = max(.9+self.travel, pet.ball.duration+.23)
        self.until = now+self.duration

    def chase_time(self, now):
        elapsed = now-self.pet.ball.t0
        if self.phase == "chase":
            # Preserve the existing bow's timing regardless of flight distance.
            remaining = self.until-now
            if remaining < .25:
                return 1.69-remaining
            return 1.44*elapsed/(self.duration-.25)
        return elapsed

    def tick(self, now, geo):
        pet = self.pet
        if not self.available() or geo != self.geo or now > self.until+10:
            self.stop()
            return
        floor = geo.bottom()+1
        if self.phase == "aim":
            self.toy.roll(now)
            if self.toy.dragging:
                self.until = now+30
                self._force("idle", 32)
            elif now >= self.until:
                self.stop()
            else:
                delta = self.toy.geometry().center()-pet.geometry().center()
                pet._look_target = max(-1., min(1., delta.x()/pet.width()))
                pet._look_pitch = max(-1., min(1., delta.y()/pet.height()))
                pet._look_until = now+.18
        elif self.phase == "chase":
            pet.ball.step(now)
            progress = chase_progress(self.chase_time(now))
            x = round(self.origin+(self.pickup-self.origin)*progress)
            pet._move_stride(x, floor, "run")
            if now >= self.until:
                self.phase = "catch"
                self._force("play", 2)
                self.until = now+.5
        elif self.phase == "catch" and now >= self.until:
            self.phase = "return"
            pet._walk_dir *= -1
            self._force("walk", 10)
            self.duration = .62+self.travel
            self.until = now+self.duration
        elif self.phase == "return":
            progress = chase_progress(.31+1.38*(1-(self.until-now)/(self.duration-.30)))
            pet._move_stride(round(self.pickup+(self.origin-self.pickup)*progress), floor, "run")
            if now >= self.until:
                self.phase = "drop"
                self._force("idle", 2)
                self.until = now+.36
        elif self.phase == "drop" and now >= self.until:
            self.stop()
            if pet.actions["delivered"]() and self.prepare():
                self.toy.deliver(pet.geometry().center(), now)
