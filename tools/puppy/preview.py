"""Render the application's walking, fetch and rest sequence offscreen, on a test backdrop."""
from pathlib import Path
import math,os,random,subprocess,sys,tempfile,time
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM']='offscreen'
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'src'))
from PyQt6.QtCore import Qt,QPoint,QPointF,QRectF
from PyQt6.QtGui import QPainter,QImage,QPixmap,QColor,QLinearGradient,QRadialGradient,QPainterPath
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from yuanyuan import app as yy
from yuanyuan.engine.companion import text
out=Path(sys.argv[1]).resolve()
def get(cls):
    return next(w for w in QApplication.topLevelWidgets() if isinstance(w,cls))

def landscape():
    im=QImage(1600,900,QImage.Format.Format_RGB32)
    p=QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    sky=QLinearGradient(0,0,0,730)
    for t,c in [(0,'#102238'),(.55,'#365470'),(.79,'#977b84'),(1,'#ffc28c')]:
        sky.setColorAt(t,QColor(c))
    p.fillRect(im.rect(),sky)
    rng=random.Random(3)
    for _ in range(210):
        r=rng.uniform(.4,2.1)
        p.setBrush(QColor(225,246,255,rng.randint(60,200)))
        p.drawEllipse(QPointF(rng.randrange(1600),rng.randrange(504)),r,r)
    halo=QRadialGradient(1284,215,253)
    halo.setColorAt(0,QColor(255,215,165,68))
    halo.setColorAt(1,QColor(255,215,165,0))
    p.fillRect(im.rect(),halo)
    p.setBrush(QColor('#ffe4b9'))
    p.drawEllipse(1226,157,116,116)
    for n,c in enumerate(['#50556a','#37465c','#26394b','#172f3b']):
        path=QPainterPath()
        path.moveTo(0,900)
        for x in range(0,1602,2):
            y=485+n*72+(75-n*12)*math.sin(x*.006+n*1.72)+23*math.cos(x*.013+n)+3*math.sin(.06*x)
            path.lineTo(x,y)
            if n>0 and rng.random()<.16:
                height=rng.uniform(6,30)*(1+n*.37)
                for j in range(3):
                    w=height*(.12+.046*j)
                    path.lineTo(x-w,y-height*(.46-j*.25))
                    path.lineTo(x,y-height*(1-j*.23))
                    path.lineTo(x+w,y-height*(.46-j*.25))
                path.lineTo(x,y)
        path.lineTo(1600,900)
        path.closeSubpath()
        p.fillPath(path,QColor(c))
    p.fillRect(0,766,1600,134,QColor('#102730'))
    p.end()
    return im

def run(app):
    (root/"build/puppy").mkdir(parents=True,exist_ok=True)
    pet=get(yy.PetWindow)
    pet._physics.mode='rest'
    pet.move(54,800-pet.height())
    # Use the full-resolution copies of the same shipped frames for the close-up.
    for name,st in pet.pack.states.items():
        frames=[QPixmap(str(f)) for f in st.frame_paths]
        for frame in frames:
            frame.setDevicePixelRatio(484/pet.width())
        pet.sm.pixmaps[name]=frames
    backdrop=landscape()
    t0=time.monotonic()
    cam=54+pet.width()/2
    rand=random.Random(37)
    glows=[(rand.randrange(1700),rand.randrange(364,745),rand.uniform(.5,2.)) for _ in range(43)]
    names=[(0,"奶油卷毛"),(160,'01    散步'),(230,'02    摸摸头'),(345,'03    追球'),(409,'04    握手'),(470,'05    跑回窝'),(555,'06    晚安')]
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgra','-s','1600x900','-r','30',
         '-i','-','-an','-c:v','libx264','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',str(out)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as video,patch('time.monotonic',lambda:t0+(i+93)/30):
        for i in range(-93,555):
            if i==-93: pet.sm._frame_t0=t0-3.2
            if i==3: pet.take_walk()
            if i==147: pet.sm.force('idle')
            if i in (161,187): QTest.mouseClick(pet,Qt.MouseButton.LeftButton,pos=QPoint(56,30))
            if i==230: pet.actions['play_ball']()
            if i==345: pet.actions['shake']()
            if i==409: pet.return_home()
            pet.sm._tick()
            pet._tick()
            if i==330: assert pet.sm.current=='play'
            if i==515: assert pet.sm.current=='sleep'
            im=backdrop.copy()
            p=QPainter(im)
            p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
            p.setPen(Qt.PenStyle.NoPen)
            cam+=((pet.x()+pet.width()/2)-cam)*.135
            for x,y,k in glows:
                r=1+.8*math.sin(i*.07+k*5+x)
                p.setBrush(QColor(255,230,141,int(64+75*r)))
                p.drawEllipse(QPointF((x-cam*.37)%1700,y+9*math.sin(i*.04+y)),k+r,k+r)
            for j in range(-4,34):
                x=int(800+(j*35-cam)*4)
                p.setBrush(QColor('#29464b'))
                p.drawRoundedRect(x,791,51,3,2,2)
                p.setBrush(QColor('#213b40'))
                p.drawRoundedRect(x+68,825,18,4,2,2)
                for k in range(5):
                    h=9+7*math.sin(j*2+k)
                    p.setBrush(QColor('#102730'))
                    p.drawEllipse(QRectF(x+6*k,766-h,5,2*h))
            x0=800+4*(pet.x()+pet.width()/2-cam)
            shade=QRadialGradient(x0,771,201)
            shade.setColorAt(0,QColor(2,9,18,185))
            shade.setColorAt(1,QColor(2,9,18,0))
            p.save()
            p.translate(0,771*.92)
            p.scale(1,.08)
            p.setBrush(shade)
            p.drawEllipse(QPointF(x0,771),201,201)
            p.restore()
            p.save()
            p.translate(800-cam*4,772-800*4)
            p.scale(4,4)
            pet.render(p,pet.pos())
            if pet.ball.isVisible(): pet.ball.render(p,pet.ball.pos())
            p.restore()
            text(p,(69,50,520,55),'缘缘',40,'#fff0d6',True,Qt.AlignmentFlag.AlignLeft)
            text(p,(70,115,520,42),next(s for end,s in names if i<end),25,'#bbd6d7',False,Qt.AlignmentFlag.AlignLeft)
            p.end()
            if i in (71,170,263,286,327,502): im.save(str(root/f'build/puppy/demo{i}.png'))
            video.stdin.write(im.constBits().asstring(im.sizeInBytes()))
        video.stdin.close()
        assert video.wait()==0
    return 0

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp,patch.object(yy,'PROJ_ROOT',Path(tmp)),patch.object(QApplication,'exec',run):
        try: sys.exit(yy.main([]))
        except Exception:
            import traceback
            traceback.print_exc(file=sys.__stderr__)
            sys.exit(1)
