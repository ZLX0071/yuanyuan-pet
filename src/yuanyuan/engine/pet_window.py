"""透明置顶宠物窗口（T1.6 拖拽/物理 + T1.7 右键菜单）+ 呼吸/摇摆微动画 + 行走"""

from __future__ import annotations

import math
import sys
import time

from PyQt6.QtCore import QPoint, QPointF, Qt, QTimer
from PyQt6.QtGui import QPen, QAction, QColor, QGuiApplication, QPainter, QPainterPath
from PyQt6.QtWidgets import QMenu, QPushButton, QWidget

from ..content.models import PetPack
from .animator import StateMachine
from .body_motion import chase_progress, chase_transfer, paint_body
from .fetch import FetchBall
from .fetch_game import FetchGame
from .gait import Gait
from .physics import VerticalPhysics
from .portrait import paint_portrait
from .retrieve import bow

STROKE_HINT = "不用按键，在脸上左右来回摸一摸"
DRAG_THRESHOLD = 6  # px；超过视为拖拽而非点击


class PetWindow(QWidget):
    def __init__(self, pack: PetPack, sm: StateMachine, actions: dict | None = None,
                 silent: dict | None = None, focus=None):
        super().__init__()
        self.pack = pack
        self.sm = sm
        self.actions = actions or {}  # {"feed": fn, ..., "chat": fn, "toggle_silent": fn, "toggle_focus": fn}
        self.silent = silent or {}    # {"on": bool} 共享状态（M3 静默模式）
        self.focus = focus            # FocusTimer（M4.5）， duck-type 读 .on
        self._drag_offset: QPoint | None = None
        self._press_pos: QPoint | None = None
        self._moved = False
        self._walk_dir = 1
        self._step_remainder = 0.0
        self._t0 = self._last_tick = time.monotonic()
        self._touch_time = -math.inf
        self._lean_start = -math.inf
        self._lean_side = 0.
        self._screen_name = ""

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if sys.platform == "darwin":
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # Retina 位图可为 2x，Qt 窗口的坐标和尺寸始终使用逻辑点。
        sizes = [pm.deviceIndependentSize() for frames in sm.pixmaps.values() for pm in frames]
        self.resize(math.ceil(max(sz.width() for sz in sizes)),
                    math.ceil(max(sz.height() for sz in sizes)))

        self.storage_badge = QPushButton("!", self)
        self.storage_badge.setAccessibleName("查看存档状态")
        self.storage_badge.setFixedSize(24, 24)
        self.storage_badge.move(1, 1)
        self.storage_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.storage_badge.setStyleSheet("QPushButton {background:#985008;color:white;font-size:15px;"
                                         "font-weight:600;border:2px solid #fff8ea;border-radius:12px;}")
        self.storage_badge.hide()
        self.storage_badge.clicked.connect(lambda: self.actions["storage"]())
        self.badge = QPushButton(self)
        self.badge.setFixedSize(24, 24)
        self.badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.badge.setStyleSheet("QPushButton {background:#a64029;color:white;font-size:12px;"
                                 "font-weight:600;border:2px solid #fff8ea;border-radius:12px;}"
                                 "QPushButton:hover {background:#79301f;}")
        self.badge.hide()
        self.badge.clicked.connect(lambda: self.actions["recent"]())
        self.corner = None
        self.ball = FetchBall()
        self.game = FetchGame(self)
        self.gait = Gait(sm)
        self.setMouseTracking(self.gait.enabled)
        self._stroke_side = 0
        self._stroke_turns = 0
        self._stroke_until = 0.
        self._stroke_ready = 0.
        if "nuzzle" in sm.gestures:
            self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self._look_target = self._look_pitch = 0.
        self._look_until = 0.
        self._home_x = None
        self._first_step = 0.
        self._physics = VerticalPhysics()
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self.sm.state_changed.connect(self._on_state_changed)

    def set_pending(self, count):
        self.badge.setText(str(count) if count < 100 else "99+")
        self.badge.setAccessibleName(f"打开提醒中心，{count} 条待处理")
        self.badge.setToolTip(self.badge.accessibleName())
        self.badge.setVisible(count > 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "badge"):
            self.badge.move(max(0, self.width() - 25), 1)

    def _on_state_changed(self, _old, _new) -> None:
        if not self.game.switching:
            self.game.stop(reset=False)
        self.ball.hide()
        self._step_remainder = 0.0
        self._last_tick = time.monotonic()
        self._home_x = None
        self._reset_stroke()
        self._look_until = 0.
        self._lean_start = -math.inf
        self.gait.switch(_old, _new, self._last_tick, self._walk_dir)
        self._first_step = self._last_tick + sum(r.duration for r in self.gait.route)
        if self.isVisible():
            self._anim_timer.start(33)
            self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._last_tick = time.monotonic()
        self._anim_timer.start(33)

    def hideEvent(self, event) -> None:
        self.game.stop()
        self._anim_timer.stop()
        if self.corner is not None:
            self.corner.cancel_trip()
            self.corner.hide()
        self._reset_stroke()
        self.gait.reset_glance()
        self._look_until = 0.
        if self.ball.isVisible() or self._home_x is not None:
            self.sm.force(self.pack.default_state)
        self.ball.hide()
        if self._moved:
            self.sm.on_event("drag_end")
            self._physics.drop()
        self._moved = False
        self._press_pos = None
        super().hideEvent(event)

    def apply_size(self, w: int, h: int) -> None:
        """成长时围绕脚底中心缩放。"""
        self.game.stop()
        cx, bottom = self.x() + self.width() // 2, self.y() + self.height()
        self.resize(w, h)
        self.move(self._bounded_x(cx - w // 2, self._current_geo()), bottom - h)
        self.update()

    def place_on(self, screen) -> None:
        self._screen_name = screen.name()
        geo = screen.availableGeometry()
        self.move(self._bounded_x(geo.left() + int(geo.width() * 0.62), geo),
                  max(geo.top(), geo.bottom() + 1 - self.height() - 98))
        self._physics.drop()

    def restore_position(self, screen=None):
        """显式召回时停在指定屏幕，普通恢复只修正越界位置。"""
        if screen is not None:
            self.game.stop()
            self._screen_name = screen.name()
            if self.corner is not None:
                self.corner.cancel_trip()
                self.corner.docked = False
            self._home_x = None
            self.ball.hide()
            if self.pack.states[self.sm.current].speed:
                self.sm.force(self.pack.default_state)
        geo = self._current_geo()
        if screen is not None or not geo.contains(self.geometry()):
            self._physics.mode = "rest"
            x = geo.center().x() - self.width() // 2 if screen is not None else self.x()
            self.move(self._bounded_x(x, geo), max(geo.top(), geo.bottom() + 1 - self.height()))

    def _current_geo(self):
        # 屏幕拔出后，原 QScreen 可能已被销毁。下落时也不能误选正上方的屏幕。
        for screen in QGuiApplication.screens():
            if screen.name() == self._screen_name:
                return screen.availableGeometry()
        screen = QGuiApplication.primaryScreen()
        self._screen_name = screen.name()
        return screen.availableGeometry()

    def _bounded_x(self, x, geo):
        return max(geo.left(), min(x, geo.right() + 1 - self.width()))

    def set_roaming(self, enabled: bool) -> None:
        """关闭自主散步仍允许手动遛狗。"""
        self.sm.roaming = enabled
        if not enabled and self.pack.states[self.sm.current].speed:
            self.sm.force(self.pack.default_state)

    def _destination(self, geo, purpose):
        if self.corner is not None and self.corner.settings.mode != "off":
            return self.corner.target(geo, purpose)
        return self._bounded_x(geo.right() + 1 - self.width() - 24, geo), geo.bottom()+1

    def go_home(self, purpose="manual") -> None:
        if self._moved:
            return
        geo = self._current_geo()
        self._physics.mode = "rest"
        target, floor = self._destination(geo, purpose)
        self.move(target, floor-self.height())
        if purpose == "manual":
            self.sm.note_interaction()
        if self.corner is not None:
            self.corner.arrive(purpose)
            return
        self.sm.force("sleep" if "sleep" in self.pack.states else self.pack.default_state, 60)

    def _face_destination(self, direction):
        # A second walk request changes the destination without emitting
        # state_changed. Preserve an in-flight rise instead of snapping round.
        if self.gait.silk and self.sm.current == "walk" and self._walk_dir != direction:
            now = time.monotonic()
            if self.gait.transitioning(now):
                self.gait.switch("walk", "walk", now, direction)
            else:
                self.gait.reverse(now, self._walk_dir)
            self._first_step = now + sum(r.duration for r in self.gait.route)
            self._step_remainder = 0.
        self._walk_dir = direction

    def return_home(self, purpose="manual"):
        self.game.stop()
        if not self.gait.enabled or self._moved:
            self.go_home(purpose)
            return
        geo = self._current_geo()
        target, floor = self._destination(geo, purpose)
        distance = math.hypot(target-self.x(), floor-self.y()-self.height())
        if distance < 8:
            self.go_home(purpose)
            return
        self.ball.hide()
        self._face_destination(1 if target > self.x() else -1)
        if purpose == "manual":
            self.sm.note_interaction()
        if self.sm.force("walk", 3 + distance/80):
            self._home_x, self._home_floor = target, floor
            if self.corner is not None and self.corner.settings.mode != "off":
                self.corner.trip = purpose

    def play_fetch(self, toy_x=None):
        if not self.isVisible() or "play" not in self.pack.states or not self.take_walk(automatic=toy_x is not None):
            return False
        self._physics.mode = "rest"
        geo = self._current_geo()
        distance = min(round(self.width()*1.95), 270, geo.width() // 3) if self.gait.enabled else min(240, geo.width() // 3)
        target = self._bounded_x(self.x() + distance * self._walk_dir, geo)
        if self.gait.enabled:
            self.ball.diameter = max(12,round(self.width()*74/self.gait.WIDTH))
        if toy_x is not None:
            self.ball.diameter = round(self.width()*32/161)
        self._runner_start = self.x() + self.width() // 2
        if toy_x is not None:
            geo = geo.adjusted(0, 0, 0, self.geometry().bottom()-geo.bottom())
        self.ball.toss(geo, self._runner_start if toy_x is None else toy_x,
                       target + self.width() // 2, self.height(), time.monotonic(),
                       from_corner=toy_x is not None)
        return True

    def take_walk(self, *, automatic=False) -> bool:
        self.game.stop()
        state = next((name for name, st in self.pack.states.items() if st.speed), None)
        self._home_x = None
        self.ball.hide()
        if not state or self._moved:
            return False
        self._face_destination(1 if self.frameGeometry().center().x() < self._current_geo().center().x() else -1)
        if not automatic:
            self.sm.note_interaction()
        if self.corner is not None:
            self.corner.trip = None
            self.corner.chasing = False
        return self.sm.force(state, 10)

    def _move_stride(self, target, floor, clip):
        if self.gait.enabled:
            self.gait.advance(target - self.x(), self.width(), clip)
        self.move(target, floor-self.height())

    def _walk(self, geo, speed: float, dt: float) -> None:
        # 30 px/s × 33 ms = 0.99；必须把零头带到下一帧，否则永远不会走。
        distance = self._step_remainder + abs(speed) * dt
        step = int(distance)
        self._step_remainder = distance - step
        x = self.x() + self._walk_dir * step
        bounded = self._bounded_x(x, geo)
        if self._home_x is not None:
            self._home_x = self._bounded_x(self._home_x, geo)
            floor = self._home_floor if self.corner and self.corner.trip else geo.bottom()+1
            dx, dy = self._home_x-self.x(), floor-self.y()-self.height()
            remaining = math.hypot(dx, dy)
            fraction = min(1., step / remaining) if remaining else 1.
            sx, sy = round(dx*fraction), round(dy*fraction)
            if self.gait.enabled:
                self.gait.advance(math.hypot(sx, sy), self.width(), "run")
            if remaining > step:
                self.move(self.x()+sx, self.y()+sy)
                return
            self.move(self._home_x, floor-self.height())
            self._home_x = None
            if self.corner is not None and self.corner.trip:
                self.corner.arrive(self.corner.trip)
            else:
                self.sm.force("sleep", 60)
            return
        self._move_stride(bounded, geo.bottom()+1, "walk")
        if bounded != x:
            if self.gait.enabled:
                self.gait.reverse(time.monotonic(), self._walk_dir)
                self._first_step = self.gait.route_time + sum(r.duration for r in self.gait.route)
            self._walk_dir *= -1

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(now - self._last_tick, 0.1)
        self._last_tick = now
        geo = self._current_geo()
        lift = self.corner.sync(geo) if self.corner is not None else 0
        state = self.pack.states[self.sm.current]
        falling = self._physics.mode == "falling"
        if self._press_pos is None:
            floor = geo.bottom() + 1 - lift
            if self.game.phase:
                self.gait.transitioning(now)
                self.game.tick(now, geo)
            elif falling:
                bottom = self._physics.update(self.y() + self.height(), float(floor))
                self.move(self._bounded_x(self.x(), geo), round(bottom) - self.height())
            elif self.gait.transitioning(now):
                if lift:
                    self.move(self.x(), floor - self.height())
                if self.ball.isVisible():
                    self.ball.step(now)
            elif self.ball.isVisible():
                elapsed = self.ball.step(now)
                progress = min(1., max(0., (elapsed-.22)/1.55))
                if self.gait.enabled:
                    progress = chase_progress(elapsed)
                reach = 167*self.width()/self.gait.WIDTH if self.gait.enabled else 0
                if (self.gait.silk and self.sm.subtle_motion and len(self.sm.pixmaps["rise"]) == 5
                        and len(self.sm.pixmaps.get("catch", ())) == 4):
                    reach = 126*self.width()/self.gait.WIDTH
                x = self._runner_start + (self.ball.end-self._runner_start-self._walk_dir*reach)*progress
                self._move_stride(self._bounded_x(round(x-self.width()/2), geo), floor, "run")
                if progress >= 1 or floor != self.ball.floor:
                    self.ball.hide()
                    self.sm.force("play", 3)
                    if "caught" in self.actions and not (self.corner is not None and self.corner.chasing):
                        QTimer.singleShot(510, self._celebrate_catch)
            elif state.speed:
                speed = state.speed
                if self.gait.enabled:
                    speed = self.width() * (1.65 if self._home_x is not None else .42)
                    u = min(1., max(0., (now - self._first_step) / .18))
                    speed *= u*u*(3-2*u)
                    if self._home_x is not None:
                        remaining = math.hypot(self._home_x-self.x(),
                                               floor-self.y()-self.height())
                        speed *= min(1., math.sqrt((remaining+1)/(.42*self.width())))
                    elif self.gait.silk and self.sm.subtle_motion:
                        # Brake before the edge or a scheduled sitting stop.
                        # Keep a non-zero final step to trigger the pivot.
                        edge = geo.right()+1-self.width() if self._walk_dir > 0 else geo.left()
                        speed *= min(1., math.sqrt((abs(edge-self.x())+2)/(.055*self.width())))
                        if self.sm._behavior_until is not None:
                            brake = max(0., min(1., (self.sm._behavior_until-now)/.22))
                            speed *= brake*brake*(3-2*brake)
                self._walk(geo, speed, dt)
            else:
                # Dock 变化、显示器拔出或分辨率改变后重新贴齐地面。
                pos = QPoint(self._bounded_x(self.x(), geo), floor - self.height())
                if self.pos() != pos:
                    self.move(pos)
        if self.toolTip() == STROKE_HINT and not self.sm.can_play_gesture("nuzzle"):
            self._reset_stroke()
        if self.sm.gesturing or (self.corner and self.corner.visits and self.corner.visits.offer):
            self.gait.reset_glance()
            self._look_until = 0.
        watching = now < self._look_until
        turning = self.gait.glance(self._look_target if watching else 0., dt,
                                   self._look_pitch if watching else 0.)
        active = (self.game.phase or turning or falling or state.speed or self.gait.route or self._moved
                  or self.sm.gesturing or self.sm.current in ("play", "pet", "shake", "excited")
                  or now - self._touch_time < 0.8)
        interval = 33 if active else (200 if self.sm.current == "sleep" else 125)
        if len(self.sm.pixmaps[self.sm.current]) > 1 and state.fps > 0:
            interval = min(interval, max(33, int(1000 / state.fps)))
        # Raise the refresh budget only for travel and pose changes. The rest and sleep
        # timers stay coarse, and the pose still depends on actual distance.
        if self.gait.silk and self.sm.subtle_motion and (self.sm.current == "walk" or self.gait.route):
            interval = 16
        if interval != self._anim_timer.interval():
            self._anim_timer.setInterval(interval)
        self.update()

    def _celebrate_catch(self):
        if self.isVisible() and self.sm.current == "play" and not (self.focus and self.focus.on):
            self.actions["caught"]()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        now = time.monotonic()
        if self.gait.enabled:
            visits = self.corner.visits if self.corner else None
            pm, face = self.gait.sample(now, self._walk_dir, carrying=self.game.carrying or bool(visits and visits.carrying))
        else:
            pm = self.sm.current_pixmap()
            face = self._walk_dir if self.pack.states[self.sm.current].speed else 1
        if self.sm.current == "eat" and not self.gait.route:
            kind = self.corner.meal if self.corner else None
            if self.corner and self.corner.manual_water:
                kind = "water"
            if kind and self.corner.meal and now-self.corner.served_at >= 2.75:
                kind = "empty_"+kind
            frames = self.sm.pixmaps.get(kind)
            if frames:
                pm = frames[int((now-self.sm._frame_t0)*3) % len(frames)]
        size = pm.deviceIndependentSize()
        t = now - self._t0
        state = self.pack.states[self.sm.current]
        phase = t * math.tau / (4.5 if self.sm.current == "sleep" else 3.2)
        # 吸气时回到原高；绝不把头顶挤出画布。
        scale = 0.99 + 0.01 * math.sin(phase)
        tilt = 0.0
        if self.gait.enabled:
            scale = 1.0
        elif state.speed:
            tilt = self._walk_dir * 2.0 * math.sin(math.tau * t * 1.25)
            scale -= 0.023 * abs(math.sin(math.tau * t * 1.25))
        elif self._moved:
            tilt = 3 * math.sin(math.tau * t)
        cx = self.width() / 2
        painter.save()
        painter.translate(cx, self.height())
        painter.rotate(tilt)
        painter.scale(face, scale)
        if self.gait.enabled:
            painter.translate(self.gait.offset_x * self.width()/self.gait.WIDTH, 0)
        layered = False
        if self.sm.subtle_motion and not self.gait.route and self.pack.path.name == "yuanyuan-silk":
            layered = self._paint_motion(painter, pm, t, now, face)
        if not layered:
            painter.drawPixmap(QPointF(-size.width() / 2, -size.height()), pm)
        painter.restore()

        if self.pack.path.name == "yuanyuan-silk" and not self.gait.route:
            self._paint_accents(painter, t)

        # 小爱心缓缓上浮再淡出，完全在窗口内绘制，不额外创建置顶窗口。
        progress = (now - self._touch_time) / 0.8
        if 0 <= progress < 1:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(self.width() * 0.85, 12 + 25 * (1 - progress) ** 2)
            painter.setOpacity(min(1.0, 3 * (1 - progress)))
            heart = QPainterPath()
            heart.moveTo(0, 8)
            heart.cubicTo(-19, -4, -5, -13, 0, -5)
            heart.cubicTo(5, -13, 19, -4, 0, 8)
            painter.fillPath(heart, QColor("#ff7989"))

    def _lean(self, now):
        # Ease in after contact, then release before the seated clip ends.
        u = (now-self._lean_start)/1.15
        if not 0 < u < 1:
            return 0.
        return self._lean_side * math.sin(math.pi*math.sqrt(u))**2

    def _paint_motion(self, painter, pm, t, now, face):
        current = self.sm.current
        if current == "walk":
            visits = self.corner.visits if self.corner else None
            pm, clip, offset, departure = self.gait.departure(
                pm, now, self.game.carrying or bool(visits and visits.carrying),
                self.ball.isVisible() or self.game.carrying or self._home_x is not None)
            if (self.ball.isVisible() and clip == "run" and len(self.sm.pixmaps["rise"]) == 5
                    and len(self.sm.pixmaps.get("catch", ())) == 4):
                elapsed = self.game.chase_time(now)
                standing = self.sm.pixmaps["rise"][-1]
                if elapsed > 1.54:
                    painter.translate(-self.gait.offset_x*self.width()/self.gait.WIDTH, 0)
                    reaching = bow(standing, standing, (elapsed-1.54)/.15)
                    size = reaching.deviceIndependentSize()
                    painter.drawPixmap(QPointF(-size.width()/2, -size.height()), reaching)
                    return True
                if elapsed > 1.44:
                    u = (1.54-elapsed)/.10
                    # Plant both feet together. The intermediate launch masks
                    # assume a planted run key and would cut airborne legs.
                    departure = standing, u if u >= .72 else u*.24
            painter.translate((offset-self.gait.offset_x)*self.width()/self.gait.WIDTH, 0)
            transfer = chase_transfer(self.game.chase_time(now)) if self.ball.isVisible() else 0.
            return paint_body(painter, pm, clip, self.gait.contact_phase, offset,
                              departure, transfer=transfer)
        # Match the actual frame, including a gesture played while nominally idle.
        # Leave carry, glance and unrelated clips on their own rig.
        poses = ("idle", "pet", "shake", "excited") if self.sm.gesturing else (current,)
        for pose in poses:
            if pose not in ("idle", "pet", "sleep", "shake", "play", "excited"):
                continue
            for i, source in enumerate(self.sm.pixmaps.get(pose, ())):
                if source.cacheKey() != pm.cacheKey():
                    continue
                if pose in ("idle", "pet", "sleep"):
                    manner = self.sm.manner
                    return paint_portrait(painter, pm, pose, i, t, stroke=self._lean(now)*face,
                                          expression=self.sm.expression, style=manner.style,
                                          strength=manner.strength)
                if pose == "excited":
                    return i == 0 and paint_body(painter, pm, "bow", t*2.6)
                if pose == "shake":
                    return i < 2 and paint_body(painter, pm, pose, t*1.8)
                return paint_body(painter, pm, pose, t*.85)
        return False

    def _paint_accents(self, p, t):
        """Lightweight, local effects above the sleeping muzzle and bath foam."""
        if self.sm.current not in ("sleep", "bath"):
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width()/115, self.height()/90)
        sleeping = self.sm.current == "sleep"
        for i in range(2 if sleeping else 3):
            u = (t/(3.3 if sleeping else 2.4) + i/(2 if sleeping else 3)) % 1
            p.save()
            p.setOpacity(math.sin(math.pi*u)**0.8)
            if sleeping:
                p.translate(78+14*u, 31-21*u)
                p.scale(0.55+u*.6, 0.55+u*.6)
                z = QPainterPath()
                z.moveTo(-3,-3)
                z.lineTo(3,-3)
                z.lineTo(-3,3)
                z.lineTo(3,3)
                for color, width in (("#80604d43",3.6),("#fff6db",1.9)):
                    pen = QPen(QColor(color),width)
                    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    p.strokePath(z,pen)
            else:
                p.translate((19 if i==1 else 95)+4*math.sin(6*u+i),69-60*u)
                p.setPen(QPen(QColor("#dceaff"),.9))
                p.setBrush(QColor(158,227,255,95))
                p.drawEllipse(QPointF(),3+i,3+i)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffffff"))
                p.drawEllipse(QPointF(-1,-1.4),1.,1.)
            p.restore()
        p.restore()

    # ---- 鼠标：点击 / 双击 / 拖拽 ----
    def _reset_stroke(self):
        self._stroke_side = self._stroke_turns = 0
        if self.toolTip() == STROKE_HINT:
            self.setToolTip("")

    def _stroke(self, e, now):
        # 只看窗口内脸颊两侧的交替经过。中间留出死区，避免抖动误触。
        x, y = e.position().x() / self.width(), e.position().y() / self.height()
        if (e.buttons() or not (.24 <= x <= .76 and .10 <= y <= .61)
                or now < self._stroke_ready or self._physics.mode != "rest"
                or self.gait.route or not self.sm.can_play_gesture("nuzzle")):
            self._reset_stroke()
            return
        if not self.toolTip():
            self.setToolTip(STROKE_HINT)
        side = -1 if x <= .43 else 1 if x >= .57 else 0
        if not side:
            return
        if not self._stroke_side or now > self._stroke_until:
            self._stroke_until = now + 1.8
            self._stroke_turns = 0
        elif side != self._stroke_side:
            self._stroke_turns += 1
        self._stroke_side = side
        if self._stroke_turns == 2:
            self._reset_stroke()
            if self.sm.play_gesture("nuzzle"):
                self._lean_start, self._lean_side = now, side
                if "stroke" in self.actions:
                    self.actions["stroke"]()
                self._touch_time = now
                self._stroke_ready = now + 5.
                self.gait.reset_glance()
                self._look_until = 0.
                self._anim_timer.start(33)
                self.update()

    def mousePressEvent(self, e) -> None:
        self.game.stop()
        self._reset_stroke()
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._drag_offset = self._press_pos - self.pos()
            self._moved = False

    def leaveEvent(self, event):
        self._reset_stroke()
        self._look_until = 0.
        super().leaveEvent(event)

    def mouseMoveEvent(self, e) -> None:
        if self._press_pos is None:
            if self.gait.enabled and self.sm.current == "idle":
                # Only local hover events. Don't request global cursor access.
                self._look_target = max(-1.,min(1.,(e.position().x()/self.width()-.5)*2.7))
                now = time.monotonic()
                self._look_pitch = max(-1., min(1., (e.position().y()/self.height()-.36)*2.8))
                self._look_until = now + 1.1
                if "nuzzle" in self.sm.gestures:
                    self._stroke(e, now)
                if self.isVisible() and self._anim_timer.interval() > 33:
                    self._anim_timer.setInterval(33)
            return
        delta = e.globalPosition().toPoint() - self._press_pos
        if not self._moved and delta.manhattanLength() > DRAG_THRESHOLD:
            self._moved = True
            self._physics.mode = "rest"
            self.sm.on_event("drag_start")
        if self._moved:
            self.move(e.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton or self._press_pos is None:
            return
        self._press_pos = None
        if self._moved:
            self._moved = False
            screen = QGuiApplication.screenAt(e.globalPosition().toPoint())
            if screen is not None:
                self._screen_name = screen.name()
            geo = self._current_geo()
            self.move(self._bounded_x(self.x(), geo),
                      max(geo.top(), min(self.y(), geo.bottom() + 1 - self.height())))
            self.sm.on_event("drag_end")
            self._physics.drop()
            self._anim_timer.start(33)
        else:
            self._touch_time = time.monotonic()
            self._anim_timer.start(33)
            if self.corner and self.corner.visits and self.corner.visits.accept():
                return
            if self.corner and self.corner.asking and "panel" in self.actions:
                self.actions["panel"]()
                return
            sleeping = self.sm.current in ("sleep", "dozy")
            self.sm.on_event("click")
            if self.gait.enabled and sleeping:
                return
            # 部位互动：点头部的点击视为"摸头"（大肥鱼拆解吸收项）
            height = self.sm.current_pixmap().deviceIndependentSize().height()
            head = e.position().y() < self.height() - height * .55
            if self.gait.enabled:
                x, y = e.position().x()/self.width(), e.position().y()/self.height()
                if self.sm.current == "walk":
                    head = (x if self._walk_dir > 0 else 1-x) > .52 and y < .66
                else:
                    head = y < .62
            if head and "head_pat" in self.actions:
                self.actions["head_pat"]()
                if self.sm.current == "pet":
                    self._lean_start = self._touch_time
                    self._lean_side = max(-1., min(1., 4*(e.position().x()/self.width()-.5)))
            elif self.gait.enabled:
                self._touch_time = -math.inf
                self.sm.force("excited", 1.15)

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            if self.gait.enabled:
                self._press_pos = None
                self._touch_time = -math.inf
                self.take_walk()
            else:
                self.sm.on_event("double_click")

    # ---- 右键菜单（喂食/摸摸头/玩球/握手/洗澡/说话/静默；设置为 M5 占位）----
    def contextMenuEvent(self, _event) -> None:
        if "panel" in self.actions:
            self.actions["panel"]()
            return
        menu = QMenu(self)
        items = (("喂食", "feed"), ("摸摸头", "pet"), ("玩球", "play_ball"),
                 ("握手", "shake"), ("洗澡", "bath"), ("跟缘缘说话", "chat"))
        for label, key in items:
            act = QAction(label, menu)
            if key in self.actions:
                act.triggered.connect(lambda _=False, k=key: self.actions[k]())
            else:
                act.setEnabled(False)
            menu.addAction(act)
        menu.addSeparator()
        import_act = QAction("导入宠物包…", menu)
        if "import_pack" in self.actions:
            import_act.triggered.connect(lambda _=False: self.actions["import_pack"]())
        else:
            import_act.setEnabled(False)
        menu.addAction(import_act)
        share_act = QAction("把这只宠物打包分享…", menu)
        if "share_pack" in self.actions:
            share_act.triggered.connect(lambda _=False: self.actions["share_pack"]())
        else:
            share_act.setEnabled(False)
        menu.addAction(share_act)
        menu.addSeparator()
        focus_label = "结束专注" if (self.focus is not None and self.focus.on) else "开始专注 (25 分钟)"
        act = QAction(focus_label, menu)
        if "toggle_focus" in self.actions:
            act.triggered.connect(lambda _=False: self.actions["toggle_focus"]())
        else:
            act.setEnabled(False)
        menu.addAction(act)
        notes_act = QAction("我的记事", menu)
        if "notes" in self.actions:
            notes_act.triggered.connect(lambda _=False: self.actions["notes"]())
        else:
            notes_act.setEnabled(False)
        menu.addAction(notes_act)
        silent_label = "取消静默" if self.silent.get("on") else "静默模式"
        act = QAction(silent_label, menu)
        if "toggle_silent" in self.actions:
            act.triggered.connect(lambda _=False: self.actions["toggle_silent"]())
        else:
            act.setEnabled(False)
        menu.addAction(act)
        menu.addSeparator()
        settings = QAction("设置", menu)
        if "settings" in self.actions:
            settings.triggered.connect(lambda _=False: self.actions["settings"]())
        else:
            settings.setEnabled(False)
        menu.addAction(settings)
        menu.addSeparator()
        quit_act = QAction("退出", menu)
        quit_act.triggered.connect(self._quit)
        menu.addAction(quit_act)
        menu.exec(self.mapToGlobal(QPoint(self.width() // 2, 0)))

    def _quit(self) -> None:
        self._anim_timer.stop()
        from PyQt6.QtWidgets import QApplication
        QApplication.quit()
