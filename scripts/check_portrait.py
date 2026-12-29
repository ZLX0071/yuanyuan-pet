"""Offscreen checks on the actual silk poses and composited wardrobe frames."""
import os
from pathlib import Path
import sys
from time import perf_counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication

from yuanyuan.engine.outfit import Outfit, decorate
from yuanyuan.engine.portrait import _expression, paint_portrait

app = QApplication([])
sprites = ROOT / "pets/yuanyuan-silk/sprites"
# Independent image probes, measured on each atlas.
if EDITION.community:
    chest_x, chest_y = range(210, 281, 7), range(215, 291, 5)
    cheek, nose_bounds = (192, 169), (116, 233, 271, 65)
else:
    chest_x, chest_y = range(198, 299, 10), range(222, 317, 6)
    cheek, nose_bounds = (201, 146), (124, 231, 274, 90)
fmt = QImage.Format.Format_ARGB32_Premultiplied


def render(pm, state, index, t, mirror=False, expected=True, stroke=0., expression="",
           style="", strength=0.):
    frame = QImage(pm.size(), fmt)
    frame.fill(0)
    frame.setColorSpace(pm.toImage().colorSpace())
    frame.setDevicePixelRatio(pm.devicePixelRatio())
    p = QPainter(frame)
    size = pm.deviceIndependentSize()
    p.translate(size.width()/2, size.height())
    if mirror:
        p.scale(-1, 1)
    transform = p.transform()
    try:
        result = paint_portrait(p, pm, state, index, t, stroke=stroke, expression=expression,
                                style=style, strength=strength)
        assert result is expected, (state, index, t)
        assert p.transform() == transform
    finally:
        p.end()
    return frame


def check(pm, state, index):
    key = pm.cacheKey()
    original = pm.toImage().convertToFormat(fmt)
    w, h = pm.width(), pm.height()
    feet = (0, round(.86*h), w, h-round(.86*h))
    a = render(pm, state, index, 0.)
    b = render(pm, state, index, 2.)
    assert a != b and pm.cacheKey() == key
    assert render(pm, state, index, 0.) == a
    left, right = (render(pm, state, index, 1.0, stroke=d) for d in (-1, 1))
    assert (left == right) == (state == "sleep")
    moods = [render(pm, state, index, 0., expression=e) for e in ("quiet", "joy", "curious")]

    def compare(variants, baseline, label):
        if state == "sleep":
            assert variants == [baseline]*len(variants)
            return
        for x, y, rw, rh in ((176, 90, 138, 87), (115, 139, 65, 71), (204, 249, 76, 39)):
            region = tuple(round(v*w/484) for v in (x, y, rw, rh))
            crops = [frame.copy(*region) for frame in (baseline, *variants)]
            assert all(v not in crops[:i] for i, v in enumerate(crops)), (state, index, label, w, x)

    compare(moods, a, "expression")
    styled = []
    for mood in ("", "quiet", "joy", "curious"):
        variants = [render(pm, state, index, .55, expression=mood, style=style, strength=1.)
                    for style in ("pet", "play_ball", "shake")]
        compare(variants, render(pm, state, index, .55, expression=mood), mood)
        styled.extend(variants)
    assert render(pm, state, index, 0.) == a and pm.cacheKey() == key
    assert original == pm.toImage().convertToFormat(fmt)
    for frame in (a, b, left, right, *moods, *styled):
        assert frame.copy(*feet) == original.copy(*feet), (state, index, w)
        for x in chest_x:
            for y in chest_y:
                assert frame.pixelColor(round(x*w/484), round(y*h/380)).alpha() == 255, (
                    state, index, w, x, y)
        assert all(frame.pixel(x, y) == 0 for x in (0, w-1) for y in range(h))
        assert all(frame.pixel(x, y) == 0 for y in (0, h-1) for x in range(w))


