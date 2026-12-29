"""Calibration for the 484 × 380 Blender atlas."""
import math

# Orthographic RC2 atlas: 484 pixels / 3.94 units at 1.32 radians.
# One stride travels 2/3 units. Running increases the reach by 45%.
_WALK = 484 / 3.94 * (2/3) * math.sin(1.32)
STRIDE = {"walk": _WALK, "run": _WALK * 1.45}
# Frames 2–4 carry the near paw. Spread the projection correction over
# the other nine intervals to avoid a discontinuity at wraparound.
CONTACTS = {
    clip: tuple((i*STRIDE[clip]/12, offset) for i,offset in enumerate(offsets))
    for clip, offsets in (
        ("walk", (0, .4, -.2, -.2, -.2, -.2, 0, 0, 0, 0, 0, 0)),
        ("run", (6, 0, -5.7, -5, -4, -3, -1, 0, 1, 2, 3, 5)),
    )
}

_IDLE = tuple((x,y,0,0) for x,y in (
    (252,161),(252,159),(252,164),(252,165),(249,162),(255,158),(252,166),(251,154)))
GRIPS = {
    "idle": _IDLE,
    "rise": (_IDLE[0], (288,161,0,0), (342,159,0,0),
             (395,210,0,10), (410,206,0,10)),
    "walk": tuple((411,y,0,10) for y in (205,211,213,210,203,201,204,210,212,207,200,197)),
    "run": tuple((407,y,0,10) for y in (249,254,253,247,237,226,222,222,225,228,233,239)),
}

CHEEK = ((192, 169), (289, 145))
RAISED_MEALS = ()
LABEL = "杏仁柯基"
