"""Validate the actual desktop clips, stride quantization, pointer response and route interruption."""
import math
import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from PyQt6.QtCore import Qt,QPoint
from PyQt6.QtGui import QPixmap,QImage
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from yuanyuan.engine.pet_window import PetWindow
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
    print('✓ 起步、累计距离、原地停步、调头、跟随目光、追球衔接、拖动打断、跑回窝、唤醒与双击')
# Model-space contact check. Compare projected foot displacement with the inverse
# of integer desktop travel at all presets and all three growth stages.
for clip,stride in pet.gait.STRIDE.items():
    worst=0
    for scale in (.23,.28,.36):
        for growth in (.85,.95,1.05):
            width=round(484*scale*growth)
            for facing in (-1,1):
                pet.gait.phase=0
                length=stride*width/484
                for i in range(1,301):
                    pet.gait.advance(facing,width,clip)
                    phase=round(pet.gait.phase*count)/count
                    residual=abs((i/length-phase+.5)%1-.5)*length
                    worst=max(worst,residual)
    print(clip, '最大相位取整偏差（逻辑点）',round(worst,3))
    assert worst <= stride * round(484*.36*1.05) / 484 / count / 2 + 1e-6
