"""组装层：宠物包 → 养成层 → 状态机 → 窗口；感知层 + 提醒 + 静默 + AI 对话（T4 MVP）"""

from __future__ import annotations

import argparse
from collections import deque
import math
import os
import datetime
import queue
import sqlite3
import random
import sys
import threading
import time
import traceback
from pathlib import Path

import psutil
from PyQt6.QtCore import QLockFile, QProcess, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QCursor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from yuanyuan.edition import ReleaseCheck, identity, other_copy, explain_switch
from yuanyuan.ai import memory as pet_memory
from yuanyuan.ai.shared_chat import SharedChat, destination
from yuanyuan.engine.chat_reactions import ChatReactions, scene_cue
from yuanyuan.life.chat_cues import cue, offline_line, replay, yesterday_ball_topic
from yuanyuan.life.recall import local_reply, shared_hint
from yuanyuan.ai.notes import (NOTE_VIEW_RE, local_note_reply, add_note, due_notes,
                               extract_note, pending_notes)
from yuanyuan.ai.provider import AIError, Provider, load_ai_config
from yuanyuan.autostart import get_autostart, set_autostart
from yuanyuan.config import load_config, save_section
from yuanyuan.content.models import PetPack
from yuanyuan.content.pack_import import ImportError_ as PackImportError
from yuanyuan.content.pack_import import import_pack_zip
from yuanyuan.content.pack_loader import PackError, load_pack
from yuanyuan.engine.companion import CompanionPanel
from yuanyuan.engine.animator import GESTURES, StateMachine
from yuanyuan.engine.outfit import RIG, POSES, Outfit, decorate
from yuanyuan.engine.wardrobe import Wardrobe
from yuanyuan.engine.workshop import Workshop
from yuanyuan.life.checkin import CheckIn, LABELS
from yuanyuan.life.listening import Listening, LISTEN_STYLE
from yuanyuan.engine.bowls import meal_frame
from yuanyuan.engine.carry import carry_frame
from yuanyuan.engine.visits import Visits
from yuanyuan.engine.pace_dialog import PaceDialog
from yuanyuan.engine.memory_dialog import MemoryDialog
from yuanyuan.life.pace import KEY as PACE_KEY, encore
from yuanyuan.sense.presence import idle_seconds, QuietCompany
from yuanyuan.engine.continuity import Continuity
from yuanyuan.engine.corner import LivingCorner, REQUESTS
from yuanyuan.engine.corner_dialog import CornerDialog
from yuanyuan.engine.journal_dialog import JournalDialog
from yuanyuan.engine.notes_dialog import NotesDialog
from yuanyuan.engine.reminder_dialog import ReminderDialog
from yuanyuan.sense.recurrence import should_notify
from yuanyuan.sense.inbox import ReminderInbox
from yuanyuan.engine.bubble import Bubble, ChatInput
from yuanyuan.engine.chat_window import ChatWindow
from yuanyuan.engine.pet_window import PetWindow
from yuanyuan.engine.storage_dialog import StorageDialog, open_save, space_warning
from yuanyuan.life.save import storage_message
from yuanyuan.life.schedule import ScheduleEngine
from yuanyuan.life.stats import Evolution
from yuanyuan.sense.calendar import CalendarWatch
from yuanyuan.sense.events import SenseAggregator
from yuanyuan.sense.focus import FocusTimer
from yuanyuan.sense.hooks import ForegroundPoller, start_hooks
from yuanyuan.sense.reminders import ReminderScheduler, in_dnd
from yuanyuan.settings_dialog import SettingsDialog

from yuanyuan.runtime_paths import install_pets, profile_root

FROZEN = getattr(sys, "frozen", False)
SOURCE_ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[2]
PROJ_ROOT = profile_root(SOURCE_ROOT, sys.platform, FROZEN, os.environ)

APP_VERSION = "2.0.1"
PREVIEW = identity(APP_VERSION)
SILK_PACK = RIG
PACK_LABELS = {
    SILK_PACK: "缘缘 · 奶油卷毛",
    "yuanyuan": "缘缘 · 经典图册",
    "yuanyuan-3d": "缘缘 · 奶油绒 3D",
}
HOTKEY = "" if sys.platform == "darwin" else " (Ctrl+Alt+Y)"

INTERACTION_MENU = (("喂食", "feed"), ("摸摸头", "pet"), ("玩球", "play_ball"),
                    ("握手", "shake"), ("洗澡", "bath"))


def night_available(hour, idle_seconds, busy):
    """Allow bedtime nudges only after a quiet interval away from controls."""
    return 0 <= hour < 5 and idle_seconds >= 30 and not busy


def _default_pack(packs: list[Path], ui: dict) -> Path | None:
    """首次升级缘缘时切换造型，之后保持上次的显式选择。"""
    available = {folder.name: folder for folder in packs}
    last = ui.get("last_pack")
    if not ui.get("seen_silk") and last in ("yuanyuan", "yuanyuan-3d") and SILK_PACK in available:
        return available[SILK_PACK]
    for name in (last, SILK_PACK, "yuanyuan-3d", "yuanyuan"):
        if isinstance(name, str) and name in available:
            return available[name]
    return min(packs, default=None)


def _remember_pack(config_path: Path, name: str, silk_available: bool) -> None:
    """仅在加载成功后写入，保留其他偏好及先前的迁移标记。"""
    ui = load_config(config_path).get("ui") or {}
    if silk_available:
        ui["seen_silk"] = True
    ui.update(last_pack=name, seen_studio=True)
    save_section(config_path, "ui", ui)


def _size_key(name: str) -> str:
    # 两个小体型版本沿用同一份尺寸设置，经典图册仍独立。
    return "scale_studio" if name in ("yuanyuan-3d", SILK_PACK) else "scale"


def _tray_icon_pixmap() -> QPixmap:
    """菜单栏的小爪印。"""
    pm = QPixmap(44, 44)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#f6d7aa"))
    for x, y in ((3,13),(12,5),(23,5),(32,13)):
        p.drawEllipse(x, y, 9, 12)
    p.drawEllipse(13,19,18,17)
    p.drawEllipse(9,24,16,14)
    p.drawEllipse(19,24,16,14)
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def _make_tray(app: QApplication, actions: dict, reminders: ReminderScheduler,
               rebuild_switch=None) -> tuple[QSystemTrayIcon, dict]:
    icon = QIcon(_tray_icon_pixmap())
    icon.setIsMask(sys.platform == "darwin")
    tray = QSystemTrayIcon(icon, app)
    menu = QMenu()
    menu.addAction("打开陪伴面板").triggered.connect(lambda: actions["panel"]())
    if "journal" in actions:
        company = menu.addAction("安静陪我 30 分钟")
        def sync_company():
            company.setText("恢复日常陪伴" if actions["is_quiet"]() else "安静陪我 30 分钟")
        company.triggered.connect(lambda: actions["quiet"](not actions["is_quiet"]()))
        menu.aboutToShow.connect(sync_company)
        menu.addAction("相处方式…").triggered.connect(lambda: actions["pace"]())
        menu.addAction("陪伴日记…").triggered.connect(actions["journal"])
    if "wardrobe" in actions:
        menu.addAction("缘缘的衣橱…").triggered.connect(actions["wardrobe"])
        menu.addAction("社区工坊…").triggered.connect(actions["workshop"])
        menu.addAction("生活角…").triggered.connect(actions["corner"])
        gestures = menu.addMenu("日常动作")
        for key, label in GESTURES.items():
            if key in actions["available_gestures"]:
                gestures.addAction(label).triggered.connect(lambda _, k=key: actions["gesture"](k))
        gestures.addSeparator()
        subtle = gestures.addAction("细微动作 · 呼吸与自然停顿")
        subtle.setCheckable(True)
        subtle.setChecked(actions["subtle_enabled"]())
        subtle.triggered.connect(actions["set_subtle"])
    menu.addAction("把缘缘叫到当前屏幕").triggered.connect(lambda: actions["recall"]())
    if sys.platform == "win32":
        def activate(reason):
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                actions["panel"]()
        tray.activated.connect(activate)
    menu.addSeparator()
    center = menu.addAction("提醒中心…")
    center.triggered.connect(lambda: actions["recent"]())
    for label, key in INTERACTION_MENU:
        act = QAction(label, menu)
        act.triggered.connect(lambda _=False, k=key: actions[k]())
        menu.addAction(act)
    if "throw" in actions:
        menu.addAction("手动抛球…").triggered.connect(lambda: actions["throw"]())
    chat = QAction("跟缘缘说话", menu)
    chat.triggered.connect(lambda: actions["chat"]())
    menu.addAction(chat)
    menu.addSeparator()
    a_focus = QAction("开始专注 (25 分钟)", menu)
    a_focus.triggered.connect(lambda: actions["toggle_focus"]())
    a_pause = menu.addAction("暂停专注")
    a_pause.triggered.connect(lambda: actions["pause_focus"]())
    menu.addAction(a_focus)
    a_silent = QAction("暂时隐藏" + HOTKEY, menu)
    a_silent.triggered.connect(lambda: actions["toggle_silent"]())
    menu.addAction(a_silent)
    reminder_refs = {}
    menu_rem = menu.addMenu("提醒")
    for kind, label in (("water", "喝水提醒"), ("rest", "久坐提醒")):
        ra = QAction(label, menu_rem)
        ra.setCheckable(True)
        ra.setChecked(reminders.is_enabled(kind))
        reminder_refs[kind] = ra
        ra.triggered.connect(lambda on, k=kind: actions["reminder"](k, on))
        menu_rem.addAction(ra)
        respond = menu_rem.addMenu(label[:2] + " · 处理提醒")
        respond.setEnabled(ra.isChecked())
        ra.toggled.connect(respond.setEnabled)
        done = respond.addAction("已喝水" if kind == "water" else "已起身")
        later = respond.addAction("10 分钟后提醒")
        done.triggered.connect(lambda _, k=kind: actions["respond"](k, False))
        later.triggered.connect(lambda _, k=kind: actions["respond"](k, True))

        def show_next(k=kind, submenu=respond, title=label[:2]):
            seconds = max(0, math.ceil(reminders.items[k]["next"] - FocusTimer.now()))
            when = f"下次约 {math.ceil(seconds / 60)} 分钟后" if seconds else "等待提醒"
            submenu.setTitle(f"{title} · {when}" if reminders.is_enabled(k) else f"{title} · 已关闭")

        menu_rem.aboutToShow.connect(show_next)
    menu_rem.addSeparator()
    menu_rem.addAction("提醒中心…").triggered.connect(lambda: actions["recent"]())
    menu_rem.addAction("我的记事…").triggered.connect(lambda: actions["notes"]())
    menu.addSeparator()
    a_import = QAction("导入宠物包…", menu)
    a_import.triggered.connect(lambda: actions["import_pack"]())
    menu.addAction(a_import)
    menu_switch = menu.addMenu("切换宠物")
    if rebuild_switch:
        menu_switch.aboutToShow.connect(lambda: rebuild_switch(menu_switch))
    a_set = QAction("设置", menu)
    a_set.triggered.connect(lambda: actions["settings"]())
    menu.addAction(a_set)
    menu.addAction("普通 AI 对话记忆…").triggered.connect(lambda: actions["memory"]())
    storage = menu.addAction("本地存档与备份…")
    storage.triggered.connect(lambda: actions["storage"]())
    menu.addSeparator()
    a_share = QAction("把这只宠物打包分享…", menu)
    a_share.triggered.connect(lambda: actions["share_pack"]())
    menu.addAction(a_share)
    menu.addAction("缘缘 " + PREVIEW).setEnabled(False)
    a_upd = QAction("检查正式版更新", menu)
    a_upd.triggered.connect(lambda: actions["check_update"](True))
    menu.addAction(a_upd)
    menu.addSeparator()
    quit_act = menu.addAction("退出")
    quit_act.triggered.connect(app.quit)
    tray.setContextMenu(menu)
    tray.show()
    return tray, {"storage": storage, "center": center, "silent": a_silent, "focus": a_focus, "pause": a_pause, "menu": menu, "reminders": reminder_refs}


