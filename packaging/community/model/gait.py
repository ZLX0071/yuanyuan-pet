"""Looping walk for a short-legged pup. Seconds, scene units, radians.

Z up, forward = -Y. Apply body roll about Y and pitch about X.
Feet are absolute targets in the in-place coordinate frame. For a travelling
shot translate the whole rig by (0, -SPEED*t, 0), including the IK targets.
"""
from math import cos, sin, tau, pi

PERIOD = 2.0
CADENCE = 3 / PERIOD     # full strides per second
SPEED = 1.0
STANCE = 0.60
# Rear left leads front left, followed by rear right and front right.
LANDINGS = (.21, .71, 0., .50)


def _foot(index, cycle):
    phase = (cycle - LANDINGS[index]) % 1.
    fore = index < 2
    side = -1 if index % 2 == 0 else 1
    reach = SPEED / CADENCE
    y = (-.50 if fore else .725) + reach * (phase - .5 * STANCE)
    x, z = .32, .135
    if phase > STANCE:
        u = (phase - STANCE) / (1 - STANCE)
        # Minimum-jerk recovery, matched to the velocity of the moving
        # ground at both ends. Do not ease the planted part of the step.
        y -= reach * u**3 * (10 - 15*u + 6*u*u)
        arch = sin(pi*u)**3
        z += (.122 if fore else .103) * arch * (1 + .22*cos(pi*u))
        x += (.018 if fore else .012) * arch
    return (side*x, y, z)


def pose(t):
    t = t % PERIOD
    cycle = t * CADENCE
    stride, loop = tau*cycle, tau*t/PERIOD
    # The forequarters yield just after impact, with the hips out of phase.
    beat = 2*stride - 2*tau*(LANDINGS[0] + .067)
    z = -.017*cos(beat) + .003*sin(loop)
    pitch = .018*cos(beat + .24)
    roll = .032*cos(stride - tau*.48)
    # A small glance, with a counter-roll to keep the eyes level.
    glance = (.5 - .5*cos(loop))**3
    head = (
        .006*sin(beat-.5),
        -.45*pitch + .013*cos(beat-.64) - .043*glance,
        -.56*roll + .058*glance,
        .019*sin(stride - .87) + .114*glance,
    )
    # Ears settle slightly after each compression. Modulated wag.
    ears = .084 + .051*sin(beat - .62) + .027*glance
    tail = (.39 + .105*glance)*sin(4*loop - .38) - .07*sin(stride)
    # Faster blink on the downstroke; apex falls on a frame at 12/24 fps.
    dt = t - 1.5
    blink = cos(.5*pi*dt/(.076 if dt < 0 else .113))**2 if -.076 < dt < .113 else 0.
    return dict(body=(z, pitch, roll), head=head, tail=tail, ears=ears,
                blink=blink, feet=[_foot(i, cycle) for i in range(4)])
