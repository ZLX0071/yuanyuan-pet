"""One atlas per process. Switching pets relaunches the application."""
from ..profile import EDITION
from . import almond_rig, cream_rig

active = almond_rig if EDITION.community else cream_rig


def select(*, almond: bool):
    global active
    active = almond_rig if almond else cream_rig
