"""重复事项编辑与后续日期预览。"""
import datetime as dt

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QComboBox, QDateEdit, QDialog, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

from yuanyuan.sense import china_calendar, recurrence
from .exception_dialog import ExceptionDialog
from .schedule_dialog import style_calendar


class RepeatDialog(QDialog):
    def __init__(self, parent, now, item=None):
        super().__init__(parent)
        self.now = now
        self.original = item
        self.work = parent.inbox.work
        self.setWindowTitle("缘缘 · 重复提醒")
        self.setObjectName("sheet")
        self.setStyleSheet("""
            #sheet QPushButton:checked {background:#366859; color:white; border-color:#366859;}
            #sheet QAbstractSpinBox {padding:7px; border:1px solid #dfd1c0; border-radius:8px;}
            #sheet QPushButton#primary:disabled {background:#eee9e2; color:#857b73; border-color:#dfd1c0;}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(9)
        heading = QLabel("编辑重复提醒" if item else "新建重复提醒")
        heading.setObjectName("heading")
        root.addWidget(heading)
        self.text = QLineEdit(item["text"] if item else "")
        self.text.setMaxLength(200)
        self.text.setPlaceholderText("提醒我做什么？例如，整理本周账单")
        self.text.setAccessibleName("重复事项内容")
        root.addWidget(self.text)
        rule = item["rule"] if item else None
        start = (dt.datetime.fromisoformat(rule["start"]) if rule else
                 dt.datetime.fromtimestamp(now() + 600).replace(second=0, microsecond=0))
        fields = QHBoxLayout()
        self.date = QDateEdit(start.date())
        self.date.setCalendarPopup(True)
        style_calendar(self.date.calendarWidget())
        self.date.setDisplayFormat("yyyy年MM月dd日")
        self.date.setAccessibleName("起始日期")
        self.time = QTimeEdit(start.time())
        self.time.setDisplayFormat("HH:mm")
        self.time.setAccessibleName("本机提醒时间")
        fields.addWidget(QLabel("从"))
        fields.addWidget(self.date, 3)
        fields.addWidget(self.time, 2)
        fields.addWidget(QLabel("开始"))
        root.addLayout(fields)
        self.mode = QComboBox()
        self.mode.setAccessibleName("重复周期")
        self.mode.addItems(["每天", "工作日（中国大陆）", "每周", "自定义", "固定周一至周五"])
        self.exceptions = dict(rule.get("exceptions", {})) if rule else {}
        self.edit_dates = QPushButton()
        self.edit_dates.setAutoDefault(False)
        self.edit_dates.clicked.connect(self.choose_dates)
        cycle = QHBoxLayout()
        cycle.addWidget(self.mode, 1)
        cycle.addWidget(self.edit_dates)
        root.addLayout(cycle)
        years = sorted(set(map(str, china_calendar.YEARS)) | self.work["years"].keys())
        self.coverage = QLabel("日历覆盖 " + "、".join(years) + " 年。未收录年份按周一至周五。")
        self.coverage.setWordWrap(True)
        self.coverage.setObjectName("hint")
        root.addWidget(self.coverage)
        self.custom = QWidget()
        interval = QHBoxLayout(self.custom)
        interval.setContentsMargins(0, 0, 0, 0)
        interval.addWidget(QLabel("每"))
        self.step = QSpinBox()
        self.step.setRange(1, 365)
        self.step.setAccessibleName("重复间隔")
        self.unit = QComboBox()
        self.unit.addItems(["天", "周"])
        self.unit.setAccessibleName("间隔单位")
        interval.addWidget(self.step)
        interval.addWidget(self.unit)
        interval.addStretch()
        root.addWidget(self.custom)
        self.week = QWidget()
        weekdays = QHBoxLayout(self.week)
        weekdays.setContentsMargins(0, 0, 0, 0)
        self.days = []
        for i, day in enumerate(recurrence.WEEK):
            b = QPushButton(day)
            b.setAccessibleName("周" + day)
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setChecked(i in (rule["days"] if rule and rule["days"] else [start.weekday()]))
            weekdays.addWidget(b)
            self.days.append(b)
        root.addWidget(self.week)
        if rule:
            self.step.setValue(rule["step"])
            self.unit.setCurrentIndex(int(bool(rule["days"])))
            self.mode.setCurrentIndex(3 if rule["step"] != 1 else
                                      1 if rule.get("calendar") == "CN" else
                                      4 if rule["days"] == list(range(5)) else 2 if rule["days"] else 0)
        root.addWidget(QLabel("接下来 3 次 · 本机时间"))
        self.preview = QLabel()
        self.preview.setObjectName("mode")
        self.preview.setMinimumHeight(78)
        root.addWidget(self.preview)
        root.addWidget(QLabel("改周期会重新安排，仅改其他日期会保留本次。" if item else "到点后可只延后或跳过本次，原周期不变。"))
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("取消")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.submit = QPushButton("保存修改" if item else "创建提醒")
        self.submit.setObjectName("primary")
        self.submit.setDefault(True)
        self.submit.clicked.connect(self.accept)
        actions.addWidget(self.submit)
        root.addLayout(actions)
        for signal in (self.text.textChanged, self.date.dateChanged, self.time.timeChanged,
                       self.mode.currentIndexChanged, self.step.valueChanged, self.unit.currentIndexChanged):
            signal.connect(self.update_preview)
        for b in self.days:
            b.toggled.connect(self.update_preview)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_preview)
        self.timer.start(1000)
        self.update_preview()

    def choose_dates(self):
        dialog = ExceptionDialog(self, self.rule, self.now(), work=self.work)
        try:
            if dialog.exec():
                self.exceptions = dialog.dates
                self.update_preview()
        finally:
            dialog.deleteLater()

    def update_preview(self):
        mode = self.mode.currentIndex()
        weekly = mode == 2 or (mode == 3 and self.unit.currentIndex() == 1)
        self.custom.setVisible(mode == 3)
        self.week.setVisible(weekly)
        days = [i for i, b in enumerate(self.days) if b.isChecked()] if weekly else []
        start = dt.datetime.combine(self.date.date().toPyDate(), self.time.time().toPyTime())
        self.rule = dict(start=start.isoformat(), step=self.step.value() if mode == 3 else 1,
                         days=list(range(5)) if mode in (1, 4) else days)
        self.coverage.setVisible(mode == 1)
        if mode == 1:
            self.rule["calendar"] = "CN"
        if self.exceptions:
            self.rule["exceptions"] = self.exceptions.copy()
        self.edit_dates.setText(f"例外日期 · {len(self.exceptions)}" if self.exceptions else "例外日期…")
        self.submit.setEnabled(False)
        if weekly and not days:
            self.preview.setText("请至少选择一天。")
            return
        if not recurrence.valid_rule(self.rule):
            self.preview.setText("请检查起始日期。")
            return
        try:
            stamp = self.now()
            lines = []
            keep = self.original and recurrence.keep_current(self.original, self.rule, stamp)
            if keep:
                stamp = max(stamp, self.original["slot"])
            for i in range(3):
                current = i == 0 and keep and self.original["later"] and self.original["at"] > self.now()
                value = self.original["at"] if current else recurrence.occurrence(self.rule, stamp, work=self.work)
                stamp = max(stamp, value)
                when = dt.datetime.fromtimestamp(value)
                tag = ("本次改期" if current and value != self.original["slot"]
                       else recurrence.date_label(self.rule, when.date(), self.work))
                suffix = f"   ·   {tag}" if tag and tag != "工作日" else ""
                lines.append(f"{when:%Y年%m月%d日}   周{recurrence.WEEK[when.weekday()]}    {when:%H:%M}{suffix}")
        except (OverflowError, OSError, ValueError):
            self.preview.setText("日期超出范围，请选择其他起始日期。")
            return
        self.preview.setText("\n".join(lines))
        self.submit.setEnabled(bool(self.text.text().strip()))

    def accept(self):
        self.update_preview()
        if self.submit.isEnabled():
            super().accept()
