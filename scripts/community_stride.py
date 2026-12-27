"""Align community RC2's contact cadence with the projected Blender stride."""
from pathlib import Path

def apply(root):
    root=Path(root)
    assert (root/'scripts/check_community.py').is_file()
    eng=root/'src/yuanyuan/engine'
    gait=eng/'gait.py'
    code=gait.read_text(encoding='utf-8')
    a=code.index('# Silk')
    b=code.index('    WIDTH = 484',a)
    code=code[:a]+'''# Orthographic RC2 atlas: 484 pixels / 3.94 units at 1.32 radians.
# One stride travels 2/3 units. Running increases the reach by 45%.
_WALK = 484 / 3.94 * (2/3) * math.sin(1.32)
_STRIDE = {"walk": _WALK, "run": _WALK * 1.45}
# Frames 2–4 carry the near paw. Spread the projection correction over
# the other nine intervals to avoid a discontinuity at wraparound.
_CONTACTS = {
    clip: tuple((i*_STRIDE[clip]/12, offset) for i,offset in enumerate(offsets))
    for clip, offsets in (
        ("walk", (0, .4, -.2, -.2, -.2, -.2, 0, 0, 0, 0, 0, 0)),
        ("run", (6, 0, -5.7, -5, -4, -3, -1, 0, 1, 2, 3, 5)),
    )
}


class Gait:
    STRIDE = _STRIDE
'''+code[b:]
    gait.write_text(code,encoding='utf-8')
    half=eng/'inbetweens.py'
    code=half.read_text(encoding='utf-8')
    for old,new in (('(0, -5, -1, 0)','(0, -5, -5, 0)'),('(4, -6, 0, 0)','(4, -6, -4, 0)'),
                    ('(-3, -6, -26, 0)','(-3, -6, -3, 0)'),('(7, -7, -9, 0)','(7, -7, -3, 0)')):
        assert old in code
        code=code.replace(old,new)
    half.write_text(code,encoding='utf-8')
    test=root/'scripts/check_gait.py'
    code=test.read_text(encoding='utf-8')
    for old,new in (('for clip, distances in (("walk", (0, 10, 21)), ("run", (0, 39, 59))):',
        '''for clip in ("walk","run"):
        distances = [i*Gait.STRIDE[clip]/12 for i in range(3)]'''),
        ('for clip, distances in (("walk", (0, 5, 10, 15.5, 21)), ("run", (0, 19.5, 39, 49, 59))):',
        '''for clip in ("walk","run"):
        distances = [i*Gait.STRIDE[clip]/24 for i in range(5)]'''),
        ('range(224, 400)','range(245, 400)'),('pixelColor(x, 364)','pixelColor(x, 337)')):
        assert old in code
        code=code.replace(old,new)
    test.write_text(code,encoding='utf-8')

if __name__=='__main__':
    import sys
    apply(sys.argv[1])
