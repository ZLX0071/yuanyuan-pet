"""单条和批量改期共用的本机时间选择器。"""
import datetime as dt

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QColor, QTextCharFormat
from PyQt6.QtWidgets import (QDateEdit, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QTimeEdit, QVBoxLayout)


def style_calendar(calendar):
    calendar.setStyleSheet("""
        QWidget#qt_calendar_navigationbar, QToolButton {background:#e5f2eb; color:#285244;}
        QToolButton:hover {background:#cce6d7;}
        QAbstractItemView {background:#fffdfa; alternate-background-color:#f6ede1;
            color:#46362e; selection-background-color:#366859; selection-color:white;}
        QAbstractItemView:disabled {color:#94867d;}
    """)
    weekend = QTextCharFormat()
    weekend.setForeground(QColor("#995331"))
    for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
        calendar.setWeekdayTextFormat(day, weekend)


class ScheduleDialog(QDialog):
    def __init__(self, parent, rows, now, *, for_note=False, direct=False):
        super().__init__(parent)
        self.now = now
        self.target = None
        self.setWindowTitle("缘缘 · 设置提醒" if for_note else "缘缘 · 改期")
        self.setObjectName("sheet")
        self.setStyleSheet("""
            #sheet QAbstractSpinBox {padding:8px; border:1px solid #dfd1c0; border-radius:9px;}
            #sheet QAbstractSpinBox:focus {border-color:#366859;}
            #sheet QLabel#invalid {color:#a23822; background:#fae7df; padding:8px; border-radius:9px;}
            #sheet QPushButton#primary:disabled {background:#eee9e2; color:#857b73; border-color:#dfd1c0;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        title = QLabel("改期" if len(rows) == 1 else f"统一改期 · {len(rows)} 条")
        if for_note:
            title.setText("设置记事提醒")
        title.setObjectName("heading")
        layout.addWidget(title)
        if len(rows) == 1:
            detail = QLabel()
            detail.setTextFormat(Qt.TextFormat.PlainText)
            detail.setText(detail.fontMetrics().elidedText(" ".join(rows[0][2].split()), Qt.TextElideMode.ElideRight, 395))
            layout.addWidget(detail)
        times = {r[3] for r in rows if r[4]}
        original = next(iter(times)) if len(times) == 1 else None
        current = now()
        if original:
            subtitle = f"原定 {dt.datetime.fromtimestamp(original):%Y年%m月%d日 %H:%M}"
        elif times:
            subtitle = "所选提醒时间不同，确认后将统一到同一时间。"
        else:
            subtitle = "确认后移入「已延后」，到点再提醒。"
        layout.addWidget(QLabel("选择后返回编辑，保存记事才生效。" if for_note and not direct else subtitle))
        if any(row[1] == "repeat" for row in rows):
            layout.addWidget(QLabel("只改本次。跨过多个周期时，会合并为一次提醒。"))
        shortcuts = QHBoxLayout()
        self.presets = {}
        for minutes, label in ((10, "10 分钟"), (30, "30 分钟"), (60, "1 小时"), (120, "2 小时"), (0, "明天 09:00")):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _, m=minutes: self.preset(m))
            shortcuts.addWidget(b)
            self.presets[minutes] = b
        layout.addWidget(QLabel("从现在起"))
        layout.addLayout(shortcuts)
        layout.addWidget(QLabel("自定义日期与时间 · 本机时间"))
        fields = QHBoxLayout()
        self.date = QDateEdit()
        self.date.setDisplayFormat("yyyy年MM月dd日")
        self.date.setCalendarPopup(True)
        self.date.setAccessibleName("提醒日期")
        style_calendar(self.date.calendarWidget())
        self.time = QTimeEdit()
        self.time.setDisplayFormat("HH:mm")
        self.time.setAccessibleName("提醒时间")
        fields.addWidget(self.date, 3)
        fields.addWidget(self.time, 2)
        layout.addLayout(fields)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(38)
        layout.addWidget(self.preview)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("取消")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self.submit = QPushButton("选择时间" if for_note and not direct else "确认改期")
        self.submit.setObjectName("primary")
        self.submit.setDefault(True)
        self.submit.clicked.connect(self.accept)
        actions.addWidget(cancel)
        actions.addWidget(self.submit)
        layout.addLayout(actions)
        self.set_time(dt.datetime.fromtimestamp(original if original and original > current else current + 1800))
        self.date.dateChanged.connect(self.edited)
        self.time.timeChanged.connect(self.edited)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.validate)
        self.timer.start(1000)

    def preset(self, minutes):
        now = self.now()
        if minutes:
            value = dt.datetime.fromtimestamp(now + minutes * 60)
        else:
            tomorrow = dt.datetime.fromtimestamp(now).date() + dt.timedelta(days=1)
            value = dt.datetime.combine(tomorrow, dt.time(9))
        self.set_time(value)

    def set_time(self, value):
        self.seconds = 0
        self.date.setDate(value.date())
        self.time.setTime(value.time().replace(second=0, microsecond=0))
        self.seconds = value.second
        self.validate()

    def edited(self):
        # 快捷时长精确到秒。手动改日期或时间时按输入的整分钟安排。
        self.seconds = 0
        self.validate()

    def validate(self):
        value = dt.datetime.combine(self.date.date().toPyDate(), self.time.time().toPyTime()).replace(second=self.seconds)
        try:
            target = value.timestamp()
            valid = dt.datetime.fromtimestamp(target) == value
        except (OSError, ValueError, OverflowError):
            valid = False
        if not valid:
            message = "该本地时间不存在，请选择其他时间。"
        elif target <= self.now():
            valid = False
            message = "时间已过，请选择未来的日期和时间。"
        else:
            clock = value.strftime("%H:%M:%S" if self.seconds else "%H:%M")
            message = f"将在 {value:%Y年%m月%d日} {clock} 提醒"
        self.target = target if valid else None
        self.submit.setEnabled(valid)
        name = "mode" if valid else "invalid"
        if self.preview.objectName() != name:
            self.preview.setObjectName(name)
            self.preview.style().unpolish(self.preview)
            self.preview.style().polish(self.preview)
        self.preview.setText(message)

    def accept(self):
        self.validate()
        if self.target is not None:
            super().accept()
