"""Calibration for the cream curl atlas."""
import math

# Silk's painted cycles differ from the procedural rig. Start at frame 2
# (grounded forepaw), keep atlas order, shorten the similar walk poses 10/11/0.
# Each knot is (distance into the stride, local x correction) in 484px art.
# Interpolate the correction so a planted paw drifts less without jerking
# the whole silhouette sideways when a sprite changes.
CONTACTS = {
    "walk": ((0, 9), (10, .5), (21, -10), (37, -9), (57, -7), (80, -2),
             (105, 5), (124, 9), (136, 10), (143, 7), (150, 6), (157, 7)),
    "run": ((0, -6), (39, 7), (59, 5), (81, 2), (98, 1), (116, -1),
            (137, -2), (158, -3), (177, -4), (195, -5), (214, -6), (235, -7)),
}


STRIDE = {"walk": 172 * math.cos(.253), "run": 266 * math.cos(.253)}

# Lip centre, muzzle tilt in degrees and horizontal offset towards the snout.
# The last few idle frames tilt the whole head, including the grip.
_IDLE = (
    (255, 170, -4, 0), (258, 169, -5, 0), (257, 170, -4, 0),
    (254, 172, -1, 0), (262, 171, -12, 0), (275, 166, -25, 0),
    (258, 170, -4, 0), (264, 171, 7, 0),
)
GRIPS = {
    "idle": _IDLE,
    "rise": (_IDLE[0], (288, 168, -6, 2), (307, 176, -16, 4),
             (380, 179, 0, 10), (403, 184, 0, 10)),
    "walk": ((410, 192, 0, 10),) * 12,
    "run": (
        (426, 191, 0, 10), (423, 212, 0, 10), (419, 217, 0, 10),
        (415, 218, 0, 10), (420, 227, 0, 10), (416, 214, 0, 10),
        (412, 208, 0, 10), (413, 199, 0, 10), (417, 190, 0, 10),
        (418, 189, 0, 10), (418, 183, 0, 10), (420, 177, 0, 10),
    ),
}

CHEEK = ((201, 146), (296, 137))
RAISED_MEALS = (0,)
LABEL = "奶油卷毛"