def main(argv: list[str]) -> int:
    # 冻结版（--windowed）stdout 编码是 ANSI，中文打印会崩：强制 UTF-8 + 容错替换
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    app = QApplication([sys.argv[0], *argv])
    app.setApplicationName("缘缘桌宠")
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(_tray_icon_pixmap()))
    app.setQuitOnLastWindowClosed(False)
    folder = PROJ_ROOT / "data"
    smoke = any(arg.split("=")[0] == "--smoke" for arg in argv)
    while True:
        try:
            (folder / "logs").mkdir(parents=True, exist_ok=True)
            if FROZEN or PROJ_ROOT != SOURCE_ROOT:
                bundled = Path(getattr(sys, "_MEIPASS", SOURCE_ROOT)) / "pets"
                install_pets(bundled, PROJ_ROOT / "pets")
            log_path = folder / "logs" / f"app-{datetime.date.today():%Y%m%d}.log"
            log_file = open(log_path, "a", encoding="utf-8", buffering=1)
            break
        except OSError as exc:
            if smoke or not StorageDialog(folder, error=exc).exec():
                return 1
    old = sys.stdout, sys.stderr, sys.excepthook
    try:
        return _run(argv, app, log_file)
    except (OSError, sqlite3.Error) as exc:
        if not smoke:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(None, "缘缘 · 启动未完成", storage_message(exc) + "处理后请重新启动。")
        return 1
    finally:
        sys.stdout, sys.stderr, sys.excepthook = old
        log_file.close()


