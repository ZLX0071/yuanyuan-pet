"""Apply RC2-only 3D pose anchors to a generated community source tree."""
from pathlib import Path

def apply(root):
    eng=Path(root)/'src/yuanyuan/engine'
    outfit=eng/'outfit.py'
    carry=eng/'carry.py'
    assert (Path(root)/'scripts/check_community.py').is_file()
    code=outfit.read_text(encoding='utf-8')
    old='    result = pm.copy()'
    assert code.count(old)==1
    code=code.replace(old,'''    # The RC2 mesh has a longer muzzle and lower cheek than the silk drawings.
    if side:
        v = (88,90,90,88,85,82,80,80,81,82,84,86)[index] if state=="run" else 80
        u = 95
    if state == 'sleep' or (state,index) in (('dozy',1), ('settle',4)):
        x,y=99,51
    result = pm.copy()''')
    code=code.replace('        garment(p, outfit.body,', """        if state == 'sleep' or (state,index) in (('dozy',1), ('settle',4)):
            p.translate(17,3)
            p.scale(.9,.94)
        garment(p, outfit.body,""")
    outfit.write_text(code,encoding='utf-8')
    code=carry.read_text(encoding='utf-8')
    start=code.index('_IDLE =')
    end=code.index('def carry_frame')
    code=code[:start]+'''_IDLE = tuple((x,y,0,0) for x,y in (
    (252,161),(252,159),(252,164),(252,165),(249,162),(255,158),(252,166),(251,154)))
_GRIPS = {
    "idle": _IDLE,
    "rise": (_IDLE[0], (288,161,0,0), (342,159,0,0),
             (395,210,0,10), (410,206,0,10)),
    "walk": tuple((411,y,0,10) for y in (205,211,213,210,203,201,204,210,212,207,200,197)),
    "run": tuple((407,y,0,10) for y in (249,254,253,247,237,226,222,222,225,228,233,239)),
}


'''+code[end:]
    code=code.replace('        p.rotate(tilt)','        p.rotate(tilt)\n        p.scale(.55,.55)')
    carry.write_text(code,encoding='utf-8')
