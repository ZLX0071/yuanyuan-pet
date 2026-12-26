"""只修改本条重复计划的例外日期，外层编辑器保存时一并提交。"""
import datetime as dt

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor, QTextCharFormat
from PyQt6.QtWidgets import (QCalendarWidget, QComboBox, QDialog, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)

from yuanyuan.sense import china_calendar as china
from .schedule_dialog import style_calendar


class ExceptionDialog(QDialog):
    def __init__(self, parent, rule, now):
        super().__init__(parent)
        self.setObjectName("sheet")
        self.setWindowTitle("缘缘 · 例外日期")
        self.mainland = rule.get("calendar") == "CN"
        self.dates = dict(rule.get("exceptions", {}))
        self.start = dt.datetime.fromisoformat(rule["start"]).date()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        heading = QLabel("例外日期 · 仅此计划")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        layout.addWidget(QLabel("选一天指定提醒或跳过。还原则按原周期安排。"))
        self.calendar = QCalendarWidget()
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setMinimumWidth(384)
        style_calendar(self.calendar)
        self.calendar.setSelectedDate(max(self.start, dt.datetime.fromtimestamp(now).date()))
        layout.addWidget(self.calendar)
        if self.mainland:
            legend = QLabel("浅橙为放假，浅绿为补班。选中日期可查看详情。")
            legend.setObjectName("hint")
            layout.addWidget(legend)
        self.status = QLabel()
        self.status.setObjectName("mode")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        self.actions = {}
        for value, label in ((True, "指定提醒"), (False, "指定跳过"), (None, "还原当天")):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, flag=value: self.set_day(flag))
            self.actions[value] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.list = QComboBox()
        self.list.setAccessibleName("查看已设置的例外日期")
        self.list.activated.connect(self.jump)
        layout.addWidget(self.list)
        foot = QHBoxLayout()
        foot.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        apply = QPushButton("应用到预览")
        apply.setObjectName("primary")
        apply.clicked.connect(self.accept)
        foot.addWidget(apply)
        layout.addLayout(foot)
        self.calendar.selectionChanged.connect(self.refresh)
        self.calendar.currentPageChanged.connect(self.paint_dates)
        self.refresh()

    def jump(self, index):
        key = self.list.itemData(index)
        if key:
            self.calendar.setSelectedDate(dt.date.fromisoformat(key))
            self.list.setCurrentIndex(0)

    def set_day(self, value):
        key = self.calendar.selectedDate().toPyDate().isoformat()
        if value is None:
            self.dates.pop(key, None)
        else:
            self.dates[key] = value
        self.refresh()

    def paint_dates(self):
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())
        if self.mainland:
            for day in china.HOLIDAYS:
                self.mark(day, "#f8e7da", "#8e4828")
            for day in china.WORKDAYS:
                self.mark(day, "#dcece3", "#285244")
        for key, flag in self.dates.items():
            self.mark(dt.date.fromisoformat(key), "#366859" if flag else "#a14c35", "#ffffff")

    def mark(self, day, background, foreground):
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(background))
        fmt.setForeground(QColor(foreground))
        self.calendar.setDateTextFormat(day, fmt)

    def refresh(self):
        day = self.calendar.selectedDate().toPyDate()
        flag = self.dates.get(day.isoformat())
        base = china.label(day) if self.mainland else "按原周期"
        state = "指定提醒" if flag else "指定跳过"
        if day < self.start:
            base = "早于起始日期"
        self.status.setText(f"{day:%Y年%m月%d日}  ·  {base}" + (f"  →  {state}" if flag is not None else ""))
        for value, button in self.actions.items():
            button.setEnabled(flag is not value and (value is None or day >= self.start))
        self.list.clear()
        self.list.addItem(f"已设 {len(self.dates)} 天 · 选择日期可跳转")
        for key, include in sorted(self.dates.items()):
            self.list.addItem(key + ("   指定提醒" if include else "   指定跳过"), key)
        self.paint_dates()
