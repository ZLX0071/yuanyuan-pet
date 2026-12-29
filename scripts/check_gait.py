"""Validate the actual desktop clips, stride quantization, pointer response and route interruption."""
import math
import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from yuanyuan.profile import EDITION
from PyQt6.QtCore import Qt,QPoint
from PyQt6.QtGui import QPixmap,QImage,QPainter
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.engine.gait import Gait
from yuanyuan.engine.carry import carry_frame
from yuanyuan.engine.body_motion import chase_transfer, paint_body
from yuanyuan.engine.animator import StateMachine
from yuanyuan.content.pack_loader import load_pack

app=QApplication([])
silk='--legacy' not in sys.argv
count=12 if silk else 32
pack=load_pack(ROOT/'pets'/('yuanyuan-silk' if silk else 'yuanyuan-3d'))
assert pack.scale==.28 and not pack.warnings
frames={}
for name,st in pack.states.items():
    frames[name]=[]
    for path in st.frame_paths:
        a=QImage(str(path))
        assert (a.width(),a.height())==(484,380) and a.hasAlphaChannel()
        assert not any(a.pixelColor(x,y).alpha() for x in range(484) for y in (0,379)),path
        assert not any(a.pixelColor(x,y).alpha() for y in range(380) for x in (0,483)),path
        frames[name].append(QPixmap.fromImage(a.scaledToWidth(115,Qt.TransformationMode.SmoothTransformation)))
    if name in ('walk','run'):
        assert len(set(f.read_bytes() for f in st.frame_paths))==count
print(f'✓ 透明通道、画布、无边缘截断、慢走与小跑各 {count} 帧不重复')
if silk:
    assert len(pack.states)==18
    with patch("time.monotonic",return_value=0):
        player=StateMachine(pack,frames)
    for t,i in [(0,0),(2.45,1),(2.5,2),(2.68,0),(5.75,5)]:
        with patch("time.monotonic",return_value=t):
            assert player.current_pixmap().cacheKey()==frames["idle"][i].cacheKey()
    print("✓ 摸头、眨眼和歪头使用独立关键帧与停留时间")
now=300.
with patch('time.monotonic',lambda:now):
    sm=StateMachine(pack,frames)
    pet=PetWindow(pack,sm)
    pet.place_on(app.primaryScreen())
    pet.show()
    pet._physics.mode='rest'
    pet.move(280,800-pet.height())
    def step(count):
        global now
        for _ in range(count):
            now+=1/30
            sm._tick()
            pet._tick()
    pet.take_walk()
    origin=pet.x()
    step(7)
    assert pet.x()==origin and pet.gait.route
    step(44)
    assert pet.x()>origin+42
    phase=pet.gait.phase
    assert abs(phase-((pet.x()-origin)*484/pet.width()/pet.gait.STRIDE['walk'])%1)<.00001
    assert pet.gait.sample(now,1)[0].cacheKey()==pet.gait.sample(now+1,1)[0].cacheKey()
    pet.move(800-pet.width(),pet.y())
    step(2)
    assert pet._walk_dir==-1 and pet.gait.route[0][0]=='pivot'
    if silk:
        # Compare the complete rendered window across the mirror seam.
        with patch("time.monotonic", return_value=pet.gait.route_time+.209):
            before = pet.grab().toImage()
        with patch("time.monotonic", return_value=pet.gait.route_time+.211):
            after = pet.grab().toImage()
        assert not before.isNull() and before == after
    step(22)
    assert pet.x()<800-pet.width()
    pet.sm.force("idle")
    step(10)
    pet._look_target=.9
    pet._look_until=now+1
    step(8)
    assert pet.gait.look>.7
    step(47)
    assert pet.gait.look==0
    if silk:
        QTest.mouseMove(pet, QPoint(89, 15))
        step(2)
        assert 0 < pet.gait.ears < pet.gait.look and pet.gait.pitch < 0
        QTest.mouseMove(pet, QPoint(87, 70))
        step(4)
        assert pet.gait.pitch > 0
        pet.hide()
        assert pet.gait.look == pet.gait.ears == pet.gait.pitch == pet._look_until == 0
        pet.show()
    pet.play_fetch()
    step(21)
    assert pet.gait.clip=='run' and pet.ball.isVisible()
    step(35)
    assert sm.current=='play' and pet.gait.route[0][0]=='catch'
    step(17)
    assert not pet.gait.route
    pet.return_home()
    step(16)
    assert pet._home_x is not None
    QTest.mousePress(pet,Qt.MouseButton.LeftButton,pos=QPoint(42,34))
    QTest.mouseMove(pet,QPoint(29,15))
    assert sm.current=='drag' and pet._home_x is None and not pet.gait.route
    QTest.mouseRelease(pet,Qt.MouseButton.LeftButton,pos=QPoint(38,20))
    step(32)
    assert sm.current=='idle'
    pet.return_home()
    step(200)
    assert sm.current=='sleep' and not pet.gait.route
    QTest.mouseClick(pet,Qt.MouseButton.LeftButton,pos=QPoint(40,66))
    assert sm.current=='idle' and pet.gait.route[0][0]=='settle'
    step(16)
    QTest.mouseDClick(pet,Qt.MouseButton.LeftButton,pos=QPoint(48,40))
    assert sm.current=='walk'
    if silk:
        step(18)
        old_direction = pet._walk_dir
        pet.move(600 if old_direction > 0 else 80, pet.y())
        origin = pet.pos()
        QTest.mouseDClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(48, 40))
        assert pet._walk_dir == -old_direction and pet.gait.route[0].name == "pivot"
        step(10)
        assert pet.pos() == origin
        step(15)
        assert (pet.x()-origin.x())*old_direction < 0
    print('✓ 起步、累计距离、原地停步、调头、跟随目光、追球衔接、拖动打断、跑回窝、唤醒与双击')
