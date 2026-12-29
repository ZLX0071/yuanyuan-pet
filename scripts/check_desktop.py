"""双平台存档、资源和 Win64 全屏适配。使用临时目录及模拟窗口。"""
import ctypes
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.profile import EDITION
from yuanyuan.runtime_paths import install_pets, profile_root
from yuanyuan.sense import hooks
from yuanyuan import autostart


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.exe = self.root / "程序 Files"
        self.exe.mkdir()
        self.env = {"LOCALAPPDATA": str(self.root / "本机应用")}

    def test_frozen_and_source(self):
        self.assertEqual(profile_root(self.exe, "win32", False, self.env), self.exe)
        self.assertEqual(profile_root(self.exe, "win32", True, self.env),
                         self.root / "本机应用" / EDITION.directory)
        with patch.object(Path, "home", return_value=self.root):
            self.assertEqual(profile_root(self.exe, "win32", True, {}),
                             self.root / "AppData/Local/" / EDITION.directory)
            self.assertEqual(profile_root(self.exe, "darwin", True, self.env),
                             self.root / "Library/Application Support/" / EDITION.directory)

    def test_legacy_portable_and_override(self):
        expected = self.root / "本机应用" / EDITION.directory if EDITION.community else self.exe
        marker = self.exe / "portable.flag"
        marker.touch()
        self.assertEqual(profile_root(self.exe, "win32", True, self.env), expected)
        marker.unlink()
        (self.exe / "data").mkdir()
        self.assertEqual(profile_root(self.exe, "win32", True, self.env), expected)
        self.env[EDITION.env("PROFILE")] = str(self.root / "隔离 测试")
        for platform in ("darwin", "win32"):
            self.assertEqual(profile_root(self.exe, platform, True, self.env), self.root / "隔离 测试")

    def test_interrupted_copy_retry_and_user_edit(self):
        pack = self.exe / "pets" / "test"
        pack.mkdir(parents=True)
        (pack / "manifest.json").write_text("{}")
        target = self.root / "存档" / "pets"
        with patch("shutil.copytree", side_effect=OSError()), self.assertRaises(OSError):
            install_pets(pack.parent, target)
        self.assertFalse((target / "test").exists())
        install_pets(pack.parent, target)
        user = target / "test" / "manifest.json"
        user.write_text("custom")
        install_pets(pack.parent, target)
        self.assertEqual(user.read_text(), "custom")

    def test_screen_bounds(self):
        from PyQt6.QtCore import QRect
        from yuanyuan.engine.pet_window import PetWindow
        surface = MagicMock()
        surface.name.return_value = "left"
        surface.availableGeometry.return_value = QRect(-1920, -200, 1920, 1040)
        pet = Mock(spec=PetWindow)
        pet.width.return_value = 120
        pet.height.return_value = 100
        pet._screen_name = "disconnected"
        pet.geometry.return_value = QRect(500, 10, 120, 100)
        pet.x.return_value = 500
        pet._current_geo.side_effect = lambda: PetWindow._current_geo(pet)
        pet._bounded_x.side_effect = lambda x, geo: PetWindow._bounded_x(pet, x, geo)
        pet._physics = Mock()
        pet.sm = Mock(current="idle")
        pet.pack = Mock(states={"idle": Mock(speed=0)})
        pet.ball = Mock()
        pet.game = Mock()
        pet.corner = Mock(docked=True)
        with patch("yuanyuan.engine.pet_window.QGuiApplication") as gui:
            gui.screens.return_value = [surface]
            gui.primaryScreen.return_value = surface
            PetWindow.restore_position(pet)
            pet.move.assert_called_once_with(-120, 740)
            self.assertEqual(pet._screen_name, "left")
            pet.move.reset_mock()
            pet.geometry.return_value = QRect(-800, 740, 120, 100)
            PetWindow.restore_position(pet)
            pet.move.assert_not_called()
            PetWindow.restore_position(pet, surface)
            pet.corner.cancel_trip.assert_called_once_with()
            pet.game.stop.assert_called_once_with()
            self.assertFalse(pet.corner.docked)
            x, y = pet.move.call_args.args
            self.assertTrue(surface.availableGeometry().contains(QRect(x, y, 120, 100)))
            self.assertLess(abs(x + 60 + 960), 2)

    def test_login_item(self):
        command = '"C:/中文 目录/YuanyuanPet.exe"'
        with patch.object(autostart, "sys", platform="win32"), patch.object(
                autostart, "winreg", MagicMock(), create=True) as registry:
            query = registry.QueryValueEx
            query.return_value = (command, registry.REG_SZ)
            self.assertIs(autostart.get_autostart(command), True)
            self.assertEqual(autostart.get_autostart("new"), "other")
            query.side_effect = FileNotFoundError
            self.assertIs(autostart.get_autostart(command), False)
            query.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                autostart.get_autostart(command)
            registry.SetValueEx.assert_not_called()
            autostart.set_autostart(True, command)
            self.assertEqual(registry.SetValueEx.call_args.args[-1], command)
            registry.DeleteValue.side_effect = FileNotFoundError
            autostart.set_autostart(False, command)

    def test_win64_monitor_and_desktop(self):
        api = Mock()
        with patch.object(sys, "platform", "win32"), patch.object(ctypes, "windll", api, create=True):
            poll = hooks.ForegroundPoller()
        win = api.user32
        self.assertIs(win.GetForegroundWindow.restype, ctypes.c_void_p)
        self.assertIs(win.MonitorFromWindow.restype, ctypes.c_void_p)
        hwnd, monitor = 2**33 + 9, 2**34 + 8
        win.GetForegroundWindow.return_value = hwnd
        win.GetDesktopWindow.return_value = hwnd - 1
        win.GetShellWindow.return_value = hwnd - 2
        self.assertEqual(poll.poll(), (hwnd, False))
        self.assertFalse(poll.is_fullscreen(hwnd - 1))
        self.assertFalse(poll.is_fullscreen(hwnd - 2))
        def desktop(handle, name, size):
            name.value = "WorkerW"
            return len(name.value)
        win.GetClassNameW.side_effect = desktop
        self.assertFalse(poll.is_fullscreen(hwnd))
        win.GetClassNameW.side_effect = None
        win.GetClassNameW.return_value = 0
        win.MonitorFromWindow.return_value = monitor
        rect = hooks._RECT(-1920, 0, 0, 1080)
        def bounds(handle, out):
            self.assertEqual(handle, hwnd)
            ctypes.memmove(out, ctypes.byref(rect), ctypes.sizeof(rect))
            return True
        def screen(handle, out):
            self.assertEqual(handle, monitor)
            out._obj.rcMonitor = hooks._RECT(-1920, 0, 0, 1080)
            return True
        win.GetWindowRect.side_effect = bounds
        win.GetMonitorInfoW.side_effect = screen
        self.assertTrue(poll.is_fullscreen(hwnd))
        rect.bottom = 1032
        self.assertFalse(poll.is_fullscreen(hwnd))
        win.GetWindowRect.side_effect = None
        win.GetWindowRect.return_value = 0
        self.assertFalse(poll.is_fullscreen(hwnd))

    @unittest.skipUnless(sys.platform == "win32", "需要 Windows")
    def test_native_win32(self):
        poll = hooks.ForegroundPoller()
        handle, _ = poll.poll()
        self.assertIsInstance(poll.is_fullscreen(handle), bool)
        self.assertFalse(poll.is_fullscreen(poll.user32.GetDesktopWindow()))


if __name__ == "__main__":
    unittest.main()
