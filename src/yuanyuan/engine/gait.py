"""Phase-lock travel clips to actual desktop displacement; no wall-clock leg cycling."""
from bisect import bisect_right
import math
from typing import NamedTuple

from .inbetweens import half_step
from .portrait import glance_pose
from .retrieve import retrieve
from .stance import DROWSY, articulate, key_at, lead_turn, shift_weight


class Segment(NamedTuple):
    name: str
    face: int
    start: float
    end: float
    duration: float

    def position(self, elapsed):
        return self.start + (self.end-self.start)*min(1., max(0., elapsed/self.duration))


# Silk's painted cycles differ from the procedural rig. Start at frame 2
# (grounded forepaw), keep atlas order, shorten the similar walk poses 10/11/0.
# Each knot is (distance into the stride, local x correction) in 484px art.
# Interpolate the correction so a planted paw drifts less without jerking
# the whole silhouette sideways when a sprite changes.
_CONTACTS = {
    "walk": ((0, 9), (10, .5), (21, -10), (37, -9), (57, -7), (80, -2),
             (105, 5), (124, 9), (136, 10), (143, 7), (150, 6), (157, 7)),
    "run": ((0, -6), (39, 7), (59, 5), (81, 2), (98, 1), (116, -1),
            (137, -2), (158, -3), (177, -4), (195, -5), (214, -6), (235, -7)),
}