# Check actual sampled frames separately from the distance counter below.
if silk:
    gait = Gait(sm)
    keys = {name: [pm.cacheKey() for pm in frames[name]] for name in ("walk", "run", "pivot")}

    def pose(t, face=1, carrying=False):
        pm, direction = gait.sample(t, face, carrying)
        return pm.cacheKey(), direction, gait.offset_x

    from yuanyuan.engine.inbetweens import half_step

    crossing = "yuanyuan.engine.almond_steps" if EDITION.community else "yuanyuan.engine.inbetweens"

    # Compare each crossing with the same half step without depth mattes.
    # The ball and clothing above the joint must be identical. A distinct
    # silhouette must remain at desktop size as well as at atlas resolution.
    for clip, indices in (("walk", (2, 3, 6, 7)), ("run", (3, 5))):
        for i in indices:
            original = QPixmap(str(pack.states[clip].frame_paths[i]))
            for art in (frames[clip][i], carry_frame(original, clip, i)):
                with patch(crossing + ".separate", lambda img, *_: img):
                    flat = half_step(art, clip, i).toImage()
                depth = half_step(art, clip, i).toImage()
                w, h = depth.width(), depth.height()
                top = int(245*h/380)
                assert depth.copy(0, 0, w, top) == flat.copy(0, 0, w, top)
                assert depth.createAlphaMask() != flat.createAlphaMask(), (clip, i, w)
                # Smooth downsampling retains faint fringe on the last row.
                assert depth.copy(0, h-1, w, 1) == flat.copy(0, h-1, w, 1)
                assert max(depth.pixelColor(x, h-1).alpha() for x in range(w)) < 16
                if clip == "walk" and i in (2, 3):
                    fore = (int(220*w/484), top, w//2, h-top)
                    assert depth.copy(*fore) == flat.copy(*fore)
    print("✓ 六个交叉姿势独立轮廓、前掌承重、叼球与上身保护")

    from yuanyuan.engine.outfit import Outfit, decorate
    from yuanyuan.engine.stance import key_at

    # The jaws open over the ball, lift it and settle facing forward.
    # At impact the highest hat must fit and the supporting feet stay put.
    from yuanyuan.engine.retrieve import bow
    for outfit in (Outfit(), Outfit("bow", "bell", "berry", "sailor", "lake"), Outfit("cap", "tie", "pine", "knit", "berry")):
        def dress(name):
            return [decorate(QPixmap(str(path)), name, i, outfit)
                    for i, path in enumerate(pack.states[name].frame_paths)]
        rising, catching = dress("rise"), dress("catch")
        with patch.dict(sm.pixmaps, rise=rising, catch=catching):
            for direction in (-1, 1):
                rig = Gait(sm)
                rig.switch("walk", "play", 0., direction)
                seen = set()
                for tick in range(30):
                    pm, face = rig.sample(tick/60, direction)
                    img = pm.toImage()
                    if tick < 12:
                        assert face == direction
                        a = img.copy(0, 347, 336, 33)
                        b = rising[-1].toImage().copy(0, 347, 336, 33)
                        assert a.constBits().asstring(a.sizeInBytes()) == b.constBits().asstring(b.sizeInBytes()), (tick, outfit)
                    assert not any(img.pixelColor(483, y).alpha() for y in range(380))
                    assert not any(img.pixelColor(x, 379).alpha() for x in range(484))
                    seen.add(hash(img.constBits().asstring(img.sizeInBytes())))
                assert face == 1 and img == catching[3].toImage() and len(seen) >= 27
                with patch.object(sm, "subtle_motion", False):
                    assert rig.sample(.01, direction)[0].cacheKey() == catching[0].cacheKey()
                rig.switch("play", "drag", .12, direction)
                assert not rig.route
        assert bow(rising[-1], rising[-1], 0.) is rising[-1]
    print("✓ 接球双向制动、低头、抬起、收步、原帧回退和拖动取消")

    # Verify continuous bends against the actual decorated, high-DPI atlas.
    # Every contact strip must remain identical to the selected drawing.
    garments = Outfit("bow", "bell", "berry", "sailor", "lake")
    # A leftward glance must not mirror the knot, collar or chest emblem.
    def outfit_frames(name):
        return [decorate(QPixmap(str(path)), name, i, garments)
                for i, path in enumerate(pack.states[name].frame_paths)]

    dressed_moves = {name: outfit_frames(name) for name in ("look", "rise", "walk", "run")}
    # Reversed playback uses the same art. Its shirt and ribbon must match,
    # too, even on the first three-quarter pose.
    for i, pivot in enumerate(outfit_frames("pivot")):
        assert pivot.toImage() == dressed_moves["rise"][4-i].toImage()
    with patch.dict(sm.pixmaps, dressed_moves):
        rig = Gait(sm)
        centre = dressed_moves["look"][0].toImage()
        for amount in (-1., -.6, -.24, .24, .6, 1.):
            rig.look = amount
            gaze, face = rig.sample(1, -1)
            view = gaze.toImage()
            assert face == 1 and view != centre
            assert view.copy(0, 0, 484, 90) == centre.copy(0, 0, 484, 90)
            assert view.copy(0, 196, 484, 184) == centre.copy(0, 196, 484, 184)

        rig.reset_glance()
        views = []
        for pitch in (-1., 1.):
            with patch.object(sm, "current", "idle"):
                rig.glance(0., 1., pitch)
                view = rig.sample(1., 1)[0].toImage()
            assert view.copy(0, 0, 484, 90) == centre.copy(0, 0, 484, 90)
            assert view.copy(0, 196, 484, 184) == centre.copy(0, 196, 484, 184)
            views.append(view.copy(210, 110, 90, 55))
        assert views[0] != views[1]
        with patch.object(sm, "subtle_motion", False), patch.object(sm, "current", "idle"):
            rig.glance(0., .03, -1.)
            assert rig.pitch == rig.ears == 0
        print("✓ 反向穿搭一致，窗口内上下追视、耳尖滞后、隐藏及关闭复位")

        assert chase_transfer(0.) == chase_transfer(1.) == chase_transfer(1.7) == 0.
        assert chase_transfer(.43) > .99 and chase_transfer(1.57) < -.99
        pm = dressed_moves["run"][2]
        leans = []
        for transfer in (-1., 0., 1.):
            image = QImage(pm.size(), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            p = QPainter(image)
            p.translate(242, 380)
            try:
                assert paint_body(p, pm, "run", 0., transfer=transfer)
            finally:
                p.end()
            assert image.copy(0, 322, 484, 58) == pm.toImage().copy(0, 322, 484, 58)
            leans.append(image.copy(175+round(7*transfer), 80, 210, 152))
        assert leans[0] == leans[1] == leans[2]
        print("✓ 追球起速与减速反向移重，肩颈整体平移、足掌不滑动")

        # Sampling a fetch at rest must select the grounded run pose without
        # advancing the physical stride or flashing the walking drawing.
        for running in (False, True):
            rig.switch("idle", "walk", 0, 1)
            start, _ = rig.sample(.30, 1)
            pictures = []
            for tick in range(10):
                pm, clip, offset, launch = rig.departure(start, .30+tick/60, False, running)
                if tick < 9:
                    assert clip == ("run" if running else "walk")
                    assert pm.cacheKey() == dressed_moves[clip][2].cacheKey()
                    assert rig.contact_phase == 0 and launch is not None
                else:
                    assert launch is None
                    continue
                img = QImage(pm.size(), QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(0)
                p = QPainter(img)
                p.translate(242+offset, 380)
                try:
                    assert paint_body(p, pm, clip, 0., offset, launch)
                finally:
                    p.end()
                pictures.append(img)
            # Compare pixel data only. The platform pixmap may carry an
            # extra colour profile that is not part of the painted image.
            standing = dressed_moves["rise"][-1].toImage().convertToFormat(pictures[0].format())
            assert (pictures[0].constBits().asstring(pictures[0].sizeInBytes())
                    == standing.constBits().asstring(standing.sizeInBytes()))
            assert all(a != b for a, b in zip(pictures, pictures[1:]))
            assert all(img.copy(0, 323, 484, 57) == pictures[-1].copy(0, 323, 484, 57)
                       for img in pictures[3:])
    print("✓ 双向转头保留发饰和衣物，走跑起步逐帧交接、脚掌接地与距离隔离")

    for clip in ("rise", "settle", "pivot"):
        dressed = []
        for i, path in enumerate(pack.states[clip].frame_paths):
            pm = decorate(QPixmap(str(path)), clip, i, garments)
            pm.setDevicePixelRatio(2)
            dressed.append(pm)
        with patch.dict(sm.pixmaps, {clip: dressed}):
            rig = Gait(sm)
            if clip == "pivot":
                rig.reverse(0, 1)
            else:
                rig.switch("idle", "sleep" if clip == "settle" else "walk", 0, -1)
            duration = rig.route[0].duration
            seen = set()
            for tick in range(36):
                fraction = tick / 36
                pm, face = rig.sample(fraction*duration, -1)
                idx, _ = key_at(clip, 1-fraction if clip == "pivot" else fraction)
                if not idx:
                    assert face == 1
                base = dressed[4-idx if clip == "pivot" else idx].toImage()
                image = pm.toImage()
                assert image.devicePixelRatio() == 2
                assert image.copy(0, 355, 484, 25) == base.copy(0, 355, 484, 25)
                assert not any(image.pixelColor(x, y).alpha() for x in range(484)
                               for y in (0, 379)), (clip, tick)
                seen.add(hash(image.constBits().asstring(image.sizeInBytes())))
            assert len(seen) >= 30, (clip, len(seen))
            sm.subtle_motion = False
            assert rig.sample(.45*duration, 1)[0].cacheKey() in {p.cacheKey() for p in dressed}
            sm.subtle_motion = True

    for old, pending, target, elapsed in (
        ("idle", "walk", "idle", .16), ("walk", "idle", "walk", .21),
        ("walk", "sleep", "walk", .48), ("sleep", "walk", "sleep", .22),
        ("idle", "dozy", "sleep", .31), ("dozy", "sleep", "idle", .07),
    ):
        rig = Gait(sm)
        rig.switch(old, pending, 0, -1)
        before, face = rig.sample(elapsed, -1)
        rig.switch(pending, target, elapsed, -1)
        after, direction = rig.sample(elapsed, -1)
        assert direction == face and before.toImage() == after.toImage(), (old, pending, target)
        rig.switch(target, "drag", elapsed, 1)
        assert not rig.route
    print("✓ 2× 穿搭起身、转身、坐卧与接地，六种中断原姿折返、关停回退")

    with patch.dict(sm.__dict__, current="dozy", _frame_t0=0.):
        with patch("time.monotonic", return_value=3.):
            rig = Gait(sm)
            closed, _ = rig.sample(3., 1)
            assert closed.cacheKey() == frames["dozy"][1].cacheKey()
            rig.switch("dozy", "idle", 3., 1)
            assert rig.sample(3., 1)[0].toImage() == closed.toImage()
    print("✓ 闭眼打盹唤醒从上一帧开始，不先睁眼再闭眼")

    def expanded(gait, clip):
        gait.switch("idle", "walk", 0, 1)
        gait.clip = clip
        points = [x for x, _ in gait.contacts[clip]]
        samples = []
        for i, (a, b) in enumerate(zip(points, points[1:] + [gait.STRIDE[clip]])):
            idx = (2+i) % 12
            samples.append((a, frames[clip][idx].cacheKey()))
            gait.phase = (a+b)/2/gait.STRIDE[clip]
            mid, _ = gait.sample(1, 1)
            assert mid.toImage() == half_step(frames[clip][idx], clip, idx).toImage()
            assert mid.toImage() != frames[clip][idx].toImage()
            assert mid.toImage() != frames[clip][(idx+1)%12].toImage()
            assert mid.cacheKey() == gait.sample(2, -1)[0].cacheKey()
            samples.append(((a+b)/2, mid.cacheKey()))
        assert len(set(key for _, key in samples)) == 24
        return samples

    for clip in ("walk", "run"):
        order = [key for _, key in expanded(gait, clip)]
        gait.switch("idle", "walk", 0, 1)
        observed = []
        for x in range(1, math.ceil(gait.STRIDE[clip])+1):
            gait.advance(1, 484, clip)
            key, face, offset = pose(1)
            idx = order.index(key)
            assert face == 1 and abs(offset) <= 10
            if not observed or idx != observed[-1]:
                observed.append(idx)
        assert observed == list(range(24)) + [0], observed
        # A stationary change of speed must not cycle the legs or swap art.
        gait.advance(74, 484, clip)
        frozen = pose(1)
        other = "run" if clip == "walk" else "walk"
        gait.advance(0, 484, other)
        assert pose(10) == frozen
        gait.advance(-1, 484, other)
        assert pose(10, -1)[:2] == (keys[other][2], -1)
        assert math.isclose(gait.contact_phase, 1 / gait.STRIDE[other])

        # Verify the actual dressed cache and the old cadence opt-out.
        gait.switch("idle", "walk", 0, 1)
        gait.clip = clip
        gait.phase = gait.contacts[clip][1][0] / 2 / gait.STRIDE[clip]
        first = pose(1)[0]
        sm.subtle_motion = False
        assert pose(1)[0] in keys[clip]
        sm.subtle_motion = True
        dressed = [carry_frame(QPixmap(str(path)), clip, i)
                   for i, path in enumerate(pack.states[clip].frame_paths)]
        for pm in dressed:
            pm.setDevicePixelRatio(2)
        with patch.dict(sm.pixmaps, {"carry_"+clip: dressed}):
            carried_mid, _ = gait.sample(1, 1, True)
            assert carried_mid.devicePixelRatio() == 2
            assert carried_mid.toImage() == half_step(dressed[2], clip, 2).toImage()
            assert pose(1)[0] == first
        with patch.dict(sm.pixmaps, {clip: dressed}):
            assert pose(1)[0] != first
        assert gait.sample(1, 1)[0].width() == 115
    print("✓ 双向 24 姿势、叼球、换装缓存替换、2× 及原帧回退")

    # Probe opaque pixels across the front paw. Measure actual travel of
    # the planted paw between successive contact keys in desktop points.
    paw_x, paw_y = (245, 337) if EDITION.community else (224, 364)
    for clip, distances in (("walk", (0, 10, 21)), ("run", (0, 39, 59))):
        if EDITION.community:
            distances = [i*gait.STRIDE[clip]/12 for i in range(3)]
        gait.switch("idle", "walk", 0, 1)
        gait.advance(1, 484, clip)
        planted = []
        for i, distance in enumerate(distances, 2):
            gait.phase = distance / gait.STRIDE[clip]
            key, _, offset = pose(1)
            assert key == keys[clip][i]
            art = QImage(str(pack.states[clip].frame_paths[i]))
            xs = [x for x in range(paw_x, 400) if art.pixelColor(x, paw_y).alpha() > 100]
            assert len(xs) > 30
            planted.append((distance + offset + (min(xs)+max(xs))/2) * 115 / 484)
        slip = max(planted) - min(planted)
        print(clip, "前掌落地关键帧间漂移（115 点宽）", round(slip, 2))
        assert slip < (2.1 if clip == "walk" else .5), planted

    # Test the complete dressed body including shoulder counter-motion and
    # both loaded half steps. Compare the final contact strip, not just the
    # input drawings. The front-paw centre is measured at native resolution.
    for clip, distances in (("walk", (0, 5, 10, 15.5, 21)), ("run", (0, 19.5, 39, 49, 59))):
        if EDITION.community:
            distances = [i*gait.STRIDE[clip]/24 for i in range(5)]
        atlas = [decorate(QPixmap(str(path)), clip, i, garments)
                 for i, path in enumerate(pack.states[clip].frame_paths)]
        rig = Gait(sm)
        planted = []
        with patch.dict(sm.pixmaps, {clip: atlas}):
            rig.switch("idle", "walk", 0, 1)
            rig.clip = clip
            for distance in distances:
                rig.phase = distance/rig.STRIDE[clip]
                pm, _ = rig.sample(1, 1)
                frame = QImage(pm.size(), QImage.Format.Format_ARGB32_Premultiplied)
                frame.fill(0)
                p = QPainter(frame)
                p.translate(242, 380)
                try:
                    assert paint_body(p, pm, clip, rig.contact_phase, rig.offset_x)
                finally:
                    p.end()
                original = pm.toImage()
                assert frame.copy(0, 322, 484, 58) == original.copy(0, 322, 484, 58)
                for left in (95, 240):
                    assert frame.copy(left, 195, 65, 67) != original.copy(left, 195, 65, 67)
                xs = [x for x in range(paw_x, 400) if frame.pixelColor(x, paw_y).alpha() > 100]
                assert len(xs) > 30
                planted.append((distance+rig.offset_x+(min(xs)+max(xs))/2)*115/484)
        slip = max(planted)-min(planted)
        assert slip < .3, (clip, planted)
        print(clip, "穿衣五个承重姿势前掌漂移（115 点宽）", round(slip, 3))

    # The far haunch should appear before the seated drawing changes,
    # without touching the eyes, shirt front or the planted paws.
    for name, target, fraction in (("rise", "walk", .515), ("settle", "sleep", .34)):
        rig = Gait(sm)
        rig.switch("idle", target, 0, 1)
        t = fraction*rig.route[0].duration
        pm = rig.sample(t, 1)[0].toImage()
        with patch("yuanyuan.engine.gait.shift_weight", lambda current, *_: current):
            old = rig.sample(t, 1)[0].toImage()
        assert pm.copy(0, 16, 45, 59) != old.copy(0, 16, 45, 59)
        assert pm.copy(54, 0, 61, 90) == old.copy(54, 0, 61, 90)
        assert pm.copy(0, 83, 115, 7) == old.copy(0, 83, 115, 7)

    carried = [carry_frame(QPixmap(str(path)), "rise", i)
               for i, path in enumerate(pack.states["rise"].frame_paths)]
    for direction in (-1, 1):
        gait.switch("idle", "walk", 0, direction)
        gait.advance(direction, 115, "run")
        gait.reverse(0, direction)
        assert pose(.001)[:2] == (keys["pivot"][0], direction)
        assert pose(.209) == pose(.211) == (keys["pivot"][4], 1, -12)
        assert pose(.419)[:2] == (keys["pivot"][0], -direction)
        assert pose(.421, -direction)[:2] == (keys["run"][2], -direction)
        with patch.dict(sm.pixmaps, carry_rise=carried):
            gait.reverse(1, direction)
            assert pose(1.21, carrying=True)[0] == carried[0].cacheKey()
        gait.switch("walk", "drag", 1.25, direction)
        assert not gait.route
    print("✓ 真实步态循环、走跑换脚、双向镜像接缝、衔球转身与中断")

# Sample the actual rendered key at every preset and age. Quantisation
# cannot exceed half of the longest interval between adjacent keys.
for clip, stride in pet.gait.STRIDE.items():
    if silk:
        samples = expanded(pet.gait, clip)
        positions = [x for x, _ in samples]
        indices = {key: i for i, (_, key) in enumerate(samples)}
    else:
        indices = {pm.cacheKey(): i for i, pm in enumerate(frames[clip])}
        positions = [i * stride / count for i in range(count)]
    longest = max(b-a for a, b in zip(positions, positions[1:] + [stride]))
    worst = 0
    for scale in (.23, .28, .36):
        for growth in (.85, .95, 1.05):
            width = round(484 * scale * growth)
            for facing in (-1, 1):
                pet.gait.switch("idle", "walk", 0, facing)
                length = stride * width / 484
                for i in range(1, 301):
                    pet.gait.advance(facing, width, clip)
                    pm, face = pet.gait.sample(1, facing)
                    assert face == facing
                    assert abs((i/length - pet.gait.phase + .5) % 1 - .5) < 1e-6
                    idx = indices[pm.cacheKey()]
                    phase = positions[idx] / stride
                    residual = abs((i/length - phase + .5) % 1 - .5) * length
                    assert residual <= longest * width / 484 / 2 + 1e-6
                    worst = max(worst, residual)
    print(clip, "最大采样偏差（逻辑点）", round(worst, 3))

pet.hide()
sm._decision_timer.stop()