for state, count in (("idle", 8), ("pet", 7), ("sleep", 1)):
    for index in range(count):
        raw = QPixmap(str(sprites / state / f"{index:02}.png"))
        assert not raw.isNull()
        for outfit in (Outfit(), Outfit("cap", "scarf", body="sailor")):
            source = decorate(raw, state, index, outfit)
            check(source, state, index)
            for dpr in (1, 2):
                pm = source.scaled(136*dpr, 106*dpr, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
                check(pm, state, index)
    print(f"✓ {state} × {count} 原画和穿戴、原尺寸及 1×/2×、固定足爪、透明边缘和内层覆盖")

raw = QPixmap(str(sprites / "idle/00.png"))
print("✓ 三种表情的脸、垂耳、肩胸各异，取消立即复位，睡姿保持原样")
assert render(raw, "idle", 0, 1., expression="unknown") == render(raw, "idle", 0, 1.)
for mood in ("quiet", "joy", "curious"):
    face = render(raw, "idle", 0, 1., stroke=-.7, expression=mood)
    assert face.mirrored(True, False) == render(raw, "idle", 0, 1., True, stroke=-.7, expression=mood)
    for index in (0, 2):
        image = QPixmap(str(sprites / f"idle/{index:02}.png")).toImage().convertToFormat(fmt)
        original = image.copy()
        _expression(image, "idle", index, .5, 0., mood)
        eyes = (196, 104, 40, 28)
        assert (image.copy(*eyes) == original.copy(*eyes)) == (index == 2)
for style in ("pet", "play_ball", "shake"):
    for strength in (0., -1., float("nan"), float("inf")):
        assert render(raw, "idle", 0, 1., style=style, strength=strength) == render(raw, "idle", 0, 1.)
    full = render(raw, "idle", 0, 1., style=style, strength=1.)
    assert full == render(raw, "idle", 0, 1., style=style, strength=2.)
    assert full != render(raw, "idle", 0, 1., style=style, strength=.5)
    assert full.mirrored(True, False) == render(raw, "idle", 0, 1., True, style=style, strength=1.)
    closed = QPixmap(str(sprites / "idle/02.png")).toImage().convertToFormat(fmt)
    before = closed.copy(201, 124, 20, 9)
    _expression(closed, "idle", 2, .5, 0., "", style, 1.)
    assert closed.copy(201, 124, 20, 9) == before
assert render(raw, "idle", 0, 1., style="other", strength=1.) == render(raw, "idle", 0, 1.)
print("✓ 三种偏好与日常、安静、好奇、开心叠加，强度限幅、闭眼、睡眠、镜像和未知偏好回退")

# The highest hat must stay on the canvas, including between key poses.
hat = decorate(QPixmap(str(sprites / "pet/03.png")), "pet", 3, Outfit("cap"))
hat = hat.scaledToWidth(135, Qt.TransformationMode.SmoothTransformation)
for tick in range(27):
    for stroke in (-1., 0., 1.):
        for style in ("", "pet", "play_ball", "shake"):
            frame = render(hat, "pet", 3, tick/4, stroke=stroke, expression="joy",
                           style=style, strength=1.)
            assert all(frame.pixel(x, 0) == 0 for x in range(frame.width())), (tick, stroke, style)
print("✓ 闭眼不补光，睁眼形态变化，仰头抚摸的帽顶未裁切")


# Track the dark nose independently from the fur, across a complete sway cycle.
def nose(frame, offset=0):
    top, left, right, limit = nose_bounds
    points = [(x, y) for y in range(top, 155) for x in range(left+offset, right+offset)
              if frame.pixelColor(x, y).lightness() < limit]
    return tuple(sum(axis)/len(points) for axis in zip(*points))


# A nuzzle follows the hand, including on the idle frame at gesture end.
left, neutral, right = [render(raw, "idle", 0, 1., stroke=d) for d in (-1, 0, 1)]
assert nose(left, -7)[0] + 5 < nose(neutral)[0] < nose(right, 7)[0] - 5
assert left.copy(204, 249, 76, 39) != right.copy(204, 249, 76, 39)
assert left == render(raw, "idle", 0, 1., stroke=-5.)
assert neutral == render(raw, "idle", 0, 1., stroke=float("nan"))
assert right.mirrored(True, False) == render(raw, "idle", 0, 1., mirror=True, stroke=1.)
# The same closed-eye drawing is reused in both timelines. Only the cheeks warm up.
closed = QPixmap(str(sprites / "pet/02.png"))
idle = render(closed, "idle", 2, 0.)
pet = render(closed, "pet", 2, 0.)
assert idle.copy(201, 124, 20, 9) == pet.copy(201, 124, 20, 9)
assert pet.pixelColor(*cheek).green() < idle.pixelColor(*cheek).green() - 10
print("✓ 抚摸方向、肩部联动、越界与异常力度、镜像、眯眼和脸颊暖色")

centres = [nose(render(raw, "idle", 0, i/30)) for i in range(202)]
for axis in zip(*centres):
    assert 2 < max(axis)-min(axis) < 4
    assert max(abs(a-b) for a, b in zip(axis, axis[1:])) < .5
for state, region in (("idle", (204, 249, 76, 39)), ("sleep", (96, 185, 76, 49))):
    pose = QPixmap(str(sprites / state / "00.png"))
    assert render(pose, state, 0, 0.).copy(*region) != render(pose, state, 0, 2.).copy(*region)
print("✓ 鼻尖 202 帧连续性、坐姿胸口与睡姿背部呼吸")
for state, index in (("walk", 0), ("idle", -1), ("sleep", 1)):
    assert render(raw, state, index, 0., expected=False).pixel(241, 140) == 0
assert render(raw, "idle", 0, 1., mirror=True) == render(raw, "idle", 0, 1.).mirrored(True, False)
print("✓ 镜像、无效帧与非适用状态回退")
for dpr in (1, 2):
    pm = raw.scaledToWidth(135*dpr, Qt.TransformationMode.SmoothTransformation)
    pm.setDevicePixelRatio(dpr)
    start = perf_counter()
    for i in range(150):
        render(pm, "idle", 0, i/30)
    print(f"✓ {dpr}× {pm.width()} px 150 帧平均 {(perf_counter()-start)*1000/150:.3f} ms/帧")
