"""设置界面（T5.3）：AI / 提醒 / 专注 / 大小 / 开机自启，保存即生效。

对话框只做表单；业务落点由 app 通过回调注入（读写 config.json / manifest / reminders / focus）。
"""

from __future__ import annotations

from .engine.theme import STYLE

import math
import sqlite3
import re
import sys

from PyQt6.QtCore import QThreadPool, QTime, pyqtSignal
from PyQt6.QtWidgets import (QAbstractSpinBox, QStyleFactory, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout,
                             QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QSpinBox, QTableWidget,
                             QTableWidgetItem, QTabWidget, QTimeEdit, QVBoxLayout, QWidget)

STATE_NAMES = {"idle": "陪坐", "walk": "散步", "sleep": "睡觉", "dozy": "打盹",
               "excited": "撒欢", "eat": "吃饭", "hungry": "等饭", "play": "玩球",
               "bath": "洗澡", "shake": "握手"}


class SettingsDialog(QDialog):
    """ctx 回调约定（app 提供）：
    ai_cfg: dict | None            当前 AI 配置（含 api_key）
    save_ai_cfg(cfg)               持久化并热替换 provider
    reminders                      ReminderScheduler（直接改 items）
    get_focus_min() / set_focus_min(m)
    get_scale() / apply_scale(s)   更新体型并重建 pixmap
    get_autostart() / set_autostart(enabled)  Windows 开机自启
    """

    connection_result = pyqtSignal(bool, str)

    def __init__(self, ctx: dict, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("缘缘 · 设置")
        self.setObjectName("sheet")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(530)
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        def page(title: str) -> QVBoxLayout:
            tab = QWidget()
            self.tabs.addTab(tab, title)
            return QVBoxLayout(tab)

        daily = page("日常")
        routine = page("作息")
        chat = page("AI 对话")

        # ---- AI ----
        gb_ai = QGroupBox("AI 服务（OpenAI 兼容）")
        form_ai = QFormLayout(gb_ai)
        ai = self.ctx["ai_cfg"]() or {}
        self._env_ai = ai.get("environment", False)
        self._original_ai = ai
        self.ed_base = QLineEdit(str(ai.get("base_url", "")))
        self.ed_key = QLineEdit("" if self._env_ai else str(ai.get("api_key", "")))
        self.ed_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_model = QLineEdit(str(ai.get("model", "")))
        self.sp_budget = QSpinBox()
        self.sp_budget.setRange(1, 100_000_000)
        self.sp_budget.setSingleStep(100_000)
        try:
            self.sp_budget.setValue(int(ai.get("monthly_token_budget", 2_000_000)))
        except (ValueError, TypeError, OverflowError):
            self.sp_budget.setValue(2_000_000)
        form_ai.addRow("服务地址", self.ed_base)
        form_ai.addRow("API Key", self.ed_key)
        form_ai.addRow("模型", self.ed_model)
        form_ai.addRow("月度 token 额度", self.sp_budget)
        self.btn_test = QPushButton("测试连接")
        self.btn_test.setAutoDefault(False)
        self.btn_test.clicked.connect(self._test_connection)
        self.connection_result.connect(self._show_connection)
        form_ai.addRow("", self.btn_test)
        chat.addWidget(gb_ai)
        hint = QLabel("不填密钥也能陪玩。密钥以明文保存在本机配置文件中。开启 AI 后，"
                      "聊天内容和相关记忆会发送至你配置的服务。建议使用 HTTPS。“记一下”口令只在本机处理。")
        if self._env_ai:
            self.ed_key.setPlaceholderText("已从环境变量载入 · 不写入本机配置")
            for field in (self.ed_base, self.ed_key, self.ed_model, self.sp_budget):
                field.setReadOnly(True)
            hint.setText("正在使用启动环境中的 AI 服务。更改环境变量后重启即可切换。"
                         "聊天和记忆会发送至该服务。“记一下”口令仅在本机处理。")
            if ai.get("keychain"):
                self.ed_key.setPlaceholderText("已从 macOS 钥匙串载入")
                hint.setText("使用钥匙串中的工作服务。普通对话仅发送本次消息、宠物设定和状态。不会自动发送历史记录。")
            if not ai.get("api_key"):
                self.btn_test.setEnabled(False)
                self.ed_key.setPlaceholderText("未启用")
                hint.setText("当前为离线模式。请检查启动环境的密钥、HTTPS 服务地址与网络连接后重启。")
        hint.setWordWrap(True)
        chat.addWidget(hint)
        if "open_memory" in self.ctx:
            manage = QPushButton("管理普通 AI 对话记忆…")
            manage.clicked.connect(self.ctx["open_memory"])
            chat.addWidget(manage)
        chat.addStretch()

        # ---- 提醒 ----
        gb_rem = QGroupBox("提醒")
        form_rem = QFormLayout(gb_rem)
        self.rem_widgets = {}
        for kind, label in (("water", "喝水提醒"), ("rest", "久坐提醒")):
            item = self.ctx["reminders"].items[kind]
            cb = QCheckBox("开启")
            cb.setChecked(bool(item.get("enabled", True)))
            sp = QSpinBox()
            sp.setRange(5, 720)
            sp.setValue(int(item.get("every_min", 45)))
            sp.setSuffix(" 分钟")
            row = QHBoxLayout()
            sp.setEnabled(cb.isChecked())
            cb.toggled.connect(sp.setEnabled)
            sp.setAccessibleName(label + "间隔")
            cb.setAccessibleName(label)
            row.addWidget(cb)
            row.addWidget(sp)
            form_rem.addRow(label, row)
            self.rem_widgets[kind] = (cb, sp)
        daily.addWidget(gb_rem)

        # ---- 免打扰时段（P0-3）----
        gb_dnd = QGroupBox("免打扰时段")
        row_dnd = QHBoxLayout(gb_dnd)
        self.cb_dnd = QCheckBox("启用")
        dnd = self.ctx["get_dnd"]()
        self.cb_dnd.setChecked(bool(dnd.get("enabled", False)))
        self.te_start = QTimeEdit()
        self.te_end = QTimeEdit()
        for field in (self.te_start, self.te_end):
            field.setEnabled(self.cb_dnd.isChecked())
            self.cb_dnd.toggled.connect(field.setEnabled)
        self.te_start.setDisplayFormat("HH:mm")
        self.te_end.setDisplayFormat("HH:mm")

        def _qtime(text: str, fallback: str) -> QTime:
            try:
                value = QTime.fromString(str(text or fallback), "HH:mm")
                return value if value.isValid() else QTime.fromString(fallback, "HH:mm")
            except Exception:
                return QTime.fromString(fallback, "HH:mm")

        self.te_start.setTime(_qtime(dnd.get("start"), "23:00"))
        self.te_end.setTime(_qtime(dnd.get("end"), "08:00"))
        row_dnd.addWidget(self.cb_dnd)
        row_dnd.addWidget(QLabel("从"))
        row_dnd.addWidget(self.te_start)
        row_dnd.addWidget(QLabel("到"))
        row_dnd.addWidget(self.te_end)
        row_dnd.addStretch(1)
        daily.addWidget(gb_dnd)

        # ---- 作息还原（X1）----
        gb_sched = QGroupBox("每天的安排")
        v_sched = QVBoxLayout(gb_sched)
        sched = self.ctx["get_schedule"]()
        self.cb_sched = QCheckBox("让缘缘跟着我的作息活动")
        self.cb_sched.setChecked(bool(sched.get("enabled", False)))
        v_sched.addWidget(self.cb_sched)
        self.table_sched = QTableWidget(0, 4)
        self.table_sched.setHorizontalHeaderLabels(["时间", "动作", "说明", "时长（秒）"])
        self.table_sched.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_sched.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._sched_states = [s for s in self.ctx["pack_states"] if s != "drag"]
        v_sched.addWidget(self.table_sched)
        v_sched.addWidget(QLabel("时间示例 07:30。留空时长，动作会持续到下次互动。"))
        row_btns = QHBoxLayout()
        for text, fn in (("添加一行", self._add_sched_row), ("删除选中", self._del_sched_row),
                         ("填入示例", self._sample_sched)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row_btns.addWidget(b)
        row_btns.addStretch(1)
        v_sched.addLayout(row_btns)
        for e in (sched.get("entries") or []):
            self._add_sched_row(e)
        routine.addWidget(gb_sched)

        # ---- 专注 / 大小 ----
        gb_fd = QGroupBox("专注与体型")
        form_fd = QFormLayout(gb_fd)
        self.sp_focus = QSpinBox()
        self.sp_focus.setRange(5, 120)
        self.sp_focus.setValue(int(self.ctx["get_focus_min"]()))
        self.sp_focus.setSuffix(" 分钟")
        form_fd.addRow("专注时长", self.sp_focus)
        self.sp_scale = QDoubleSpinBox()
        self.sp_scale.setRange(0.2, 1.0)
        self.sp_scale.setSingleStep(0.02)
        self.sp_scale.setDecimals(2)
        self.sp_scale.setValue(float(self.ctx["get_scale"]()))
        form_fd.addRow("体型倍率", self.sp_scale)
        daily.addWidget(gb_fd)

        # ---- 自启 ----
        if sys.platform == "win32":
            self.cb_autostart = QCheckBox("登录 Windows 时启动缘缘")
            daily.addWidget(self.cb_autostart)
            try:
                startup = self.ctx["get_autostart"]()
            except OSError:
                startup = None
            self._startup = startup
            self.cb_autostart.setChecked(bool(startup))
            if startup is None:
                self.cb_autostart.setEnabled(False)
                daily.addWidget(QLabel("无法读取启动项，状态未知。其他设置仍可保存。"))
            elif startup == "other":
                self.repair_startup = QCheckBox("启动项指向其他位置，保存时改用当前版本")
                self.cb_autostart.toggled.connect(self.repair_startup.setEnabled)
                daily.addWidget(self.repair_startup)
        elif sys.platform == "darwin":
            login = QLabel("想开机见到缘缘？在系统设置 → 通用 → 登录项与扩展中添加缘缘应用。")
            login.setWordWrap(True)
            daily.addWidget(login)
        daily.addStretch()

        self.table_sched.verticalHeader().hide()
        if sys.platform == "darwin":
            # 原生深色步进器在浅色表单上会显示白色箭头。
            self._step_style = QStyleFactory.create("Fusion")
            for field in self.findChildren(QAbstractSpinBox):
                field.setStyle(self._step_style)
        for form in self.findChildren(QFormLayout):
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        buttons = QHBoxLayout()
        btn_save = QPushButton("保存并应用")
        btn_save.setObjectName("primary")
        btn_save.setDefault(True)
        btn_cancel = QPushButton("取消")
        btn_save.clicked.connect(self._save)
        btn_cancel.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_save)
        root.addLayout(buttons)

    # ---- 作息表编辑（X1）----
    def _add_sched_row(self, entry: dict | None = None) -> None:
        entry = entry or {}
        row = self.table_sched.rowCount()
        self.table_sched.insertRow(row)
        self.table_sched.setItem(row, 0, QTableWidgetItem(str(entry.get("time", "08:00"))))
        combo = QComboBox()
        for name in self._sched_states:
            combo.addItem(STATE_NAMES.get(name, name), name)
        state = str(entry.get("state", "idle"))
        combo.setCurrentIndex(max(0, combo.findData(state if state in self._sched_states else "idle")))
        self.table_sched.setCellWidget(row, 1, combo)
        self.table_sched.setItem(row, 2, QTableWidgetItem(str(entry.get("label", ""))))
        dur = entry.get("duration_s")
        self.table_sched.setItem(row, 3, QTableWidgetItem("" if dur in (None, "") else str(dur)))

    def _del_sched_row(self) -> None:
        for r in sorted({i.row() for i in self.table_sched.selectedIndexes()}, reverse=True):
            self.table_sched.removeRow(r)

    def _sample_sched(self) -> None:
        from yuanyuan.life.schedule import DEFAULT_SCHEDULE
        self.table_sched.setRowCount(0)
        for e in DEFAULT_SCHEDULE["entries"]:
            self._add_sched_row(e)
        self.cb_sched.setChecked(True)

    def _collect_sched(self) -> dict | None:
        """收集作息表；时间格式错误返回 None。"""
        entries = []
        for r in range(self.table_sched.rowCount()):
            t_item = self.table_sched.item(r, 0)
            t = (t_item.text().strip() if t_item else "")
            if not t:
                continue
            if not re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", t):
                self.table_sched.setCurrentCell(r, 0)
                return None
            combo = self.table_sched.cellWidget(r, 1)
            label_item = self.table_sched.item(r, 2)
            dur_item = self.table_sched.item(r, 3)
            dur_txt = (dur_item.text().strip() if dur_item else "")
            duration = None
            if dur_txt:
                try:
                    duration = float(dur_txt)
                except ValueError:
                    duration = 0
                if not math.isfinite(duration) or duration <= 0:
                    self.table_sched.setCurrentCell(r, 3)
                    return None
            entries.append({
                "time": t.zfill(5),
                "state": combo.currentData() if combo else "idle",
                "label": label_item.text().strip() if label_item else "",
                "duration_s": duration,
            })
        return {"enabled": self.cb_sched.isChecked(), "entries": entries}

    def _test_connection(self) -> None:
        base, key, model = self.ed_base.text().strip(), self.ed_key.text().strip(), self.ed_model.text().strip()
        if self._env_ai:
            base, key, model = (self._original_ai[k] for k in ("base_url", "api_key", "model"))
        if not (base and key and model):
            QMessageBox.warning(self, "无法测试", "请填写服务地址、API Key 和模型。")
            return
        self.btn_test.setEnabled(False)
        self.btn_test.setText("正在连接…")

        def check():
            try:
                from yuanyuan.ai.provider import Provider
                cfg = {"base_url": base, "api_key": key, "model": model, "environment": self._env_ai,
                       "max_tokens": 256, "timeout_s": 30}
                if self._env_ai and self._original_ai.get("keychain"):
                    cfg["keychain"] = True
                reply, tokens = Provider(cfg).chat([{"role": "user", "content": "回复：OK"}])
                result = True, f"模型 {model} 回复：{reply[:40]}\n（{tokens} tokens）"
            except Exception as e:
                result = False, str(e)
            self.connection_result.emit(*result)

        QThreadPool.globalInstance().start(check)

    def _show_connection(self, ok: bool, message: str) -> None:
        self.btn_test.setEnabled(True)
        self.btn_test.setText("测试连接")
        if self.isVisible():
            if ok:
                QMessageBox.information(self, "连接成功", message)
            else:
                QMessageBox.warning(self, "连接失败", message)

    def _save(self) -> None:
        try:
            self._apply()
        except (OSError, sqlite3.Error):
            QMessageBox.warning(self, "保存失败", "请检查配置文件格式、目录权限和磁盘空间后重试。")

    def _apply(self) -> None:
        sched = self._collect_sched()
        if sched is None:
            self.tabs.setCurrentIndex(1)
            QMessageBox.warning(self, "格式错误", "时间应为 00:00 至 23:59，时长应为正数或留空。")
            return
        if self.ed_key.text().strip() and not self.ed_base.text().strip():
            self.tabs.setCurrentIndex(2)
            QMessageBox.warning(self, "缺少地址", "请填写 AI 服务地址，或清空 API Key 停用 AI。")
            return
        # 免打扰（P0-3）
        self.ctx["save_dnd"]({
            "enabled": self.cb_dnd.isChecked(),
            "start": self.te_start.time().toString("HH:mm"),
            "end": self.te_end.time().toString("HH:mm"),
        })
        # 作息（X1）
        self.ctx["save_schedule"](sched)
        # AI
        ai_cfg = {
            **self._original_ai,
            "base_url": self.ed_base.text().strip(),
            "api_key": self.ed_key.text().strip(),
            "model": self.ed_model.text().strip() or "gpt-4o-mini",
            "max_tokens": self._original_ai.get("max_tokens", 1000),
            "monthly_token_budget": self.sp_budget.value(),
            "timeout_s": self._original_ai.get("timeout_s", 60),
        }
        if not self._env_ai and ai_cfg != self._original_ai and (self._original_ai or ai_cfg["api_key"] or ai_cfg["base_url"]):
            self.ctx["save_ai_cfg"](ai_cfg)
        items = self.ctx["reminders"].items
        before = {k: v.copy() for k, v in items.items()}
        old_duration = self.ctx["get_focus_min"]()
        try:
            # 提醒
            for kind, (cb, sp) in self.rem_widgets.items():
                item = self.ctx["reminders"].items[kind]
                if item["enabled"] == cb.isChecked() and item["every_min"] == sp.value():
                    continue
                item["enabled"] = cb.isChecked()
                item["every_min"] = sp.value()
                item["every_s"] = sp.value() * 60
                item["next"] = self.ctx["now"]() + item["every_s"]
            # 专注
            self.ctx["set_focus_min"](self.sp_focus.value())
            # 大小
            if abs(self.sp_scale.value() - self.ctx["get_scale"]()) > 1e-6:
                self.ctx["apply_scale"](self.sp_scale.value())
            # 在可能被系统拒绝的启动项变更之前持久化日常设置。
            if "persist_settings" in self.ctx:
                self.ctx["persist_settings"]()
        except (OSError, sqlite3.Error):
            items.update(before)
            self.ctx["set_focus_min"](old_duration)
            raise
        # 自启
        if sys.platform == "win32" and self._startup is not None:
            enabled = self.cb_autostart.isChecked()
            repair = self._startup == "other" and self.repair_startup.isChecked()
            if enabled != bool(self._startup) or repair:
                try:
                    self.ctx["set_autostart"](enabled)
                except OSError:
                    self.tabs.setCurrentIndex(0)
                    self.cb_autostart.setFocus()
                    QMessageBox.warning(self, "无法更改登录启动项",
                                        "其他设置已保存。请检查 Windows 启动项权限后重试，"
                                        "或关闭窗口保留原启动项。")
                    return
        self.accept()
