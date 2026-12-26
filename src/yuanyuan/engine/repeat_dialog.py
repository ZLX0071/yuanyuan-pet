"""重复事项编辑与后续日期预览。"""
import datetime as dt

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QComboBox, QDateEdit, QDialog, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

from yuanyuan.sense import recurrence
from .schedule_dialog import style_calendar


class RepeatDialog(QDialog):
    def __init__(self, parent, now, item=None):
        super().__init__(parent)
        self.now = now
        self.setWindowTitle("缘缘 · 重复提醒")
        self.setObjectName("sheet")
        self.setStyleSheet("""
            #sheet QPushButton:checked {background:#366859; color:white; border-color:#366859;}
            #sheet QAbstractSpinBox {padding:7px; border:1px solid #dfd1c0; border-radius:8px;}
            #sheet QPushButton#primary:disabled {background:#eee9e2; color:#857b73; border-color:#dfd1c0;}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(12)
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
        self.mode.addItems(["每天", "工作日（周一至周五）", "每周", "自定义"])
        root.addWidget(self.mode)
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
                                      1 if rule["days"] == list(range(5)) else 2 if rule["days"] else 0)
        root.addWidget(QLabel("接下来 3 次 · 本机时间"))
        self.preview = QLabel()
        self.preview.setObjectName("mode")
        self.preview.setMinimumHeight(78)
        root.addWidget(self.preview)
        root.addWidget(QLabel("保存后重新安排本次和后续提醒。" if item else "到点后可只延后或跳过本次，原周期不变。"))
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

    def update_preview(self):
        mode = self.mode.currentIndex()
        weekly = mode == 2 or (mode == 3 and self.unit.currentIndex() == 1)
        self.custom.setVisible(mode == 3)
        self.week.setVisible(weekly)
        days = [i for i, b in enumerate(self.days) if b.isChecked()] if weekly else []
        start = dt.datetime.combine(self.date.date().toPyDate(), self.time.time().toPyTime())
        self.rule = dict(start=start.isoformat(), step=self.step.value() if mode == 3 else 1,
                         days=list(range(5)) if mode == 1 else days)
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
            for _ in range(3):
                stamp = recurrence.occurrence(self.rule, stamp)
                when = dt.datetime.fromtimestamp(stamp)
                lines.append(f"{when:%Y年%m月%d日}   周{recurrence.WEEK[when.weekday()]}    {when:%H:%M}")
        except (OverflowError, OSError, ValueError):
            self.preview.setText("日期超出范围，请选择其他起始日期。")
            return
        self.preview.setText("\n".join(lines))
        self.submit.setEnabled(bool(self.text.text().strip()))

    def accept(self):
        self.update_preview()
        if self.submit.isEnabled():
            super().accept()
