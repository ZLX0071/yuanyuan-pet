"""Phase-lock travel clips to actual desktop displacement; no wall-clock leg cycling."""
from bisect import bisect_right
import math

from .inbetweens import half_step


# Silk's painted cycles differ from the procedural rig. Start at frame 2
# (grounded forepaw), keep atlas order, shorten the similar walk poses 10/11/0.
# Each knot is (distance into the stride, local x correction) in 484px art.
# Interpolate the correction so a planted paw drifts less without jerking
# the whole silhouette sideways when a sprite changes.
_CONTACTS = {
    "walk": ((0, 1), (10, -4), (21, -10), (37, -9), (57, -7), (80, -2),
             (105, 5), (124, 9), (136, 10), (143, 7), (150, 4), (157, 2)),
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
        self.look = 0.

    def switch(self, old, new, now, direction):
        self.route = []
        self.phase = self._contact_origin = 0.
        self.clip = new
        self.look = 0.
        if not self.enabled or new == "drag" or old == "drag":
            return
        if {old, new} == {"dozy", "sleep"}:
            return
        if old == "sleep":
            self.route.append(("settle", True, 1, .34))
        if old == "walk" and new == "play" and "catch" in self.sm.pixmaps:
            self.route.append(("catch", False, direction, .50))
        elif old == "walk":
            self.route.append(("rise", True, direction, .26))
        if new == "walk":
            self.route.append(("rise", False, direction, .30))
        if new == "sleep":
            self.route.append(("settle", False, 1, .58))
        self.route_time = now

    def reverse(self, now, direction):
        self.route = [("pivot", False, direction, .21), ("pivot", True, -direction, .21)]
        self.route_time = now
        self.phase = self._contact_origin = 0.

    def transitioning(self, now):
        while self.route and now - self.route_time >= self.route[0][3]:
            self.route_time += self.route.pop(0)[3]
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

    def glance(self, target, dt):
        if self.sm.current != "idle" or self.route or "look" not in self.sm.pixmaps:
            self.look = 0.
            return False
        self.look += (target-self.look) * (1-math.exp(-dt*12))
        if abs(self.look-target) < .015:
            self.look = target
        return abs(target-self.look) > .015

    def sample(self, now, direction, carrying=False):
        self.offset_x = 0.

        def poses(name):
            if carrying and "carry_"+name in self.sm.pixmaps:
                return self.sm.pixmaps["carry_"+name]
            return self.sm.pixmaps[name]

        if self.transitioning(now):
            name, reverse, face, duration = self.route[0]
            frames = poses(name)
            idx = max(0, int((now - self.route_time) / duration * len(frames)))
            idx = min(len(frames)-1, idx)
            if reverse:
                idx = len(frames) - 1 - idx
            if self.silk and name == "pivot" and len(frames) == 5:
                # Nose centre in the frontal pose is x=254. Keep this pose
                # identical across the mirror seam, including clothes.
                self.offset_x = (0, -3, -6, -9, -12)[idx]
                if idx == 4:
                    face = 1
                # Silk pivot and rise contain the same art in reverse.
                # Only rise has a ball overlay in the wardrobe cache.
                carried = self.sm.pixmaps.get("carry_rise")
                if carrying and carried and len(carried) == 5:
                    return carried[4-idx], face
            return frames[idx], face
        if carrying and self.sm.current == "idle":
            pm = self.sm.current_pixmap()
            for i, frame in enumerate(self.sm.pixmaps["idle"]):
                if frame.cacheKey() == pm.cacheKey():
                    return poses("idle")[i], 1
            return poses("idle")[0], 1
        if abs(self.look) > .04:
            frames = self.sm.pixmaps["look"]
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
        return self.sm.current_pixmap(), 1
