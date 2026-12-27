"""Phase-lock travel clips to actual desktop displacement; no wall-clock leg cycling."""
import math


class Gait:
    # One complete planted stride in model units, projected by the rig's yaw.
    STRIDE = {"walk": 172 * math.cos(.253), "run": 266 * math.cos(.253)}
    WIDTH = 484

    def __init__(self, machine):
        self.sm = machine
        self.enabled = {"walk", "run", "rise", "settle", "pivot"} <= machine.pixmaps.keys()
        self.phase = 0.
        self.clip = ""
        self.route = []
        self.route_time = 0.
        self.look = 0.

    def switch(self, old, new, now, direction):
        self.route = []
        self.phase = 0.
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
        self.phase = 0.

    def transitioning(self, now):
        while self.route and now - self.route_time >= self.route[0][3]:
            self.route_time += self.route.pop(0)[3]
        return bool(self.route)

    def advance(self, distance, width, clip):
        self.clip = clip
        self.phase = (self.phase + abs(distance) * self.WIDTH /
                      (max(width, 1) * self.STRIDE[clip])) % 1

    def glance(self, target, dt):
        if self.sm.current != "idle" or self.route or "look" not in self.sm.pixmaps:
            self.look = 0.
            return False
        self.look += (target-self.look) * (1-math.exp(-dt*12))
        if abs(self.look-target) < .015:
            self.look = target
        return abs(target-self.look) > .015

    def sample(self, now, direction, carrying=False):
        def poses(name):
            if carrying and "carry_"+name in self.sm.pixmaps:
                return self.sm.pixmaps["carry_"+name]
            return self.sm.pixmaps[name]

        if self.transitioning(now):
            name, reverse, face, duration = self.route[0]
            frames = poses(name)
            idx = max(0, int((now - self.route_time) / duration * len(frames)))
            idx = min(len(frames)-1, idx)
            return frames[-1-idx if reverse else idx], face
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
            return frames[round(self.phase*len(frames)) % len(frames)], direction
        return self.sm.current_pixmap(), 1