def _run(argv, app, log_file):
    parser = argparse.ArgumentParser(description="缘缘桌宠")
    default_pack = PROJ_ROOT / "pets"
    packs = [f.parent for f in default_pack.glob("*/manifest.json") if f.is_file()]
    config_path = PROJ_ROOT / "data" / "config.json"
    ui = load_config(config_path).get("ui") or {}
    parser.add_argument("--pack", type=Path, default=_default_pack(packs, ui),
                        help="宠物包目录（首次默认缘缘 · 奶油卷毛，之后记住选择）")
    parser.add_argument("--smoke", type=float, default=0.0,
                        help="冒烟测试：运行 N 秒后自动退出并截图")
    parser.add_argument("--fast-life", type=float, default=1.0,
                        help="养成时间倍速（调试/验收用，1 = 正常速度）")
    parser.add_argument("--test-chat", type=str, default=None,
                        help="启动 5 秒后自动发送一句话（验收对话链路用）")
    parser.add_argument("--demo", action="store_true",
                        help="演示编排模式：定时触发互动（配合 --smoke N 供录屏）")
    args = parser.parse_args(argv)

    # ---- 稳定性基建（T5.2）：文件日志 / 全局异常钩子 / 单实例锁 ----
    class _Tee:
        def __init__(self, *streams):
            self._streams = streams

        def write(self, s):
            for st in self._streams:
                try:
                    st.write(s)
                except Exception:
                    pass

        def flush(self):
            for st in self._streams:
                try:
                    st.flush()
                except Exception:
                    pass

    sys.stdout = _Tee(sys.stdout, log_file)
    sys.stderr = _Tee(sys.stderr, log_file)
    last_warning = -float("inf")

    def exception_hook(tp, val, tb):
        nonlocal last_warning
        if isinstance(val, (sqlite3.Error, OSError)):
            now = time.monotonic()
            if now - last_warning > 60:
                last_warning = now
                sys.stderr.write("[存档] " + storage_message(val) + "\n")
            return
        sys.stderr.write("".join(traceback.format_exception(tp, val, tb)) + "\n")

    sys.excepthook = exception_hook

    lock = QLockFile(str(PROJ_ROOT / "data" / "yuanyuan.lock"))
    while not lock.tryLock(200):
        # 仅向持锁的进程发出无内容的召回请求，其他配置和新进程不接收。
        valid, pid, _, _ = lock.getLockInfo()
        if valid and pid > 0 and not args.smoke:
            if other_copy(pid):
                explain_switch(PREVIEW)
                return 0
            try:
                (PROJ_ROOT / "data" / f".recall-{pid}").touch(exist_ok=False)
            except FileExistsError:
                pass  # 合并连续双击
            except OSError:
                print("无法请求召回，请从系统托盘打开缘缘。")
                return 1
            print("已请求正在运行的缘缘回到当前屏幕。")
            return 0
        if args.smoke:
            return 1
        error = PermissionError() if lock.error() == QLockFile.LockError.PermissionError else OSError()
        if not StorageDialog(PROJ_ROOT / "data", error=error).exec():
            return 1

    if args.pack is None:
        print("pets/ 下没有宠物包。先运行 scripts/make_demo_pack.py 生成示例包。")
        return 1

    try:
        pack: PetPack = load_pack(args.pack)
    except PackError as e:
        print(f"❌ 宠物包加载失败：{e}")
        return 1
    save = open_save(PROJ_ROOT / "data" / f"pet-{pack.name}.db", args.smoke)
    if save is None:
        return 1
    interrupted = save.get("session_open") is True
    if interrupted:
        print("[存档] 已检查上次中断的会话", flush=True)
    save.set("session_open", True)
    # 记住这只宠物（P0-1）
    try:
        _remember_pack(config_path, pack.path.name, (default_pack / SILK_PACK) in packs)
    except OSError as e:
        print(f"⚠ 记不住上次宠物（{e}）", flush=True)
    print(pack.summary())
    for w in pack.warnings:
        print(f"⚠ {w}")

    evolution = Evolution(pack, save)
    size_key = _size_key(pack.path.name)
    saved_scale = save.get(size_key)
    if type(saved_scale) in (int, float) and .2 <= saved_scale <= 1:
        pack.scale = saved_scale
    schedule = ScheduleEngine(save, set(pack.states))  # X1 作息还原
    print(f"[养成] {evolution.summary()}（第 {evolution.day_count()} 天 / 连续 {evolution.streak} 天）"
          + (" · 作息还原已启用" if schedule.enabled else ""))

    # AI 层（T4.1）：配置缺失时优雅降级；holder 支持设置界面热替换
    try:
        cfg = load_ai_config(PROJ_ROOT / "data" / "config.json")
    except AIError as e:
        print(f"[AI] {e}")
        cfg = None
    ai_holder: dict = {"cfg": cfg, "provider": None}
    def _bump_usage(tokens: int) -> None:
        usage_key = f"ai_usage_{time.strftime('%Y%m')}"
        used = int(save.get(usage_key, 0) or 0)
        save.set(usage_key, used + tokens)
        print(f"[AI] tokens +{tokens}（本月 {used + tokens:,}）", flush=True)

    def _within_budget() -> bool:
        cfg = ai_holder["cfg"]
        if cfg is None:
            return True  # 无 AI 配置时由调用方拦截，这里不影响
        used = int(save.get(f"ai_usage_{time.strftime('%Y%m')}", 0) or 0)
        return used < int(cfg["monthly_token_budget"])

    class SessionProvider(Provider):
        """所有自动请求与用户对话共用额度，连接测试除外。"""

        def chat(self, messages, **kwargs):
            if self is not ai_holder["provider"]:
                raise AIError("AI 配置已更改，请重新发送")
            if not _within_budget():
                raise AIError("本月额度已用完，下个月再聊吧")
            reply, tokens = super().chat(messages, **kwargs)
            _bump_usage(tokens)
            return reply, tokens

    if ai_holder["cfg"]:
        try:
            ai_holder["provider"] = SessionProvider(ai_holder["cfg"])
        except AIError as e:
            print(f"[AI] {e}")
    if ai_holder["provider"]:
        print(f"[AI] 已接入 {ai_holder['provider'].model}（月度额度 {int(ai_holder['cfg']['monthly_token_budget']):,} tokens）")
    else:
        print("[AI] 未配置，可用本地口令")

    # 素材（T5.1 内存优化）：不再常驻原始帧副本，重建时直接从磁盘读
    supports_outfit = pack.path.name == RIG and all(
        name in pack.states and len(pack.states[name].frame_paths) == len(poses)
        for name, poses in POSES.items())
    outfit = Outfit.read(save) if supports_outfit else Outfit()
    wardrobe = None
    workshop = None
    corner_dialog = None
    diary = None

    def build_scaled(multiplier: float, look: Outfit) -> dict:
        result = {}
        for name, st in pack.states.items():
            frames = []
            for index, p in enumerate(st.frame_paths):
                pm = decorate(QPixmap(str(p)), name, index, look)
                dpr = 2 if any(s.devicePixelRatio() > 1 for s in app.screens()) else 1
                scaled = pm.scaled(max(1, round(pm.width() * multiplier) * dpr),
                                   max(1, round(pm.height() * multiplier) * dpr),
                                   Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
                scaled.setDevicePixelRatio(dpr)
                if supports_outfit and name in ("idle", "run", "walk", "rise"):
                    carried = carry_frame(pm, name, index).scaled(
                        scaled.size(), transformMode=Qt.TransformationMode.SmoothTransformation)
                    carried.setDevicePixelRatio(dpr)
                    result.setdefault("carry_"+name, []).append(carried)
                if supports_outfit and name == "eat":
                    for kind in ("food", "water"):
                        for full in (True, False):
                            variant = meal_frame(pm, kind, index*1.6, full=full).scaled(
                                scaled.size(), transformMode=Qt.TransformationMode.SmoothTransformation)
                            variant.setDevicePixelRatio(dpr)
                            result.setdefault(kind if full else "empty_"+kind, []).append(variant)
                frames.append(scaled)
            result[name] = frames
        return result

    sm = StateMachine(pack, build_scaled(pack.scale * evolution.stage_scale(), outfit), evolution.as_dict)
    _t0 = time.monotonic()
    sm.state_changed.connect(
        lambda old, new: print(f"[状态] +{time.monotonic() - _t0:6.1f}s {old} → {new}", flush=True)
    )

    tray_holder: dict = {}
    silent = {"on": False}
    fullscreen = {"on": False}
    focus = FocusTimer(save.get("focus_duration", 1500))
    focus.restore(save.get("focus_session"), focus.now())
    pending_focus = focus.pending_notice(save, focus.now())
    sm.focus = focus  # 专注时引擎抑制自动行为（安静陪坐）
    calendar_watch = CalendarWatch(PROJ_ROOT / "data", save=save)

    def apply_stage_scale() -> None:
        sm.pixmaps = build_scaled(pack.scale * evolution.stage_scale(), outfit)
        sizes = [pm.deviceIndependentSize() for frames in sm.pixmaps.values() for pm in frames]
        window.apply_size(math.ceil(max(z.width() for z in sizes)), math.ceil(max(z.height() for z in sizes)))
        import gc
        gc.collect()  # P2-3：立即回收被替换的旧帧集，压平 RSS 高水位

    # AI 对话（T4.2/T4.3/T4.4/T4.6）：气泡 + 异步线程 + 长度护栏
    bubble = Bubble()
    chat_input = ChatInput()
    chat_window = ChatWindow(pack.name)  # P1-2 独立聊天窗（send_chat 定义后再连接信号）
    chat_q: queue.Queue = queue.Queue()
    chat_epoch = 0

    ai_lock = threading.Lock()
    shared = None
    listening = Listening()
    checkin = CheckIn(save) if supports_outfit else None
    continuity = Continuity(evolution, checkin.clock) if checkin else None
    company = QuietCompany() if checkin else None
    sm.quiet_company = company
    mood_card = False

    def is_quiet():
        return bool(company and company.active(time.monotonic()))

    def quiet_company(on, minutes=30):
        company.manual(on, time.monotonic(), minutes)
        if on:
            reactions.stop()
            visits.cancel()
            if window.corner.asking or window.corner.trip == "request":
                window.corner.cancel_trip()
        elif sm.current == "dozy" and not focus.on:
            sm.force("idle")

    private = False
    reactions = None
    preview = None
    private_results = queue.Queue()

    def end_sharing():
        nonlocal shared
        if shared is not None:
            listening.clear()
            reactions.stop()
            shared.cancel()
            chat_window.edit.clear()
            shared = None

    def refresh_recall(*, reset=False):
        nonlocal preview
        journal = evolution.journal
        if not supports_outfit or journal is None:
            return
        provider = ai_holder["provider"]
        hint = shared_hint(journal)
        current = (provider, datetime.date.today(), journal.enabled, hint)
        if shared and (reset or current != preview or not shared.valid()):
            end_sharing()
            reset = True
        if reset:
            listening.clear()
        if reset and chat_window.isVisible() and not private:
            chat_window.load_history(pet_memory.history_rows(save))
            chat_window.append("pet", "回忆已收起。普通 AI 对话会保存到聊天历史。")
        preview = current
        chat_window.set_destination(destination(provider))
        chat_window.set_recall(hint, journal.enabled, shared is not None)

    def set_sharing(on):
        nonlocal shared
        if private:
            return
        if not on:
            refresh_recall(reset=True)
            show_checkin()
            return
        seen = preview
        refresh_recall()
        if shared or not chat_window.isVisible() or not preview or seen != preview:
            return
        provider, _, enabled, hint = preview
        if enabled and hint and destination(provider) and chat_window.share_btn.isVisible():
            reactions.stop()
            listening.clear()
            checkin.leave()
            shared = SharedChat(provider, hint)
            show_checkin()
            threading.Thread(target=shared_worker, args=(shared,), daemon=True).start()
            chat_window.view.clear()
            chat_window.append("pet", "这次只带上你刚才看到的提示。想聊点什么？")
            refresh_recall()

    def set_private(on):
        nonlocal private, chat_epoch
        chat_epoch += 1
        end_sharing()
        listening.clear()
        reactions.stop()
        checkin.leave()
        continuity.leave()
        private = on
        refresh_recall()
        chat_window.details_btn.setChecked(False)
        chat_window.set_online(ai_holder["provider"] is not None)
        chat_window.view.clear()
        if on:
            chat_window.append("pet", "我在。今天发生了什么？你可以慢慢说，也可以只让我陪一会儿。")
        else:
            chat_window.edit.clear()
            if chat_window.isVisible():
                chat_window.load_history(pet_memory.history_rows(save))
        chat_window.edit.setFocus()
        show_checkin()

    def show_checkin(*_, switch=False):
        nonlocal mood_card
        w = chat_window
        if not checkin:
            return
        checkin.expire()
        item = checkin.offer or checkin.item
        card = continuity.card()
        if shared or w.details_btn.isChecked() or not (item or checkin.failed or card):
            w.care.hide()
            return
        both = bool(card and (item or checkin.failed))
        w.care_next.setVisible(both)
        if switch and both:
            mood_card = not mood_card
        elif not both:
            mood_card = bool(card)
        elif checkin.offer:
            mood_card = False
        elif continuity.care.offer:
            mood_card = True
        if mood_card:
            line, yes, no = card
        elif checkin.failed:
            line = "存档写入或读取失败，本次暂停关心。请检查存档并重试清除。"
            yes, no = "", "重试清除"
        elif checkin.offer:
            day = item["day"][5:].replace("-", "/")
            line = f"{day} 17 点后，想让我问问{LABELS[item['kind']]}吗？本机只记类别、日期和问候状态，当晚过期。"
            yes, no = "好，就这一次", "不用啦"
        elif checkin.ready():
            line = "昨天那件事，想聊聊吗？点「本机聊聊」再说，内容只留在这里。"
            yes, no = "本机聊聊", "跳过并忘记"
        else:
            line = f"约好啦，{item['day'][5:].replace('-', '/')} 17 点后，等你回来聊两句。"
            yes, no = "", "取消约定"
        w.care_text.setText(line)
        w.care_yes.setText(yes)
        w.care_yes.setVisible(bool(yes))
        w.care_no.setText(no)
        w.care.show()

    def ask_local():
        if shared or not continuity.care.ready():
            show_checkin()
            return
        chat_window.private_btn.setChecked(True)
        if not chat_window.isVisible():
            chat_window.showNormal()
            chat_window.raise_()
            chat_window.activateWindow()
            chat_window.edit.setFocus()
        question = continuity.question()
        if question:
            chat_window.append("pet", question)
        show_checkin()

    def accept_checkin():
        if mood_card:
            if continuity.care.offer:
                continuity.care.confirm()
            elif continuity.care.ready():
                ask_local()
        elif checkin.offer:
            checkin.confirm()
        elif checkin.ready() and not shared:
            # Switch channels before showing anything specific, including the question.
            entering = not private
            chat_window.private_btn.setChecked(True)
            question = checkin.question()
            if question:
                if entering:
                    chat_window.view.clear()
                chat_window.append("pet", question + " 想说多少都可以。")
        show_checkin()

    def decline_checkin():
        if mood_card:
            continuity.declined = True
            if continuity.care.offer:
                continuity.care.leave()
            else:
                continuity.care.forget()
        elif checkin.item or checkin.failed:
            checkin.forget()
        else:
            checkin.leave()
        show_checkin()

    if supports_outfit:
        chat_window.care_next.clicked.connect(lambda: show_checkin(switch=True))
        chat_window.care_yes.clicked.connect(accept_checkin)
        chat_window.care_no.clicked.connect(decline_checkin)
        chat_window.details_btn.toggled.connect(show_checkin)
        chat_window.private_btn.show()
        chat_window.private_btn.toggled.connect(set_private)

    def chat_closed():
        if checkin:
            checkin.leave()
            continuity.leave()
            chat_window.care.hide()
        listening.clear()
        chat_window.private_btn.setChecked(False)
        end_sharing()
        chat_window.view.clear()

    chat_window.share_requested.connect(set_sharing)
    chat_window.closed.connect(chat_closed)

    def shared_worker(session):
        # One consumer per authorization keeps rapid follow-ups in send order.
        while (item := session.pending.get()) is not None and session.valid():
            text, follow_up = item
            success = False
            with ai_lock:
                try:
                    reply = session.reply(text)
                    success = True
                except AIError as exc:
                    reply = f"（{exc}。仍可在本地问我昨天玩了什么。）"
                except (sqlite3.Error, OSError):
                    reply = "（存档暂时不可用，请稍后重试。）"
                if reply and session.valid():
                    private_results.put((session, reply, follow_up, success))

    def build_system(*, include_memory=True) -> str:
        persona = (pack.personality or {}).get("prompt", "你是一只可爱的桌宠小狗。")
        return (f"{persona}\n当前状态：{evolution.stage}，饱食 {evolution.hunger:.0f}，"
                f"心情 {evolution.mood:.0f}，亲密度 {evolution.intimacy:.0f}，"
                f"你们已经陪伴 {evolution.day_count()} 天，连续陪伴 {evolution.streak} 天。"
                "用一两句话回复，像狗狗一样说话，可以偶尔提到当前状态。"
                + LISTEN_STYLE + (pet_memory.inject_block(save) if include_memory else ""))

    def build_messages(user_text: str) -> list[dict]:
        history = pet_memory.history_rows(save)
        return [{"role": "system", "content": build_system()}] + history[-6:] + \
               [{"role": "user", "content": user_text}]

    def _ai_chat(user_text: str, provider: Provider) -> str:
        if provider is not ai_holder["provider"]:
            return "（AI 配置已更改，请重新发送）"
        if not _within_budget():
            return "（这个月的脑力额度用完啦，下个月再聊…）"
        reply, _ = provider.chat(build_messages(user_text))
        history = pet_memory.history_rows(save)
        history += [{"role": "user", "content": user_text}, {"role": "assistant", "content": reply}]
        save.set("chat_history", history[-40:])
        if provider is ai_holder["provider"] and _within_budget():
            pet_memory.maintain(save, provider)  # P1-1：溢出段摘要为长期记忆
        return reply

    def send_chat(text: str, *, from_window=False) -> None:
        if from_window and not chat_window.isVisible():
            return
        if from_window and shared:
            refresh_recall()
            if not shared:
                chat_window.append("pet", "刚才的消息没有发送。")
                return
        if reactions and reactions.in_place:
            reactions.stop()
        sm.note_interaction()
        if chat_window.isVisible():  # P1-2：窗口开着走窗口
            chat_window.append("user", text)
        kind = follow_up = None
        disclosure = False
        if from_window and checkin:
            command = text.strip(" 。！!～~")
            if command in ("我在忙", "我先忙一会儿", "安静陪我", "我忙完了", "恢复日常陪伴"):
                on = command not in ("我忙完了", "恢复日常陪伴")
                quiet_company(on)
                listening.clear()
                continuity.care.leave()
                checkin.leave()
                show_checkin()
                chat_window.append("pet", "好，我安静陪你半小时。忙完跟我说一声就好。" if on else "好呀，又能一起玩啦。")
                return
        if from_window and checkin and not shared:
            local = continuity.listen(text) if private else None
            if local:
                listening.clear()
                reactions.stop()
                show_checkin()
                chat_window.append("pet", local)
                return
            result = checkin.answer(text) if private else None
            cancelled = checkin.incoming(text)
            show_checkin()
            if result or cancelled:
                listening.clear()
                line, action = result or (cancelled, "stop")
                if action == "stop":
                    reactions.stop()
                else:
                    reactions.start(action)
                chat_window.append("pet", line)
                return
            disclosure = bool(checkin.offer)
            if disclosure and (private or not ai_holder["provider"]):
                listening.clear()
                reactions.stop()
                chat_window.append("pet", f"明天的{LABELS[checkin.offer['kind']]}，我给你加油！今晚也给自己留一点休息的时间吧。")
                return
        if from_window and reactions:
            reactions.clear_pending()
        if text.strip().startswith("记一下") or NOTE_VIEW_RE.search(text):
            listening.clear()
        if from_window and private and (text.strip().startswith("记一下") or NOTE_VIEW_RE.search(text)):
            msg = "倾诉中不会读写记事。需要记事时，请先结束倾诉。"
        elif text.strip().startswith("记一下"):
            msg = local_note_reply(save, text)
        elif NOTE_VIEW_RE.search(text):
            notes = pending_notes(save)
            if not notes:
                msg = "（现在没有待办的记事哦）"
            else:
                lines = [f"• {n['text']}" + (f"（{n['due']} 提醒）" if n.get("due") else "")
                         for n in notes[:8]]
                msg = "你的记事：\n" + "\n".join(lines)
        elif from_window and supports_outfit:
            msg = local_reply(evolution.journal, text)
            if msg is None and yesterday_ball_topic(text):
                msg = local_reply(evolution.journal, "昨天玩球了吗？")
            kind = cue(text, evolution.journal)
            line = ""
            if not msg and kind not in ("stop", "bring", "paw"):
                response = listening.respond(text, evolution.journal if private or not ai_holder["provider"] else None)
                if private and response.action == "cuddle":
                    continuity.suggest(text)
                    show_checkin()
                kind = response.action or kind
                line = response.line
                disclosure = disclosure or response.disclosure
            else:
                listening.clear()
            scene = scene_cue(text)
            if scene:
                reactions.stop()
                reactions.start(scene)
                if private or not ai_holder["provider"]:
                    msg = offline_line(scene, evolution.journal)
            elif kind == "stop":
                reactions.stop()
                if not disclosure or private or not ai_holder["provider"]:
                    msg = line or offline_line(kind, evolution.journal)
            elif kind:
                reactions.start(kind)
            elif shared and reactions.enabled and replay(text):
                # Only the user's request and the already authorized local memory
                # choose an action. Model output is always display-only.
                remembered = cue("昨天我们一起玩了什么？", evolution.journal)
                follow_up = reactions.anticipate(remembered)
            if (private or not ai_holder["provider"]) and msg is None:
                if line:
                    msg = line
                elif kind:
                    msg = offline_line(kind, evolution.journal)
                elif private:
                    msg = "嗯，我在听。你最想让我听到的是哪部分？"
        else:
            msg = None
        if msg is not None:
            if chat_window.isVisible():
                chat_window.append("pet", msg)
            else:
                bubble.show_text(msg, 20)
            return
        if private:
            return
        if from_window and shared:
            shared.pending.put((text, follow_up))
            return
        if ai_holder["provider"] is None:
            command = text.strip(" ！!。～~")
            choices = {"握手": ("shake", "给你爪爪！"), "玩球": ("play_ball", "我去追球啦！"),
                       "摸摸": ("pet", "再摸一下嘛。"), "散步": ("walk", "出发！"),
                       "晚安": ("home", "晚安，明天见。")}
            if command in choices:
                key, msg = choices[command]
                if key in ("walk", "home") or key in (pack.life_interactions or {}) or key == "pet":
                    actions[key]()
                    if supports_outfit and from_window:
                        msg = offline_line(key, evolution.journal)
                else:
                    msg = "我还没学会这个动作。"
            elif command in ("你好", "缘缘", "我回来了"):
                sm.force(pack.startup_state or pack.default_state, 3)
                msg = offline_line("hello", evolution.journal if supports_outfit and from_window else None)
            else:
                msg = "我现在只听得懂本地口令。试试「玩球」「握手」「散步」「晚安」或「记一下 买狗粮」。"
            if chat_window.isVisible():
                chat_window.append("pet", msg)
            else:
                bubble.show_text(msg, 8)
            return
        if not chat_window.isVisible():
            bubble.show_text("……", None)
        threading.Thread(target=_chat_worker, args=(text, ai_holder["provider"], chat_epoch, disclosure), daemon=True).start()

    chat_window.send_requested.connect(lambda text: send_chat(text, from_window=True))

    def _chat_worker(text: str, provider: Provider, epoch: int, disclosure: bool) -> None:
        with ai_lock:
            if epoch != chat_epoch:
                return
            try:
                reply = _ai_chat(text, provider)
                if not disclosure and provider is ai_holder["provider"] and _within_budget():
                    try:
                        note = extract_note(provider, text)
                    except AIError:
                        note = None
                    if note:
                        add_note(save, note)
                        due_s = f"，{note['due']} 提醒你" if note.get("due") else ""
                        reply += f"\n（记下啦：{note['text']}{due_s}）"
                chat_q.put((epoch, reply))
            except AIError as e:
                chat_q.put((epoch, f"（{e}）"))
            except (sqlite3.Error, OSError):
                chat_q.put((epoch, "本次对话未能完整保存，请检查存档。"))

    def blocked_speech():
        return (is_quiet() or (visits and visits.pace == "gesture") or private or shared
                or silent["on"] or fullscreen["on"] or focus.on
                or in_dnd(dnd_holder["cfg"], datetime.datetime.now()))

    def maybe_proactive(ev: str) -> None:
        """T4.5 主动搭话：特定感知事件低频触发，每日上限来自宠物包 personality.proactive"""
        if blocked_speech() or ai_holder["provider"] is None:
            return
        max_n = int((pack.personality or {}).get("proactive", {}).get("max_per_day", 5))
        key = f"proactive_{time.strftime('%Y%m%d')}"
        count = int(save.get(key, 0) or 0)
        if count >= max_n or random.random() > 0.4:  # 非加密用途：主动搭话的概率掷签
            return
        save.set(key, count + 1)
        context = "主人刚回到电脑前" if ev == "user_return" else "主人已经连续工作一个小时了"

        provider = ai_holder["provider"]

        epoch = chat_epoch

        def worker() -> None:
            if not ai_lock.acquire(blocking=False):
                return
            try:
                if provider is not ai_holder["provider"] or not _within_budget():
                    return
                msgs = [{"role": "system",
                         "content": build_system(include_memory=False) + f"\n现在{context}。主动说一句话（15 字内），不要提问。"}]
                if not blocked_speech():
                    reply, _ = provider.chat(msgs)
                    chat_q.put((epoch, reply, True))
            except AIError:
                pass
            finally:
                ai_lock.release()

        threading.Thread(target=worker, daemon=True).start()

    last_pat = -100.
    def on_head_pat():
        nonlocal last_pat
        now = time.monotonic()
        if now-last_pat < 1.7 and sm.current == "pet":
            sm.note_interaction()
            sm.force("pet", 1.65)
        else:
            on_interact("pet")
        last_pat = now

    def on_interact(iid: str, *, responding=False, delivered=False) -> bool:
        window.game.stop()
        bubble.hide()
        sm.note_interaction()  # 菜单交互重置闲置/睡觉计时
        try:
            result = evolution.do(iid, responding=responding)
        except (sqlite3.Error, OSError):
            bubble.show_text("互动没能保存，请检查存档。", 4)
            return False
        if result and result[0] == "__cooldown__":
            bubble.place_above(window.frameGeometry())
            bubble.show_text("（刚刚才做过啦，休息一下嘛）", 5)
            return False
        fetching = delivered or (iid == "play_ball" and result and result[0] == "play" and
                    not focus.on and window.play_fetch())
        if result and result[0] and not fetching:
            if iid == "feed" and window.corner:
                window.corner.manual_water = False
                window.corner.clear_meal()
            sm.force(result[0], result[1])
        if result and not fetching and pack.path.name.startswith("yuanyuan") and not focus.on:
            lines = {
                "feed": ("碗底也舔干净啦！", "再来一小口？"),
                "pet": ("嘿嘿，再摸摸耳朵嘛。", "最喜欢你啦！"),
                "play_ball": ("接住！这次换你扔。", "球球捡回来啦！"),
                "bath": ("别忘了帮我吹耳朵呀。", "洗完又是小白云啦！"),
                "shake": ("拉钩，明天也要一起玩。", "给你一只小爪爪。"),
            }
            if responding and iid == "shake":
                bubble.show_text("爪爪和你的手，又碰到一起啦！", 3)
            elif responding:
                bubble.show_text("好喜欢你摸摸我！" if evolution.intimacy < 40 else "最喜欢靠着你啦！", 3)
            elif iid in lines and iid != "pet":
                bubble.show_text(random.choice(lines[iid]), 2.6)
        stage = evolution.check_growth()
        if stage:
            print(f"[成长] 🎉 亲密度够了，缘缘进入「{stage}」！", flush=True)
            if not responding:
                sm.force(pack.startup_state or pack.default_state, 3.0)
            apply_stage_scale()  # 体型跟着长大（N4）
        print(f"[养成] {iid}: {evolution.summary()}", flush=True)
        refresh_tooltip()
        return bool(result)

    actions: dict = {key: (lambda k=key: on_interact(k)) for _, key in INTERACTION_MENU}

    def toggle_silent() -> None:
        nonlocal chat_epoch
        chat_epoch += 1
        silent["on"] = not silent["on"]
        if silent["on"]:
            window.hide()
            for sheet in QApplication.topLevelWidgets():
                if isinstance(sheet, (PaceDialog, MemoryDialog)):
                    sheet.reject()
            chat_window.hide()
            if wardrobe is not None:
                wardrobe.reject()
            if workshop is not None:
                workshop.reject()
            if corner_dialog is not None:
                corner_dialog.reject()
            if diary is not None:
                diary.reject()
            bubble.hide()
            panel.hide()
        else:
            window.restore_position()
            window.show()
        tray_refs["silent"].setText(("叫回来" if silent["on"] else "暂时隐藏") + HOTKEY)
        refresh_tooltip()
        print(f"[静默] {'开启：宠物隐藏，提醒暂停' if silent['on'] else '关闭'}", flush=True)

    def open_chat() -> None:
        if chat_window.isVisible():
            if chat_window.isMinimized():
                chat_window.showNormal()
            chat_window.raise_()
            chat_window.activateWindow()
            chat_window.edit.setFocus()
            return
        if reactions:
            reactions.show()
        refresh_recall()
        chat_window.set_online(ai_holder["provider"] is not None)
        chat_window.load_history(pet_memory.history_rows(save))
        if not ai_holder["provider"]:
            chat_window.append("pet", "我会握手、散步，也能帮你记事。试试“记一下 10分钟后 喝水”，到点我会提醒你。")
        show_checkin()
        chat_window.showNormal()
        chat_window.activateWindow()
        chat_window.raise_()
        chat_window.edit.setFocus()

    def commit_focus(before, now):
        try:
            save.set("focus_session", focus.snapshot())
        except (OSError, sqlite3.Error):
            focus.restore(before, now)
            panel.show_feedback("专注更改未保存，请检查存档。")
            return False
        sync_focus_label()
        refresh_tooltip()
        return True

    def toggle_focus() -> None:
        now = focus.now()
        before = focus.snapshot()
        if focus.on:
            if not focus.remaining_s(now):
                return
            focus.cancel()
            feedback = "提前结束，本轮未计入。"
        else:
            mins = int(focus.start(now) // 60)
            feedback = f"接下来 {mins} 分钟我安静陪你～"
        if not commit_focus(before, now):
            return
        if focus.on:
            window.game.stop()
            sm.force(pack.default_state)
        else:
            panel.show_feedback(feedback)
        if not silent["on"] and not panel.isVisible():
            bubble.place_above(window.frameGeometry())
            bubble.show_text(feedback, 5)

    def pause_focus() -> None:
        now = focus.now()
        before = focus.snapshot()
        if focus.paused:
            focus.resume(now)
        elif not focus.pause(now):
            return
        commit_focus(before, now)

    actions["pause_focus"] = pause_focus
    actions["toggle_silent"] = toggle_silent
    actions["chat"] = open_chat
    actions["toggle_focus"] = toggle_focus
    actions["head_pat"] = on_head_pat
    chat_input.send_requested.connect(send_chat)

    window = PetWindow(pack, sm, actions=actions, silent=silent, focus=focus)
    bubble.anchor = window
    actions["caught"] = lambda: bubble.show_text("球球捡回来啦！", 2.4)
    window.set_roaming(save.get("roaming", True))
    def follow_pet(_old, state):
        if state == "drag" or pack.states[state].speed:
            bubble.hide()
        elif bubble.isVisible():
            bubble.place_above(window.frameGeometry())

    sm.state_changed.connect(follow_pet)
    display = next((s for s in app.screens() if s.name() == save.get("screen")), app.primaryScreen())
    window.place_on(display)
    saved_x = save.get("pet_x")
    if type(saved_x) in (int, float) and -2**31 <= saved_x < 2**31:
        geo = display.availableGeometry()
        window.move(max(geo.left(), min(int(saved_x), geo.right()+1-window.width())), window.y())
    window.show()

    def set_roaming(enabled):
        save.set("roaming", enabled)
        window.set_roaming(enabled)

    def recall():
        panel.hide()
        bubble.hide()
        window.restore_position(app.screenAt(QCursor.pos()) or app.primaryScreen())
        if silent["on"]:
            toggle_silent()
        window.showNormal()
        window.raise_()

    def present():
        if silent["on"]:
            toggle_silent()
        bubble.hide()
        if window.corner and window.corner.visits:
            window.corner.visits.cancel()
        update_pending()
        panel.present()

    def wear(draft):
        nonlocal outfit
        frames = build_scaled(pack.scale * evolution.stage_scale(), draft)
        draft.write(save)
        outfit = draft
        sm.pixmaps = frames
        panel.dress(outfit)
        window.update()

    def open_workshop():
        nonlocal workshop
        if wardrobe is not None and wardrobe.isVisible():
            wardrobe.reject()
        if workshop is None or not workshop.isVisible():
            workshop = Workshop(pack, outfit, wear, save)
        workshop.showNormal()
        workshop.raise_()
        workshop.activateWindow()

    def open_wardrobe():
        nonlocal wardrobe
        if workshop is not None and workshop.isVisible():
            workshop.reject()
        if wardrobe is None or not wardrobe.isVisible():
            wardrobe = Wardrobe(pack, outfit, wear, save=save)
        wardrobe.show()
        wardrobe.raise_()
        wardrobe.activateWindow()

    def gesture(key):
        if silent["on"]:
            recall()
        if focus.on:
            bubble.show_text("专注结束后再一起玩吧。", 2)
        elif window.gait.route or not sm.play_gesture(key):
            bubble.show_text("等我坐好再试试吧。", 2)

    def privacy_changed():
        continuity.reload()
        if visits.local_question:
            visits.cancel()
        refresh_recall(reset=True)
        show_checkin()

    def open_memory():
        nonlocal chat_epoch
        if silent["on"]:
            recall()
        dialog = MemoryDialog(save, ai_lock)
        if dialog.exec():
            chat_epoch += 1
            if dialog.erase.isChecked():
                if not shared and not private:
                    chat_window.view.clear()
                bubble.hide()
                last_reply["text"] = None
        dialog.deleteLater()

    actions["memory"] = open_memory

    def open_pace():
        if silent["on"]:
            recall()

        def apply_pace(mode):
            save.set(PACE_KEY, mode)
            visits.pace = mode
            visits.cancel()
            if mode == "gesture" and (window.corner.asking or window.corner.trip == "request"):
                window.corner.cancel_trip()

        def replay_yesterday(kind):
            if (focus.on or silent["on"] or fullscreen["on"] or window.ball.isVisible()
                    or encore(evolution.journal)[0] != kind):
                return False
            return on_interact(kind)

        dialog = PaceDialog(panel.hero, evolution.journal, visits.pace, apply_pace,
                            quiet_company, is_quiet, replay_yesterday, PREVIEW)
        dialog.exec()
        dialog.deleteLater()

    def open_journal():
        nonlocal diary
        if silent["on"]:
            recall()
        if window.corner.visits:
            window.corner.visits.cancel()
        if diary is None:
            diary = JournalDialog(evolution, sm)
            diary.privacy_changed.connect(privacy_changed)
        diary.open_page()

    def remember_stroke():
        try:
            evolution.stroke()
        except (sqlite3.Error, OSError):
            if not silent["on"] and not focus.on:
                bubble.show_text("这次轻抚没记下来，请检查存档。", 3)

    def open_corner():
        nonlocal corner_dialog
        if corner_dialog is None or not corner_dialog.isVisible():
            corner_dialog = CornerDialog(window.corner, outfit)
        corner_dialog.show()
        corner_dialog.raise_()
        corner_dialog.activateWindow()

    def drink():
        if focus.on or silent["on"]:
            return
        try:
            if evolution.consume("water", manual=True):
                sm.note_interaction()
                sm.force("eat", 3)
                window.corner.clear_meal()
                window.corner.manual_water = True
                return
            message = "刚喝饱啦！"
        except (sqlite3.Error, OSError):
            message = "补水未保存，请检查存档。"
        bubble.place_above(window.frameGeometry())
        bubble.show_text(message, 3)

    def dismiss_request(kind):
        if bubble._label.text() == REQUESTS[kind]:
            bubble.hide()

    if supports_outfit:
        actions.update(request=lambda kind: bubble.show_text(REQUESTS[kind], 9),
                       dismiss_request=dismiss_request)
        sm.journal_source = lambda: evolution.journal
        sm.subtle_motion = save.get("subtle_motion.v1", True) is not False

        def set_subtle(enabled):
            sm.subtle_motion = enabled
            if diary is not None and diary.isVisible():
                diary.check_new()
            window.update()
            try:
                save.set("subtle_motion.v1", enabled)
            except (OSError, sqlite3.Error):
                if not silent["on"] and not fullscreen["on"] and not focus.on:
                    bubble.show_text("细微动作设置仅本次有效，请检查存档。", 4)

        def throw_ball():
            if not window.isVisible():
                recall()
            bubble.hide()
            if not window.game.prepare() and focus.on:
                bubble.show_text("专注结束后再一起玩吧。", 2)

        actions["throw"] = throw_ball
        actions["delivered"] = lambda: on_interact("play_ball", delivered=True)
        actions["available_gestures"] = sm.gestures
        actions.update(subtle_enabled=lambda: sm.subtle_motion, set_subtle=set_subtle)
        actions.update(pace=open_pace, journal=open_journal, stroke=remember_stroke, quiet=quiet_company, is_quiet=is_quiet)
        actions.update(drink=drink, wardrobe=open_wardrobe, workshop=open_workshop, gesture=gesture, corner=open_corner)
        def other_busy():
            return (panel.isVisible() or bubble.isVisible()
                    or (workshop is not None and workshop.isVisible())
                    or (wardrobe is not None and wardrobe.isVisible())
                    or (diary is not None and diary.isVisible())
                    or (corner_dialog is not None and corner_dialog.isVisible()))

        LivingCorner(window, save, lambda: fullscreen["on"],
                     lambda: chat_window.isVisible() or other_busy(), life=evolution)
    panel = CompanionPanel(window, evolution, actions, focus)
    if supports_outfit:
        panel.dress(outfit)
    actions.update(panel=present, recall=recall, roam=set_roaming, walk=window.take_walk, home=window.return_home,
                   quit=app.quit)
    sense_cfg = dict(pack.sense_cfg or {})
    overrides = save.get("reminders", {})
    defaults = sense_cfg.get("reminders") or {}
    def reminder_item(source, kind):
        value = source.get(kind) if isinstance(source, dict) else None
        return value if isinstance(value, dict) else {}

    sense_cfg["reminders"] = {k: {**reminder_item(defaults, k), **reminder_item(overrides, k)}
                              for k in ("water", "rest")}
    reminders = ReminderScheduler(sense_cfg, t0=focus.now())
    reminders.restore(overrides, focus.now())
    inbox = ReminderInbox(save, reminders, calendar_watch)
    inbox.persist()

    def persist_reminders(**changes):
        inbox.persist(**changes)
        update_pending()
        for key, act in tray_refs["reminders"].items():
            act.setChecked(reminders.is_enabled(key))

    def set_reminder(kind, enabled):
        before = reminders.items[kind].copy()
        reminders.set_enabled(kind, enabled, now=focus.now())
        try:
            persist_reminders()
        except (sqlite3.Error, OSError):
            reminders.items[kind] = before
            tray_refs["reminders"][kind].setChecked(before["enabled"])

    def respond(kind, snooze):
        if reminders.is_enabled(kind):
            act_on_item(kind, snooze)
            delay = math.ceil((reminders.items[kind]["next"] - focus.now()) / 60)
            label = "喝水" if kind == "water" else "起身"
            message = f"{delay:g} 分钟后提醒你{label}。"
            if panel.isVisible():
                panel.show_feedback(message)
            elif not silent["on"] and not fullscreen["on"]:
                bubble.show_text(message, 4)

    actions["respond"] = respond
    actions["reminder"] = set_reminder

    def rebuild_switch_menu(menu_switch):
        menu_switch.clear()
        pets_dir = PROJ_ROOT / "pets"
        current = window.pack.path.name
        for p in sorted(pets_dir.iterdir()) if pets_dir.is_dir() else []:
            if not (p / "manifest.json").is_file():
                continue
            caption = PACK_LABELS.get(p.name, p.name)
            act = menu_switch.addAction(caption + ("（当前）" if p.name == current else ""))
            if p.name == current:
                act.setEnabled(False)
            else:
                act.triggered.connect(lambda _=False, n=p.name: switch_to(n))

    tray, tray_refs = _make_tray(app, actions, reminders, rebuild_switch_menu)
    tray_holder["tray"] = tray
    low_space = space_warning(save.path.parent)

    def storage_status():
        problem = save.problem or low_space
        text = "存档需要检查" if problem else "上次退出中断，已重载" if interrupted else ""
        tray_refs["storage"].setText((text or "本地存档与备份") + "…")
        window.storage_badge.setVisible(bool(text))
        window.storage_badge.setToolTip(text + " · 点击查看本地存档")

    def show_storage():
        nonlocal interrupted, low_space
        StorageDialog(save.path.parent, save=save, interrupted=interrupted).exec()
        interrupted = False
        low_space = space_warning(save.path.parent)
        storage_status()

    actions["storage"] = show_storage
    storage_status()

    def sync_focus_label():
        tray_refs["pause"].setVisible(focus.on)
        tray_refs["focus"].setText("结束本轮专注" if focus.on else f"开始专注 ({int(focus.duration//60)} 分钟)")
        if focus.on:
            action = "继续专注" if focus.paused else "暂停专注"
            tray_refs["pause"].setText(f"{action} · 剩余 {focus.clock(focus.now())}")
        if panel.isVisible():
            panel.refresh()

    tray_refs["menu"].aboutToShow.connect(sync_focus_label)
    sync_focus_label()

    # ---- 设置界面（T5.3）：全部配置保存即生效 ----
    def save_ai_cfg(cfg: dict) -> None:
        if shared:
            refresh_recall(reset=True)
        if cfg.get("environment"):
            return
        save_section(PROJ_ROOT / "data" / "config.json", "ai", cfg)  # 按节合并，不清掉 ui/dnd
        ai_holder["cfg"] = cfg
        if not cfg.get("api_key"):
            ai_holder["provider"] = None
            return
        try:
            ai_holder["provider"] = SessionProvider(cfg)
            print(f"[AI] 配置已更新：{cfg['model']}", flush=True)
        except AIError as e:
            ai_holder["provider"] = None
            print(f"⚠ AI 配置无效：{e}", flush=True)

    def settings_ai_cfg():
        if "YUANYUAN_AI_API_KEY" in os.environ:
            return ai_holder["cfg"] or {"environment": True}
        return ai_holder["cfg"] or load_config(config_path).get("ai")

    def apply_scale(scale: float) -> None:
        save.set(size_key, scale)
        pack.scale = scale
        apply_stage_scale()

    actions["resize_pet"] = apply_scale

    if getattr(sys, "frozen", False):
        autostart_cmd = f'"{sys.executable}"'
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        autostart_cmd = f'"{pythonw if pythonw.is_file() else sys.executable}" "{SOURCE_ROOT / "main.py"}"'

    def persist_settings() -> None:
        listening.clear()
        refresh_recall(reset=shared is not None)
        chat_window.set_online(ai_holder["provider"] is not None)
        persist_reminders(focus_duration=focus.duration)
        sync_focus_label()

    def open_settings() -> None:
        ctx = {
            "persist_settings": persist_settings,
            "ai_cfg": settings_ai_cfg,
            "save_ai_cfg": save_ai_cfg,
            "reminders": reminders,
            "now": focus.now,
            "get_focus_min": lambda: int(focus.duration // 60),
            "set_focus_min": lambda m: setattr(focus, "duration", m * 60),
            "get_scale": lambda: pack.scale,
            "apply_scale": apply_scale,
            "get_autostart": lambda: get_autostart(autostart_cmd),
            "set_autostart": lambda enabled: set_autostart(enabled, autostart_cmd),
            "open_memory": open_memory,
            "get_schedule": lambda: {"enabled": schedule.enabled, "entries": schedule.entries},
            "save_schedule": lambda data: (save.set("schedule", data), schedule.reload()),
            "get_dnd": lambda: load_config(PROJ_ROOT / "data" / "config.json").get("dnd") or {},
            "save_dnd": lambda data: (save_section(PROJ_ROOT / "data" / "config.json", "dnd", data),
                                      dnd_holder.__setitem__("cfg", data)),
            "pack_states": sorted(pack.states),
        }
        dialog = SettingsDialog(ctx)
        dialog.exec()
        refresh_tooltip()

    def import_pack_dialog() -> None:
        from PyQt6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(window, "选择宠物包 zip", str(PROJ_ROOT), "宠物包 (*.zip)")
        if not path:
            return
        try:
            name, warns = import_pack_zip(path, PROJ_ROOT / "pets")
        except (PackImportError, PackError) as e:
            bubble.place_above(window.frameGeometry())
            bubble.show_text(f"（导入失败：{e}）", 10)
            print(f"[导入] 失败：{e}", flush=True)
            return
        msg = f"「{name}」导入成功！托盘 → 切换宠物 可让她上场"
        for w in warns:
            msg += f"\n⚠ {w}"
        bubble.place_above(window.frameGeometry())
        bubble.show_text(msg, 12)
        print(f"[导入] 成功：{name}（{path}）", flush=True)

    def switch_to(name: str) -> None:
        """切换宠物：拉起新实例（带 --pack）后自己退出"""
        save.set("pet_x", window.x())  # 位置留给下一只（P0-1）
        if getattr(sys, "frozen", False):
            exe, args = sys.executable, ["--pack", str(PROJ_ROOT / "pets" / name)]
        else:
            exe = sys.executable
            args = [str(SOURCE_ROOT / "main.py"), "--pack", str(PROJ_ROOT / "pets" / name)]
        lock.unlock()
        if QProcess.startDetached(exe, args):
            QApplication.quit()
        else:
            lock.tryLock(200)
            bubble.show_text("没能切换宠物，稍后再试。", 5)

    def share_pack() -> None:  # P2-5：把当前宠物打包成 zip 分享
        from PyQt6.QtWidgets import QFileDialog
        default = Path.home() / "Desktop" / f"宠物包-{pack.path.name}.zip"
        path, _ = QFileDialog.getSaveFileName(window, "导出宠物包", str(default), "宠物包 (*.zip)")
        from yuanyuan.content.pack_export import export_pack_zip
        try:
            if not export_pack_zip(pack.path, path):
                return
        except (OSError, ValueError, RuntimeError) as e:
            bubble.show_text(f"（导出失败：{e}）", 8)
            return
        bubble.place_above(window.frameGeometry())
        bubble.show_text(f"（打包好啦：{Path(path).name}，发给朋友右键导入即可！）", 10)
        print(f"[导出] {path}", flush=True)

    def announce_release(title, body):
        if not silent["on"] and not fullscreen["on"] and not focus.on:
            tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 6000)

    release_check = ReleaseCheck(APP_VERSION, announce_release)

    def check_update(force=False):
        if force:
            release_check.start()

    recent = deque(maxlen=10)
    delivery_failed = False

    def quiet(wall):
        return (silent["on"] or fullscreen["on"] or focus.running
                or in_dnd(dnd_holder["cfg"], datetime.datetime.fromtimestamp(wall)))

    def send_summary(count, *, recovered=False):
        nonlocal delivery_failed
        prefix = "恢复提醒，" if recovered else ""
        message = f"{prefix}有 {count} 条提醒待处理，点击缘缘的数字角标查看。"
        try:
            tray.showMessage("缘缘提醒", message, QSystemTrayIcon.MessageIcon.Information, 10000)
        except (OSError, RuntimeError):
            delivery_failed = True
            print("[提醒] 系统通知不可用，已保留在提醒中心", flush=True)
            return "未能发送，待办仍在。请检查系统通知权限后重试。"
        delivery_failed = False
        return "已请求发送数量摘要。未看到横幅？请检查系统通知和专注模式。"

    def resend_summary():
        if quiet(focus.now()):
            return "当前处于静默、专注、全屏或免打扰时段，解除后可重发。"
        count = update_pending()
        return send_summary(count) if count else "目前没有待处理提醒。"


    def update_pending():
        nonlocal delivery_failed
        count = sum(not row[4] for row in inbox.rows())
        if not count:
            delivery_failed = False
        window.set_pending(count)
        title = f"提醒中心 · {count} 条待处理" if count else "提醒中心…"
        missing = inbox.missing_work_year(datetime.datetime.fromtimestamp(focus.now()).date())
        pending = inbox.updates.visible(inbox.work, focus.now())
        if pending:
            title += " · 工作日历有更新"
        elif missing:
            title += f" · {missing} 年日历待补充"
        tray_refs["center"].setText(title)
        button = panel.buttons["recent"]
        button.setVisible(True)
        now = focus.now()
        horizon = focus.end if focus.running else now + (focus.remaining_s(now) if focus.paused else focus.duration)
        near = sum(now < row[3] <= horizon for row in inbox.upcoming())
        label = f"提醒 · {count}" if count else "提醒中心"
        if near and not count:
            label = f"将到点 · {near}"
            title += f" · 本轮专注时段内有 {near} 条排期，点此查看"
        button.setText(label)
        button.setToolTip(title)
        button.setAccessibleName(title)
        return count

    def act_on_item(key, later):
        inbox.respond(key, later, focus.now())
        update_pending()

    def open_notes():
        ctx = {"get_notes": lambda: pending_notes(save), "inbox": inbox,
               "now": focus.now, "changed": update_pending, "clear_recent": recent.clear}
        NotesDialog(ctx).exec()

    def test_notification():
        try:
            tray.showMessage("缘缘 · 测试通知", "如果你看到了这条消息，说明本次横幅可见。",
                             QSystemTrayIcon.MessageIcon.Information, 6000)
        except (OSError, RuntimeError):
            return "系统通知不可用。请检查系统设置中的通知权限，待办仍会保留。"
        return "没看到横幅？请检查系统设置中的通知权限和专注模式。"

    def open_recent():
        current = QApplication.activeModalWidget()
        if current is not None:
            current.raise_()
            current.activateWindow()
            return
        panel.hide()
        calendar_watch.refresh(focus.now())
        dialog = ReminderDialog(inbox, recent, update_pending, focus.now, test_notification,
                                resend_summary=resend_summary)
        if delivery_failed:
            dialog.hint.setText("上次系统通知未能发出，待办仍在。可重发数量摘要。")
        if not any(not r[4] for r in dialog.previous) and dialog.agenda:
            dialog.tabs.setCurrentIndex(5)
        if dialog.exec():
            open_notes()

    actions["recent"] = open_recent
    tray.messageClicked.connect(open_recent)
    tray_refs["menu"].aboutToShow.connect(update_pending)
    update_pending()
    actions["notes"] = open_notes
    actions["share_pack"] = share_pack
    actions["check_update"] = check_update
    actions["settings"] = open_settings
    actions["import_pack"] = import_pack_dialog

    def refresh_tooltip() -> None:
        tip = (f"{pack.name} · {evolution.stage} · 第 {evolution.day_count()} 天 / 连续 {evolution.streak} 天\n"
               f"饱食 {evolution.hunger:.0f} · 水分 {evolution.hydration:.0f} · 心情 {evolution.mood:.0f} · 亲密度 {evolution.intimacy:.0f}")
        if focus.paused:
            tip += f"\n专注已暂停 · 剩余 {focus.clock(focus.now())}"
        elif focus.running:
            tip += f"\n专注至 {time.strftime('%H:%M', time.localtime(focus.end))}"
        if silent.get("on"):
            tip += "\n静默中"
        if ai_holder["provider"]:
            tip += f"\nAI：{ai_holder['provider'].model}"
        tray.setToolTip(tip + " · " + PREVIEW)

    refresh_tooltip()
    print(f"[缘缘] 「{pack.name}」v{PREVIEW} 已上桌：拖拽 / 双击互动 / 右键面板", flush=True)
    if not save.get("introduced_13", False) and not args.smoke:
        def welcome():
            if sm.current == "idle" and not blocked_speech() and not panel.isVisible() and not bubble.isVisible():
                bubble.show_text("摸摸头，双击去散步，右键调大小。", 5)
                save.set("introduced_13", True)
        QTimer.singleShot(2400, welcome)

    # 感知层（T3）
    raw_q: queue.Queue = queue.Queue()
    try:
        hooks = None if args.smoke else start_hooks(raw_q)
        if hooks:
            print("[感知] 系统空闲计时" if sys.platform == "darwin" else "[感知] 键鼠及热键已启动", flush=True)
    except Exception as e:
        hooks = None
        print(f"⚠ 键鼠监听启动失败（{e}），静默热键不可用，计时提醒仍生效", flush=True)
    aggregator = SenseAggregator(t0=time.monotonic())
    poller = ForegroundPoller()
    last_reply = {"text": None}
    dnd_holder = {"cfg": load_config(PROJ_ROOT / "data" / "config.json").get("dnd")}  # P0-3 免打扰

    def quiet_for_visits():
        return (is_quiet() or in_dnd(dnd_holder["cfg"], datetime.datetime.now())
                or QApplication.activeModalWidget() is not None
                or QApplication.activePopupWidget() is not None)

    def dismiss_visit(line):
        if bubble._label.text() == line:
            bubble.hide()

    visits = None
    if supports_outfit:
        visits = Visits(window.corner, quiet_for_visits, lambda message: bubble.show_text(message, 11),
                        dismiss_visit, lambda kind: on_interact(
                            {"bring": "play_ball", "paw": "shake"}.get(kind, "pet"), responding=True))
        reactions = ChatReactions(visits, chat_window, other_busy)
    next_presence = 0.
    retry_after = 0.

    if visits:
        visits.checkin = checkin.welcome
        visits.continuity = continuity
        visits.open_local = ask_local

    def sense_tick() -> None:
        nonlocal pending_focus, retry_after, next_presence
        now = time.monotonic()
        if hooks is not None:
            moved = hooks["last_move"]()
            if moved > aggregator.last_move_seen:
                aggregator.last_move_seen = moved
                aggregator.feed("move", moved)
            try:
                while True:
                    kind, t = raw_q.get_nowait()
                    if kind == "hotkey_silent":
                        toggle_silent()
                        continue
                    aggregator.feed(kind, t)
            except queue.Empty:
                pass
        if checkin and (checkin.offer or checkin.item or continuity.care.offer or continuity.care.item):
            # Expire even while closed. Repaint only on a time boundary.
            instant = checkin.clock()
            hour = (instant.date(), instant.hour)
            if getattr(sense_tick, "care_hour", None) != hour:
                sense_tick.care_hour = hour
                checkin.expire()
                continuity.care.expire()
                if chat_window.isVisible():
                    show_checkin()
        if chat_window.isVisible() and supports_outfit:
            listening.expire()
            reactions.check_pending()
            state = (evolution.journal, datetime.date.today())
            if getattr(sense_tick, "last_journal", None) != state:
                sense_tick.last_journal = state
                refresh_recall()
        try:
            while True:
                session, answer, follow_up, success = private_results.get_nowait()
                if session is shared and session.valid() and chat_window.isVisible():
                    chat_window.append("pet", answer)
                    reactions.resolve(follow_up, success)
        except queue.Empty:
            pass
        try:
            while True:
                epoch, reply, *proactive = chat_q.get_nowait()
                if proactive and blocked_speech():
                    continue
                if epoch != chat_epoch or shared:
                    continue
                last_reply["text"] = reply
                if chat_window.isVisible():
                    chat_window.append("pet", reply)
                elif not silent["on"]:
                    bubble.show_text(reply, 15)
        except queue.Empty:
            pass
        hwnd, changed = poller.poll()
        fullscreen["on"] = poller.is_fullscreen(hwnd)
        if changed:
            aggregator.set_foreground_changed(now)
        if visits and not args.smoke and now >= next_presence:
            next_presence = now + 1
            settings = window.corner.settings
            enabled = settings.mode != "off" and (settings.visits or settings.welcome)
            idle = idle_seconds() if enabled else None
            company.observe(idle, now)
            visits.observe(idle, now)
        for ev in aggregator.poll(now):
            # The local welcome also handles a sleeping pet. Never greet twice
            # or forward that presence event to the proactive chat provider.
            if visits and ev == "user_return":
                continue
            sm.on_sense(ev)
            if ev in ("user_return", "work_marathon"):
                maybe_proactive(ev)
        # 感知与动画仍使用单调时钟。计时、提醒统一按真实截止时间处理。
        wall = focus.now()
        now_dt = datetime.datetime.fromtimestamp(wall)
        if focus.running and tray_refs["menu"].isVisible():
            sync_focus_label()
        if now < retry_after:
            return
        try:
            completed = focus.finish_due(save, wall)
        except (sqlite3.Error, OSError):
            retry_after = now + 10
            return
        if completed:
            pending_focus = focus.pending_notice(save, wall)
            result = evolution.do("focus_done")
            if result and result[0]:
                sm.force(result[0], result[1])
            panel.show_feedback(completed)
            sync_focus_label()
            refresh_tooltip()
            print(f"[专注] {completed}", flush=True)

        try:
            if quiet(wall):
                calendar_watch.defer(wall)
                return

            recovered = calendar_watch.quiet_since is not None
            habits = reminders.due(wall)
            notes = due_notes(save, now_dt)
            events = calendar_watch.scan(now_dt)
            awakened = inbox.collect_due(wall, pending_focus, habits, notes)
        except (sqlite3.Error, OSError, ValueError):
            retry_after = now + 10
            print("[提醒] 暂时无法保存到期状态，10 秒后重试", flush=True)
            return
        followups = [key for key in awakened if not key.startswith("repeat:")
                     or should_notify(inbox.items[key], wall, inbox.work)]
        lines = []
        if followups:
            repeated = sum(key.startswith("repeat:") for key in followups)
            if repeated:
                lines.append(f"{repeated} 条重复提醒已到时间")
            if len(followups) > repeated:
                lines.append(f"{len(followups) - repeated} 条延后的提醒已到时间")
        if pending_focus:
            end = datetime.datetime.fromtimestamp(pending_focus["deadline"])
            lines.append(f"专注已于 {end:%m月%d日 %H:%M} 完成" if pending_focus["count"] == 1
                         else f"已完成 {pending_focus['count']} 轮专注，最近一轮于 {end:%m月%d日 %H:%M} 结束")
        for summary, start in events:
            verb = "已开始" if start <= now_dt else "开始"
            lines.append(f"{start:%H:%M} {verb} · {summary[:36]}")
        if notes:
            lines.append(f"记事到点 · {notes[0]['text'][:36]}" if len(notes) == 1 else
                         f"{len(notes)} 条记事到点，请打开「我的记事」查看")
        if habits:
            lines.append(habits[0][1] if len(habits) == 1 else "起来活动一下，顺便喝杯水吧！")
        if awakened and not lines:
            # 休息日只更新旧期的待处理状态，不补发工作日横幅。
            update_pending()
        if lines:
            recent.appendleft(f"{now_dt:%m月%d日 %H:%M}\n" + "\n".join(lines))
            pending_focus = None
            count = update_pending()
            send_summary(count, recovered=recovered)
            if panel.isVisible() and not completed:
                panel.show_feedback(f"有 {count} 条提醒待处理，点「提醒」查看。")
            if not completed:
                sm.force(pack.startup_state or pack.default_state, 2.5)
        for entry in schedule.tick(now_dt):  # X1 作息还原
            duration = float(entry["duration_s"]) if entry.get("duration_s") else None
            if (entry["state"] == "sleep" and duration is None and window.corner is not None
                    and window.corner.ready() and sm.current in ("idle", "dozy")):
                window.return_home("bedtime")
            else:
                sm.force(str(entry["state"]), duration)
            if entry.get("label") and not lines and not bubble.isVisible() and not blocked_speech():
                bubble.place_above(window.frameGeometry())
                bubble.show_text(f"（{entry['label']}～）", 6)
            print(f"[作息] → {entry['state']}", flush=True)
        # 深夜问候不覆盖安静陪伴、只做动作或隐私模式。
        if (night_available(now_dt.hour, time.monotonic() - sm._last_interaction,
                            chat_window.isVisible() or panel.isVisible()
                            or (supports_outfit and other_busy()))
                and not lines and not bubble.isVisible() and not blocked_speech()):
            night_key = f"late_night_{now_dt.date().isoformat()}"
            if not save.get(night_key):
                save.set(night_key, True)
                sm.on_sense("late_night")
                bubble.place_above(window.frameGeometry())
                bubble.show_text(f"（都{now_dt.hour}点啦…还不睡吗？我在这守着，你去休息吧）", 12)
                print("[深夜] 晚安问候已送出", flush=True)

    def check_space():
        nonlocal low_space
        low_space = space_warning(save.path.parent)

    life_timer = QTimer()
    if not args.smoke:
        life_timer.timeout.connect(check_space)
    life_timer.timeout.connect(lambda: (evolution.tick((1 / 60) * args.fast_life),
                                        evolution.save_stats(), refresh_tooltip()))
    life_timer.start(60_000 if args.smoke <= 0 else 1_000)

    def check_calendar():
        if not inbox.updates.state:
            return
        wall = focus.now()
        years = inbox.updates.tick(wall, inbox.work, quiet(wall))
        if years:
            update_pending()
            try:
                tray.showMessage("缘缘 · 工作日历", "、".join(years) + " 年安排有更新，请到提醒中心预览后确认。",
                                 QSystemTrayIcon.MessageIcon.Information, 8000)
            except (OSError, RuntimeError):
                pass  # 提醒中心仍保留入口。

    request = PROJ_ROOT / "data" / f".recall-{os.getpid()}"

    def check_recall():
        if not request.exists():
            return
        try:
            request.unlink()
        except OSError:
            return
        recall()
        print("[召回] 已响应重复启动", flush=True)

    calendar_timer = QTimer()
    calendar_timer.timeout.connect(storage_status)
    calendar_timer.timeout.connect(check_recall)
    calendar_timer.timeout.connect(check_calendar)
    calendar_timer.start(1000)
    sense_timer = QTimer()
    sense_timer.timeout.connect(sense_tick)
    sense_timer.start(250)

    def stop_everything() -> None:
        end_sharing()
        life_timer.stop()
        calendar_timer.stop()
        sense_timer.stop()
        panel.timer.stop()
        if diary is not None:
            diary.reject()
        if window.corner is not None:
            window.corner.hide()
        sm._decision_timer.stop()
        tray.hide()
        try:
            save.set_many({"screen": window.screen().name(), "pet_x": window.x(),
                           "stats": evolution.as_dict(), "last_seen": time.time(),
                           "session_open": False})
        except (sqlite3.Error, OSError, AttributeError):
            print("[存档] 未保存退出状态，下次启动将检查完整性。")
        save.close()
        if hooks is not None:
            for k in ("keyboard", "mouse", "hotkeys"):
                try:
                    hooks[k].stop()
                except Exception:
                    pass

    app.aboutToQuit.connect(stop_everything)

    if args.test_chat:
        QTimer.singleShot(5000, lambda: send_chat(args.test_chat))

    if args.demo:  # 演示编排：一条时间线讲完核心玩法（配合 --smoke ~50 录屏）
        plan = [
            (6.0, "feed"), (12.0, "pet"), (17.0, "play_ball"), (23.0, "shake"),
            (29.0, "bath"),
        ]
        for at, iid in plan:
            QTimer.singleShot(int(at * 1000), lambda i=iid: on_interact(i))
        QTimer.singleShot(36000, toggle_focus)  # 专注陪伴收尾
        print("[demo] 编排时间线已启动：喂食/摸头/玩球/握手/洗澡/专注", flush=True)

    if args.smoke > 0:
        # Sample while the Qt loop runs, not during a blocking sleep on the UI thread.
        proc = psutil.Process()
        proc.cpu_percent()
        def finish_smoke() -> None:
            cpu = proc.cpu_percent()
            mem = proc.memory_info().rss / 1024 / 1024
            shot_dir = PROJ_ROOT / "data" / "smoke"
            shot_dir.mkdir(exist_ok=True)
            if last_reply["text"]:  # 截图前把最后一条回复钉在气泡上，便于视觉验收
                bubble.place_above(window.frameGeometry())
                bubble.show_text(last_reply["text"], None)
                bubble.grab().save(str(shot_dir / f"演示截图-气泡-{pack.name}.png"))
            path = shot_dir / f"演示截图-{pack.name}.png"
            window.grab().save(str(path))
            panel.refresh()
            panel.grab().save(str(shot_dir / "panel.png"))
            print(f"[性能] 演示期间：CPU 单核 {cpu:.1f}% | 内存 {mem:.0f} MB")
            print(f"[养成] 结束时 {evolution.summary()}")
            print(f"[smoke] {args.smoke}s 运行结束，截图 {path}")
            app.quit()
        QTimer.singleShot(int(args.smoke * 1000), finish_smoke)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