class Gait:
    # One complete planted stride in model units, projected by the rig's yaw.
    STRIDE = {"walk": 172 * math.cos(.253), "run": 266 * math.cos(.253)}
    WIDTH = 484

    def __init__(self, machine):
        self.sm = machine
        self.enabled = {"walk", "run", "rise", "settle", "pivot"} <= machine.pixmaps.keys()
        self.silk = self.enabled and machine.pack.path.name == "yuanyuan-silk"
        self.offset_x = 0.
        self._contact_origin = 0.
        self.phase = 0.
        self.clip = ""
        self._halves = {}
        self._half_index = None
        self.route = []
        self.route_time = 0.
        self._drowsy_pose = DROWSY
        self.reset_glance()

    def switch(self, old, new, now, direction):
        previous = self.route[0] if self.transitioning(now) else None
        elapsed = now-self.route_time
        self.route = []
        self.route_time = now
        self.phase = self._contact_origin = 0.
        self.clip = new
        self.reset_glance()
        if not self.enabled or new == "drag" or old == "drag":
            return
        if old == "walk" and new == "play" and "catch" in self.sm.pixmaps:
            self.route.append(Segment("catch", direction, 0, 1, .50))
            return
        if not self.silk:
            if {old, new} == {"dozy", "sleep"}:
                return
            if old == "sleep":
                self.route.append(Segment("settle", 1, 1, 0, .34))
            if old == "walk":
                self.route.append(Segment("rise", direction, 1, 0, .26))
            if new == "walk":
                self.route.append(Segment("rise", direction, 0, 1, .30))
            if new == "sleep":
                self.route.append(Segment("settle", 1, 0, 1, .58))
            return

        # Two axes meet at the same seated drawing. On interruption start
        # from the exact visible stance, not the previous state's endpoint.
        upright = float(old == "walk")
        low = {"dozy": self._drowsy_pose, "sleep": 1.}.get(old, 0.)
        self._drowsy_pose = DROWSY
        face = direction
        if previous and previous.name in ("rise", "pivot", "settle"):
            pos = previous.position(elapsed)
            upright = low = 0.
            if previous.name == "settle":
                low = pos
            else:
                face = previous.face
                upright = 1-pos if previous.name == "pivot" else pos

        def join(name, facing, start, end, seconds):
            if abs(end-start) > 1e-6:
                self.route.append(Segment(name, facing, start, end, seconds*abs(end-start)))

        target = {"dozy": DROWSY, "sleep": 1.}.get(new, 0.)
        if upright and (new != "walk" or face != direction):
            join("rise", face, upright, 0, .30)
            upright = 0.
        join("settle", 1, low, target, .58 if target > low else .39)
        if new == "walk":
            join("rise", direction, upright, 1, .30)

    def reverse(self, now, direction):
        self.route = [Segment("pivot", direction, 0, 1, .21),
                      Segment("pivot", -direction, 1, 0, .21)]
        self.route_time = now
        self.phase = self._contact_origin = 0.

    def transitioning(self, now):
        while self.route and now - self.route_time >= self.route[0].duration:
            self.route_time += self.route.pop(0).duration
        return bool(self.route)

    def advance(self, distance, width, clip):
        if self.silk and clip != self.clip:
            if not distance:
                return
            # A new speed should never start in mid-air. Preserve the public
            # odometer and count the first moving tick at the new stride.
            self._contact_origin = self.phase
        self.clip = clip
        self.phase = (self.phase + abs(distance) * self.WIDTH /
                      (max(width, 1) * self.STRIDE[clip])) % 1

    @property
    def contact_phase(self):
        return (self.phase - self._contact_origin) % 1

    def _travel_index(self, count):
        self._half_index = None
        if not self.silk or count != 12:
            return round(self.phase * count) % count
        knots = _CONTACTS[self.clip]
        stride = self.STRIDE[self.clip]
        x = self.contact_phase * stride
        i = bisect_right(knots, (x, math.inf)) - 1
        start, left = knots[i]
        end, right = knots[i+1] if i+1 < count else (stride, knots[0][1])
        fraction = (x - start) / (end - start)
        self.offset_x = left + (right - left) * fraction
        if self.sm.subtle_motion and .25 <= fraction < .75:
            self._half_index = (2+i) % count
            return self._half_index
        return (2 + i + (fraction >= .5)) % count

    def reset_glance(self):
        self.look = self.pitch = self.ears = 0.

    def glance(self, target, dt, pitch=0.):
        if self.sm.current != "idle" or self.route or "look" not in self.sm.pixmaps:
            self.reset_glance()
            return False

        def follow(current, goal, rate):
            value = current + (goal-current) * (1-math.exp(-dt*rate))
            return goal if abs(value-goal) < .015 else value

        self.look = follow(self.look, target, 12)
        if self.silk and self.sm.subtle_motion:
            self.pitch = follow(self.pitch, pitch, 14)
            self.ears = follow(self.ears, self.look, 9)
            return self.look != target or self.pitch != pitch or self.ears != self.look
        self.pitch = self.ears = 0.
        return self.look != target

    def departure(self, pm, now, carrying, running):
        """Pick a launch drawing without advancing the travel odometer."""
        clip, offset = self.clip, self.offset_x
        elapsed = now-self.route_time
        if not 0 <= elapsed < .14:
            return pm, clip, offset, None
        prefix = "carry_" if carrying else ""
        rise = self.sm.pixmaps.get(prefix+"rise", ())
        if len(rise) != 5:
            return pm, clip, offset, None
        # During a fetch, choose the planted run pose before rounding
        # the first whole pixel. A walking frame here would flash twice.
        if clip == "walk" and running:
            run = self.sm.pixmaps.get(prefix+"run", ())
            if len(run) == 12:
                clip, pm = "run", run[2]
                offset = _CONTACTS[clip][0][1]
        return pm, clip, offset, (rise[-1], elapsed/.14)

    def sample(self, now, direction, carrying=False):
        self.offset_x = 0.

        def poses(name):
            if carrying and "carry_"+name in self.sm.pixmaps:
                return self.sm.pixmaps["carry_"+name]
            return self.sm.pixmaps[name]

        if self.transitioning(now):
            segment = self.route[0]
            name, face = segment.name, segment.face
            frames = poses(name)
            elapsed = now-self.route_time
            if (self.silk and self.sm.subtle_motion and name == "catch"
                    and len(frames) == 4 and len(self.sm.pixmaps["rise"]) == 5):
                return retrieve(self.sm.pixmaps["rise"][-1], frames, elapsed/segment.duration, face)
            if self.silk and name in ("pivot", "rise", "settle") and len(frames) == 5:
                pos = segment.position(elapsed)
                if name == "pivot":
                    pos = 1-pos
                if self.sm.subtle_motion:
                    index, adjustment = key_at(name, pos)
                else:
                    index = min(4, int(pos*5))
                idx = index
                reverse_art = name == "pivot"
                if reverse_art:
                    self.offset_x = -12 + 3*index
                    idx = 4-index
                    # The pivot art is the rise sequence in reverse.
                    if carrying and len(self.sm.pixmaps.get("carry_rise", ())) == 5:
                        frames, idx = self.sm.pixmaps["carry_rise"], index
                        reverse_art = False
                if index == 0:
                    # Keep the canonical frontal drawing even when heading
                    # left. The first lean still follows the intended turn.
                    if self.sm.subtle_motion and face < 0:
                        dx, dy, flank, neck = adjustment
                        adjustment = -dx, dy, -flank, neck
                    face = 1
                pm = frames[idx]
                if self.sm.subtle_motion:
                    pm = articulate(pm, adjustment)
                    pm = shift_weight(pm, frames, name, pos, index, reverse_art)
                    if not carrying:
                        pm = lead_turn(pm, frames, name, pos, reverse_art)
                return pm, face
            idx = max(0, int(elapsed / segment.duration * len(frames)))
            idx = min(len(frames)-1, idx)
            if segment.start > segment.end:
                idx = len(frames) - 1 - idx
            return frames[idx], face
        if carrying and self.sm.current == "idle":
            pm = self.sm.current_pixmap()
            for i, frame in enumerate(self.sm.pixmaps["idle"]):
                if frame.cacheKey() == pm.cacheKey():
                    return poses("idle")[i], 1
            return poses("idle")[0], 1
        if max(abs(self.look), abs(self.pitch), abs(self.ears)) > .04:
            frames = self.sm.pixmaps["look"]
            if self.silk and self.sm.subtle_motion and len(frames) == 4:
                return glance_pose(frames, self.look, self.pitch, self.ears), 1
            return frames[round(abs(self.look)*(len(frames)-1))], 1 if self.look>0 else -1
        if self.sm.current == "walk":
            frames = poses(self.clip or "walk")
            pm = frames[self._travel_index(len(frames))]
            if self._half_index is not None:
                # One cache slot per clip, load and pose. Replace on outfit/size change.
                slot = self.clip, carrying, self._half_index
                key, mid = self._halves.get(slot, (None, None))
                if key != pm.cacheKey():
                    mid = half_step(pm, self.clip, self._half_index)
                    self._halves[slot] = pm.cacheKey(), mid
                pm = mid
            return pm, direction
        pm = self.sm.current_pixmap()
        if self.silk and self.sm.current == "dozy":
            # Capture the last visible key before StateMachine resets its
            # clock. The dozy loop spends some of its time fully asleep.
            self._drowsy_pose = DROWSY if pm.cacheKey() == poses("dozy")[0].cacheKey() else 1.
        return pm, 1
