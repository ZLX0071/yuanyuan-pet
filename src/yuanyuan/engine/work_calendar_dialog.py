"""当前宠物的工作日历。在暂存副本预览，确认后一次提交。"""
import datetime as dt
import sqlite3
import queue
import threading
import time
from copy import deepcopy

from PyQt6.QtCore import QIODevice, QSaveFile, QTimer
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMenu, QMessageBox,
                             QPushButton, QTextEdit, QVBoxLayout)

from yuanyuan.sense import china_calendar as china, official_calendar, recurrence
from yuanyuan.sense.calendar_updates import hidden
from .calendar_history_dialog import CalendarHistoryDialog, disposition
from .exception_dialog import ExceptionDialog


class WorkCalendarDialog(QDialog):
    def __init__(self, parent, inbox, now):
        super().__init__(parent)
        self.inbox, self.now = inbox, now
        self.work = deepcopy(inbox.work)
        self.setWindowTitle("缘缘 · 工作日历")
        self.setObjectName("sheet")
        self.setStyleSheet("""
            #sheet QPushButton#automatic:checked {background:#366859; color:white; border-color:#366859;}
            #sheet QPushButton#primary:disabled {background:#eee9e2; color:#857b73; border-color:#dfd1c0;}
        """)
        self.resize(568, 620)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.receive)
        self.results = None
        self.checked = {}
        self.cached_preview = {}
        self.today = dt.datetime.fromtimestamp(now()).date()
        self.finished.connect(self.poll.stop)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        heading = QLabel("工作日历")
        heading.setObjectName("heading")
        header = QHBoxLayout()
        header.addWidget(heading, 1)
        self.auto = QPushButton()
        self.auto.setObjectName("automatic")
        self.auto.setAutoDefault(False)
        self.auto.setCheckable(True)
        self.auto.setToolTip("仅当前宠物，开关立即保存。应用运行时每周检查，10 至 12 月每天检查。关闭后保留已设的稍后提醒和忽略。")
        self.auto.setChecked(inbox.updates.enabled)
        self.auto.clicked.connect(self.toggle_auto)
        header.addWidget(self.auto)
        layout.addLayout(header)

        def add(row, text, handler):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(handler)
            row.addWidget(b)
            return b

        row = QHBoxLayout()
        self.auto_status = QLabel()
        self.auto_status.setObjectName("hint")
        self.auto_status.setWordWrap(True)
        row.addWidget(self.auto_status, 1)
        self.cached = add(row, "预览更新", self.preview_updates)
        self.cached.setObjectName("undo")
        layout.addLayout(row)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.refresh_auto)
        self.watch.start(1000)
        self.finished.connect(self.watch.stop)
        row = QHBoxLayout()
        self.years = QComboBox()
        self.years.setAccessibleName("选择日历年份")
        row.addWidget(self.years, 1)
        self.check = add(row, "检查官方更新", self.check_official)
        self.check.setObjectName("primary")
        self.check.setToolTip("手动访问中国政府网。不上传提醒或例外日期。")
        self.remove = add(row, "移除导入", self.remove_year)
        layout.addLayout(row)
        self.summary = QLabel()
        self.summary.setObjectName("mode")
        layout.addWidget(self.summary)
        row = QHBoxLayout()
        self.source = QLabel()
        self.source.setWordWrap(True)
        self.source.setOpenExternalLinks(True)
        self.source.setObjectName("hint")
        layout.addWidget(self.source)
        self.import_button = add(row, "导入年度 CSV…", self.import_file)
        add(row, "导出年度模板", self.export)
        self.global_button = add(row, "全局例外…", self.edit_dates)
        layout.addLayout(row)
        help_text = QLabel("更新会替换所选年份的安排。全局和单条例外优先，其他年份不变。")
        self.import_button.setToolTip("UTF-8 CSV，每个文件只含一年。首行为「日期,类型」，日期用 YYYY-MM-DD，类型填放假或补班。")
        help_text.setWordWrap(True)
        help_text.setObjectName("hint")
        layout.addWidget(help_text)
        row = QHBoxLayout()
        self.decision = QLabel()
        self.decision.setObjectName("meta")
        row.addWidget(self.decision, 1)
        self.later = add(row, "稍后提醒", lambda: None)
        menu = QMenu(self.later)
        for label, delay in (("1 小时后", 3600), ("明天 09:00", None), ("3 天后", 259200), ("一周后", 604800)):
            menu.addAction(label, lambda _=False, seconds=delay: self.postpone(seconds))
        self.later.setMenu(menu)
        self.ignore = add(row, "忽略本版", lambda: self.decide(-1))
        self.restore = add(row, "恢复提示", lambda: self.decide(0))
        self.restore.setObjectName("undo")
        layout.addLayout(row)
        self.impact = QLabel()
        layout.addWidget(self.impact)
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName("工作日历变更预览")
        self.preview.setMinimumHeight(126)
        layout.addWidget(self.preview, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("hint")
        layout.addWidget(self.status)
        foot = QHBoxLayout()
        self.history = add(foot, "检查与更新历史", self.show_history)
        foot.addStretch()
        add(foot, "取消", self.reject)
        self.submit = add(foot, "保存日历", self.accept)
        self.submit.setObjectName("primary")
        layout.addLayout(foot)
        self.years.currentIndexChanged.connect(self.refresh)
        self.select_year(china.missing_year(self.today, self.work) or str(self.today.year))

    def toggle_auto(self, enabled):
        try:
            self.inbox.updates.toggle(enabled)
        except (OSError, sqlite3.Error):
            self.auto.setChecked(self.inbox.updates.enabled)
            self.status.setText("自动检查设置保存失败，请重试。")
            return
        self.refresh_auto()
        self.status.setText("已开启，每周检查，10 至 12 月每天检查。关闭窗口后仍生效。" if enabled
                            else "已关闭联网检查。已设的稍后提醒和忽略仍有效。")

    def refresh_auto(self):
        updates = self.inbox.updates
        self.auto.setText("自动检查已开启 · 关闭" if updates.enabled else "开启自动检查")
        self.auto_status.setText(updates.status())
        now = self.now()
        self.today = dt.date.fromtimestamp(now)
        year = self.years.currentData()
        entry = updates.pending(self.inbox.work, self.today).get(year)
        suppressed = bool(entry and hidden(entry, now))
        self.decision.setVisible(bool(entry))
        self.later.setVisible(bool(entry) and not suppressed)
        self.ignore.setVisible(bool(entry) and not suppressed)
        self.restore.setVisible(suppressed)
        if entry:
            text = disposition(entry) if suppressed else "官方更新待确认"
            self.decision.setText(f"{year} 年 · {text}")
        pending = updates.visible(self.inbox.work, now)
        self.cached.setVisible(any(self.work["years"].get(y) != entry["dates"]
                                   for y, entry in pending.items()))
        self.cached.setEnabled(not self.poll.isActive())
        self.cached.setText("预览 " + "、".join(pending) + " 年更新")

    def show_history(self):
        dialog = CalendarHistoryDialog(self, self.inbox, self.now())
        if dialog.exec():
            self.select_year(dialog.year)
        dialog.deleteLater()

    def postpone(self, seconds):
        now = self.now()
        if seconds is None:
            tomorrow = dt.date.fromtimestamp(now) + dt.timedelta(days=1)
            target = dt.datetime.combine(tomorrow, dt.time(9)).timestamp()
        else:
            target = now + seconds
        self.decide(target)

    def decide(self, until):
        year = self.years.currentData()
        updates = self.inbox.updates
        entry = updates.pending(self.inbox.work, self.today).get(year)
        if not entry or self.poll.isActive():
            return
        staged = year in self.pending_official()
        dates = self.work["years"][year] if staged else entry["dates"]
        try:
            updates.decide(year, dates, until, self.now())
        except (OSError, sqlite3.Error):
            self.status.setText("提醒设置未能保存，原安排不变。请重试。")
            return
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if until and staged:
            self.clear_source(year)
            if year in self.inbox.work["years"]:
                self.work["years"][year] = dict(self.inbox.work["years"][year])
            else:
                self.work["years"].pop(year, None)
            if year in self.inbox.work.get("sources", {}):
                self.work.setdefault("sources", {})[year] = self.inbox.work["sources"][year]
        self.select_year(year)
        self.status.setText("提醒设置已保存。可随时在历史中找回。日历未应用。" if until
                            else "已恢复更新入口，可重新预览。")

    def preview_updates(self):
        pending = self.inbox.updates.visible(self.inbox.work, self.now())
        if not pending or self.poll.isActive():
            return
        if any(self.work["years"].get(y) != self.inbox.work["years"].get(y)
               and self.work["years"].get(y) != entry["dates"] for y, entry in pending.items()):
            self.status.setText("已有未保存的年度修改，请先保存或取消，再查看自动更新。")
            return
        self.cached_preview = pending
        for year, entry in pending.items():
            self.work["years"][year] = dict(entry["dates"])
            self.work.setdefault("sources", {})[year] = entry["source"]
            self.checked[year] = entry["source"]
        self.select_year(next(iter(pending)))
        self.status.setText("已载入本机缓存的官方通知。请核对日期，确认后才会生效。")

    def select_year(self, year):
        years = set(map(str, china.YEARS)) | self.work["years"].keys() | {year, str(self.today.year), str(self.today.year + 1)}
        self.years.blockSignals(True)
        self.years.clear()
        for y in sorted(years):
            source = "已导入" if y in self.work["years"] else "内置" if int(y) in china.YEARS else "仅按星期"
            if y in self.work.get("sources", {}):
                source = "官方"
            self.years.addItem(f"{y} 年 · {source}", y)
        self.years.setCurrentIndex(self.years.findData(year))
        self.years.blockSignals(False)
        self.refresh()

    def refresh(self):
        self.refresh_auto()
        year = self.years.currentData()
        days = china.annual(int(year), self.work)
        self.remove.setEnabled(year in self.work["years"] and not self.poll.isActive())
        source = self.checked.get(year) or self.work.get("sources", {}).get(year)
        if source:
            self.source.setText(f'中国政府网 · {source["issued"]} · {source["number"]}  '
                                f'<a href="{source["url"]}" style="color:#285244">查看原文</a>')
        else:
            self.source.setText("只访问中国政府网，不上传计划。未收录的年份按周一至周五提醒。")
        self.summary.setText(f"{year} 年    放假 {len(days)-sum(days.values())} 天    补班 {sum(days.values())} 天")
        self.global_button.setText(f"全局例外 · {len(self.work['exceptions'])} 天…")
        self.submit.setEnabled(self.work != self.inbox.work and not self.poll.isActive())
        self.submit.setText("确认应用更新" if self.pending_official() else "保存日历")
        self.changes = recurrence.calendar_changes(self.inbox.items, self.inbox.work, self.work, self.now())
        self.impact.setText(f"变更预览   ·   {len(self.changes)} 条计划的下次提醒会改变")
        lines = []
        for key, item in self.changes.items():
            old = dt.datetime.fromtimestamp(self.inbox.items[key]["at"])
            new = dt.datetime.fromtimestamp(item["at"])
            lines.append(f"{item['text'][:24]}    {old:%Y-%m-%d} → {new:%Y-%m-%d}")
        for y in sorted(self.work["years"].keys() | self.inbox.work["years"].keys()):
            if self.work["years"].get(y) == self.inbox.work["years"].get(y):
                continue
            source = self.work.get("sources", {}).get(y)
            if source:
                lines.append(f"{y} 年 · 中国政府网 · {source['number']}")
            else:
                lines.append(f"{y} 年 · " + ("替换年度安排" if y in self.work["years"] else "移除导入，恢复默认"))
            self.diff(lines, china.annual(int(y), self.inbox.work), china.annual(int(y), self.work), "按星期")
        if self.inbox.work["exceptions"] != self.work["exceptions"]:
            lines.append("全局例外")
            self.diff(lines, self.inbox.work["exceptions"], self.work["exceptions"], "按年度日历")
        if not lines:
            lines = [key + ("   补班" if flag else "   放假") for key, flag in sorted(days.items())]
        self.preview.setPlainText("\n".join(lines) or "尚未收录该年，默认按周一至周五提醒。")
        self.status.setText("保存前可继续调整。待处理和单次改期保持不变。")

    @staticmethod
    def diff(lines, old, new, fallback):
        def label(flag):
            return fallback if flag is None else "上班" if flag else "休息"
        for key in sorted(old.keys() | new.keys()):
            if old.get(key) != new.get(key):
                lines.append(f"{key}    {label(old.get(key))} → {label(new.get(key))}")

    def pending_official(self):
        return [year for year, source in self.work.get("sources", {}).items()
                if source != self.inbox.work.get("sources", {}).get(year)
                or self.work["years"][year] != self.inbox.work["years"].get(year)]

    def check_official(self):
        if self.poll.isActive():
            return
        self.request_year = self.years.currentData()
        self.results = queue.SimpleQueue()
        self.deadline = time.monotonic() + 18
        self.poll.start(80)
        self.set_busy(True)
        self.status.setText(f"正在核对中国政府网 {self.request_year} 年通知，关闭窗口会丢弃结果。")
        threading.Thread(target=official_calendar.check_background,
                         args=(self.request_year, self.results), daemon=True).start()

    def set_busy(self, busy):
        for widget in (self.years, self.check, self.import_button, self.global_button, self.history,
                       self.ignore, self.later, self.restore):
            widget.setEnabled(not busy)
        self.cached.setEnabled(not busy)
        self.check.setText("正在检查…" if busy else "检查官方更新")
        self.remove.setEnabled(not busy and self.years.currentData() in self.work["years"])
        self.submit.setEnabled(not busy and self.work != self.inbox.work)

    def receive(self):
        if not self.poll.isActive():
            return
        try:
            result, error = self.results.get_nowait()
        except queue.Empty:
            if time.monotonic() < self.deadline:
                return
            result, error = None, "检查超时，继续使用本地安排。请稍后重试。"
        self.poll.stop()
        self.set_busy(False)
        if not result:
            try:
                self.inbox.updates.record(self.now(), "手动检查", f"{self.request_year} 年 · {error}")
            except (OSError, sqlite3.Error):
                error += " 检查记录未保存。"
            self.status.setText(error)
            return
        year = self.request_year
        dates, source = result
        self.cached_preview.pop(year, None)
        try:
            self.inbox.updates.reviewed(year, dates, source, self.now(), self.inbox.work)
        except (OSError, sqlite3.Error):
            self.status.setText("无法刷新自动检查缓存，请稍后重试。本地日历未改变。")
            return
        self.checked[year] = source
        if dates == china.annual(int(year), self.work):
            self.refresh()
            if year in self.pending_official():
                self.status.setText(f"{year} 年预览与官方通知一致，确认后才会生效。")
            else:
                self.status.setText(f"{year} 年安排与官方通知一致，无需更新。")
            return
        self.work["years"][year] = dates
        self.work.setdefault("sources", {})[year] = source
        self.select_year(year)
        self.status.setText(f"{year} 年官方安排已加入预览，尚未保存。全局和单条例外保留。")

    def clear_source(self, year):
        self.cached_preview.pop(year, None)
        self.checked.pop(year, None)
        if "sources" in self.work:
            self.work["sources"].pop(year, None)
            if not self.work["sources"]:
                self.work.pop("sources")

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择年度日历", "", "CSV (*.csv)")
        if not path:
            return
        try:
            year, days = china.read_year(path)
        except ValueError as exc:
            self.status.setText(f"{exc} 导入未生效，之前的预览保留。")
            return
        except OSError:
            self.status.setText("无法读取文件，请检查文件权限。")
            return
        if self.work["years"].get(year) == days:
            self.select_year(year)
            self.status.setText(f"{year} 年已导入相同内容，无需重复更新。")
            return
        self.clear_source(year)
        self.work["years"][year] = days
        self.select_year(year)
        self.status.setText(f"已读取 {year} 年 {len(days)} 条日期。请核对完整年度后保存。")

    def export(self):
        year = self.years.currentData()
        days = china.annual(int(year), self.work)
        path, _ = QFileDialog.getSaveFileName(self, "导出年度模板", f"工作日历-{year}.csv", "CSV (*.csv)")
        if not path:
            return
        dest = QSaveFile(path)
        data = china.year_csv(days)
        if not dest.open(QIODevice.OpenModeFlag.WriteOnly) or dest.write(data) != len(data) or not dest.commit():
            self.status.setText("未能导出文件，请检查保存位置。")
            return
        self.status.setText("模板已导出，不含计划内容或个人例外。")

    def remove_year(self):
        year = self.years.currentData()
        self.clear_source(year)
        self.work["years"].pop(year, None)
        self.select_year(year)

    def edit_dates(self):
        dialog = ExceptionDialog(self, {"calendar": "CN", "start": "1970-01-01",
                                         "exceptions": self.work["exceptions"]}, self.now(),
                                 work=self.work, shared=True)
        try:
            if dialog.exec():
                self.work["exceptions"] = dialog.dates
                self.refresh()
        finally:
            dialog.deleteLater()

    def accept(self):
        if self.poll.isActive() or self.work == self.inbox.work:
            return
        years = self.pending_official()
        if years:
            answer = QMessageBox.question(
                self, "确认更新工作日历",
                "将用中国政府网通知替换 " + "、".join(sorted(years)) +
                " 年的年度安排，并保存预览中的其他修改。全局和单条例外优先。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                return
        latest = self.inbox.updates.state.get("cache", {})
        if any(y in latest and latest[y]["dates"] != entry["dates"]
               for y, entry in self.cached_preview.items()):
            self.status.setText("官方安排已有新版，请取消并重新打开预览。")
            return
        current = recurrence.calendar_changes(self.inbox.items, self.inbox.work, self.work, self.now())
        if current != self.changes:
            self.refresh()
            self.status.setText("计划有变化，已刷新预览，请再次核对。")
            return
        try:
            self.count = self.inbox.update_work(self.work, self.now())
        except (ValueError, OSError, sqlite3.Error):
            self.status.setText("保存失败，原日历和计划均未更改。可重试。")
            return
        super().accept()
