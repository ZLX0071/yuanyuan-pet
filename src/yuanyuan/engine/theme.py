"""陪伴面板延伸出的奶油色窗口主题。"""
STYLE = """
QWidget#sheet, QDialog#sheet {background:#fbf6ee;}
#sheet QWidget {font-size:14px;}
#sheet QLabel, #sheet QAbstractSpinBox, #sheet QLineEdit, #sheet QPushButton, #sheet QTextEdit,
#sheet QTableWidget, #sheet QTabBar, #sheet QCheckBox, #sheet QComboBox {color:#46362e;}
#sheet QAbstractSpinBox {background:#fffefa; padding:4px; min-width:90px;}
#sheet QAbstractSpinBox QLineEdit {background:#fffefa; border:0; padding:0;}
#sheet QHeaderView::section, #sheet QTableCornerButton::section {background:#efe6da; color:#46362e;
 border:0; padding:4px;}
#sheet QTableWidget {gridline-color:#e6dace;}
#sheet QComboBox QAbstractItemView {background:#fffefa; color:#46362e; selection-background-color:#346657; selection-color:white;}
#sheet QMessageBox QLabel {color:palette(window-text);}
#sheet QLabel#heading {font-size:20px; font-weight:600;}
#sheet QLabel#mode {color:#346657; background:#e0eee6; padding:5px 11px; border-radius:11px;}
#sheet QTabWidget::pane {border:0;}
#sheet QTabBar::tab {padding:8px 20px; background:#efe6da; border-radius:9px; margin-right:5px;}
#sheet QTabBar::tab:selected, #sheet QPushButton#primary {background:#366859; color:white; border-color:#366859;}
#sheet QGroupBox {background:#fffdfa; border:1px solid #e6dace; border-radius:12px;
 margin-top:8px; padding:27px 10px 4px;}
#sheet QGroupBox::title {subcontrol-origin:margin; left:16px; top:17px; color:#885330; font-weight:bold;}
#sheet QTextEdit, #sheet QLineEdit, #sheet QTableWidget {background:#fffefa; border:1px solid #dfd1c0;
 border-radius:10px; padding:8px; selection-background-color:#346657; selection-color:white;}
#sheet QLineEdit:focus, #sheet QPushButton:focus {border-color:#366859;}
#sheet QPushButton {background:#fffdfa; border:1px solid #dfd1c0; border-radius:9px; padding:7px 13px;}
#sheet QPushButton:hover {background:#f6e4cc;}
#sheet QPushButton#primary:hover {background:#285244;}
#sheet QPushButton:disabled {color:#857b73; background:#eee9e2;}
#sheet QScrollArea {border:0; background:transparent;}
"""
