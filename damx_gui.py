#!/usr/bin/env python3
"""
DAMX NitroSense Edition - Acoustic Fan Curves & Per-App Profiles
Official Acer NitroSense-inspired UI for Acer Nitro & Predator on Linux.
"""

import os
import sys
import math
import time
import json
import re
import fcntl
import socket
import logging
import glob
import platform
import shutil
import subprocess
from typing import Optional, Dict, Any, List, Tuple

# Fast-path IPC for --set-mode before importing PyQt6 (instant <20ms switch from widget/taskbar)
if "--set-mode" in sys.argv:
    _idx = sys.argv.index("--set-mode")
    if _idx + 1 < len(sys.argv):
        _target_mode = sys.argv[_idx + 1].strip().lower()
        _sock_path = f"/tmp/damx-profile-manager-ipc-{os.getuid()}"
        if _target_mode and os.path.exists(_sock_path):
            try:
                _s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                _s.settimeout(1.5)
                _s.connect(_sock_path)
                _s.sendall(f"SET_MODE:{_target_mode}\n".encode("utf-8"))
                _reply = _s.recv(512).decode("utf-8", errors="replace").strip()
                _s.close()
                if _reply.startswith("OK:"):
                    print(_reply)
                    sys.exit(0)
                print(_reply.removeprefix("ERR:") or "Falha ao aplicar o modo.", file=sys.stderr)
                sys.exit(1)
            except Exception:
                pass

        # The widget command must also finish when the GUI is not running.
        # Apply the profile directly instead of starting a long-lived GUI
        # process that leaves Plasma's executable data source waiting forever.
        if _target_mode:
            try:
                from damx_core import DAMXHardwareController
                from damx_autoprofile import AppRuleManager

                _hardware = DAMXHardwareController()
                if _hardware.is_on_ac() is False and _target_mode in {
                    "quiet", "balanced-performance", "performance", "turbo"
                }:
                    print("ERR:Este modo não está disponível na bateria.", file=sys.stderr)
                    sys.exit(1)
                _ok, _message = _hardware.set_thermal_profile(_target_mode)
                if not _ok:
                    print(f"ERR:{_message}", file=sys.stderr)
                    sys.exit(1)
                try:
                    _rules = AppRuleManager()
                    if _target_mode in _hardware.get_available_profiles():
                        _rules.config["default_profile"] = _target_mode
                        _rules.save_config()
                except Exception:
                    pass
                print(f"OK:{_target_mode}")
                sys.exit(0)
            except Exception as _error:
                print(f"ERR:{_error}", file=sys.stderr)
                sys.exit(1)

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QCheckBox, QComboBox, QStackedWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QDialog, QLineEdit,
    QFormLayout, QMessageBox, QGroupBox, QFrame, QRadioButton,
    QButtonGroup, QListWidget, QAbstractItemView, QSpinBox, QSlider,
    QScrollArea, QSystemTrayIcon, QMenu, QSizePolicy, QInputDialog, QFileDialog
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QPointF, QRectF
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush, QLinearGradient,
    QPainterPath, QIcon, QAction, QPixmap, QConicalGradient
)
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

if __package__:
    from .damx_core import DAMXHardwareController
    from .damx_autoprofile import AppRuleManager, AppProfileWatcher
    from .damx_games import find_installed_games
    from .damx_easyeffects import (get_easyeffects_command, get_output_presets, load_output_preset,
                                   get_last_loaded_output_preset, get_output_devices, get_default_output_device)
    from .damx_fancurve import FanCurve, FanCurveManager, FanCurveWorker, BUILTIN_CURVE_NAMES, DEFAULT_CURVE_NAME
    from .damx_i18n import (
        PRESET_EN_TO_PT, PRESET_PT_TO_EN, load_language, save_language,
        translate, translate_widget_tree,
    )
else:
    from damx_core import DAMXHardwareController
    from damx_autoprofile import AppRuleManager, AppProfileWatcher
    from damx_games import find_installed_games
    from damx_easyeffects import (get_easyeffects_command, get_output_presets, load_output_preset,
                                 get_last_loaded_output_preset, get_output_devices, get_default_output_device)
    from damx_fancurve import FanCurve, FanCurveManager, FanCurveWorker, BUILTIN_CURVE_NAMES, DEFAULT_CURVE_NAME
    from damx_i18n import (
        PRESET_EN_TO_PT, PRESET_PT_TO_EN, load_language, save_language,
        translate, translate_widget_tree,
    )

logger = logging.getLogger("DAMX-GUI")
BATTERY_RESTRICTED_MODES = frozenset({"quiet", "balanced-performance", "performance", "turbo"})


def _ui_language() -> str:
    app = QApplication.instance()
    language = app.property("damx_language") if app is not None else "pt"
    return language if language in ("pt", "en") else "pt"

NITROSENSE_STYLE = """
QMainWindow, QDialog {
    background-color: #0b0c10;
}

QWidget {
    color: #f0f2f5;
    font-family: 'Segoe UI', 'Ubuntu', 'Roboto', 'Noto Sans', sans-serif;
    font-size: 13px;
}

QLabel, QCheckBox, QRadioButton, QSlider {
    background-color: transparent;
}

/* --- Top NitroSense Header --- */
QFrame#nitroHeader {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #14151b, stop:0.65 #101116, stop:1 #1f0a10);
    border-bottom: 2px solid #e60023;
}

/* --- Left Navigation Sidebar --- */
QFrame#nitroSidebar {
    background-color: #101116;
    border-right: 1px solid #242731;
}

QPushButton.navBtn {
    background-color: transparent;
    color: #8c95a6;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 0px;
    padding: 15px 18px;
    text-align: left;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 1.2px;
}

QPushButton.navBtn:hover {
    background-color: rgba(230, 0, 35, 0.08);
    color: #ffffff;
}

QPushButton.navBtn:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(230, 0, 35, 0.24), stop:1 rgba(230, 0, 35, 0.03));
    color: #ffffff;
    border-left: 4px solid #e60023;
}

/* --- NitroSense Mode Selector Pills --- */
QPushButton.modePill {
    background-color: #161820;
    color: #9aa3b2;
    border: 1px solid #2a2e39;
    border-radius: 4px;
    padding: 7px 14px;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1px;
}

QPushButton.modePill:hover {
    border: 1px solid #e60023;
    color: #ffffff;
    background-color: #1e1418;
}

QPushButton.modePill:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #c8001e, stop:1 #ff1e38);
    color: #ffffff;
    border: 1px solid #ff4d63;
}

/* --- Cards & Panels --- */
QFrame.nitroCard {
    background-color: #13151b;
    border: 1px solid #242834;
    border-top: 2px solid #e60023;
    border-radius: 6px;
    padding: 12px;
}

QFrame.nitroCardBlue {
    background-color: #13151b;
    border: 1px solid #242834;
    border-top: 2px solid #00c8ff;
    border-radius: 6px;
    padding: 12px;
}

QFrame.nitroSubCard {
    background-color: #161820;
    border: 1px solid #272b38;
    border-radius: 6px;
    padding: 10px;
}

QFrame.nodeCard {
    background-color: #15171f;
    border: 1px solid #272c38;
    border-left: 3px solid #e60023;
    border-radius: 5px;
    padding: 8px 12px;
}

QFrame.nodeCard:hover {
    border: 1px solid #e60023;
    border-left: 3px solid #ff2e4c;
    background-color: #1b1d26;
}

QGroupBox {
    border: 1px solid #262a36;
    border-radius: 6px;
    margin-top: 16px;
    padding-top: 18px;
    padding-left: 12px;
    padding-right: 12px;
    padding-bottom: 12px;
    font-weight: 800;
    font-size: 12px;
    letter-spacing: 0.8px;
    color: #ff2e4c;
    background-color: #111319;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 3px 12px;
    background-color: #181a22;
    border: 1px solid #e60023;
    border-radius: 4px;
    color: #ffffff;
}

/* --- Buttons --- */
QPushButton {
    background-color: #1a1d26;
    color: #f0f2f5;
    border: 1px solid #2f3545;
    border-radius: 4px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 0.5px;
}

QPushButton:hover {
    background-color: #232734;
    border: 1px solid #e60023;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #11131a;
}

QPushButton.primaryVivid {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #c8001e, stop:1 #ff1e38);
    color: #ffffff;
    border: 1px solid #ff455e;
    border-radius: 4px;
    padding: 9px 20px;
    font-weight: 800;
    letter-spacing: 0.8px;
}

QPushButton.primaryVivid:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #e60023, stop:1 #ff3852);
    border: 1px solid #ffffff;
}

QPushButton.cyanVivid {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0099cc, stop:1 #00d4ff);
    color: #07090e;
    border: 1px solid #4be3ff;
    border-radius: 4px;
    padding: 9px 20px;
    font-weight: 800;
    letter-spacing: 0.8px;
}

QPushButton.cyanVivid:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00b8f0, stop:1 #5ce4ff);
    border: 1px solid #ffffff;
}

QPushButton.delBtn {
    background-color: #241217;
    color: #ff455e;
    border: 1px solid #6b1d29;
    border-radius: 4px;
    padding: 6px 12px;
    font-weight: 800;
}

QPushButton.delBtn:hover {
    background-color: #e60023;
    color: #ffffff;
    border: 1px solid #ffffff;
}

/* --- Tables --- */
QTableWidget {
    background-color: #111319;
    alternate-background-color: #151821;
    border: 1px solid #262a36;
    gridline-color: #1f232e;
    border-radius: 6px;
    selection-background-color: rgba(230, 0, 35, 0.25);
}

QHeaderView::section {
    background-color: #181b24;
    color: #ff2e4c;
    padding: 9px;
    border: none;
    border-bottom: 2px solid #e60023;
    font-weight: 800;
    font-size: 11px;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}

/* --- Inputs --- */
QLineEdit, QComboBox, QSpinBox {
    background-color: #161922;
    border: 1px solid #2d3240;
    border-radius: 4px;
    padding: 7px 12px;
    color: #ffffff;
    font-weight: 600;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #e60023;
    background-color: #1b1e28;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #161922;
    color: #ffffff;
    selection-background-color: #e60023;
    border: 1px solid #e60023;
}

/* --- Sliders --- */
QSlider::groove:horizontal {
    height: 6px;
    background: #232734;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c8ff, stop:0.6 #ff9900, stop:1 #e60023);
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 2px solid #e60023;
    width: 15px;
    height: 15px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 8px;
}

/* --- Scrollbars --- */
QScrollArea, QScrollArea > QWidget > QWidget {
    border: none;
    background-color: transparent;
}

QScrollBar:vertical {
    background: #101116;
    width: 8px;
    border-radius: 4px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #3a3f52;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #e60023;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}

/* --- Checkboxes & Radios --- */
QCheckBox, QRadioButton {
    spacing: 10px;
    font-size: 13px;
    font-weight: 600;
    color: #e0e4ec;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 3px;
    border: 1px solid #3c4254;
    background: #161922;
}

QCheckBox::indicator:checked {
    background: #e60023;
    border-color: #ff455e;
}

QRadioButton::indicator {
    width: 16px;
    height: 16px;
    border-radius: 9px;
    border: 2px solid #3c4254;
    background: #161922;
}

QRadioButton::indicator:checked {
    background: #e60023;
    border-color: #ffffff;
}
"""


class WatcherBridge(QObject):
    app_changed = pyqtSignal(object)


class NitroRadialGauge(QWidget):
    """
    Signature Acer NitroSense circular telemetry gauge.
    Displays live Temperature (°C) with a glowing segmented arc and Fan RPM below.
    """
    def __init__(self, title: str, accent_color: str = "#e60023", parent=None):
        super().__init__(parent)
        self.title = title
        self.accent_color = accent_color
        self.temp: float = 0.0
        self.rpm: int = 0
        self.fan_pct: int = 0
        self.setMinimumSize(220, 248)

    def set_metrics(self, temp: float, rpm: int, fan_pct: int = 0):
        self.temp = temp
        self.rpm = rpm
        self.fan_pct = fan_pct
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        # Carbon card background
        painter.setBrush(QBrush(QColor("#13151b")))
        painter.setPen(QPen(QColor("#242834"), 1))
        painter.drawRoundedRect(1, 1, w - 2, h - 2, 6, 6)

        # Top accent strip
        painter.fillRect(2, 2, w - 4, 3, QColor(self.accent_color))

        # Title at top with generous clearance
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Black))
        painter.setPen(QPen(QColor(self.accent_color)))
        painter.drawText(QRectF(0, 12, w, 20), Qt.AlignmentFlag.AlignCenter, self.title)

        # Gauge circle geometry with balanced top and bottom margins
        top_pad = 46
        bottom_pad = 60
        size = min(w - 48, h - top_pad - bottom_pad)
        if size < 64:
            return
        cx = w / 2.0
        cy = top_pad + size / 2.0
        rect = QRectF(cx - size / 2.0, cy - size / 2.0, size, size)

        # Outer dark track (240° sweep from 210° down to -30°)
        start_angle = 210 * 16
        total_span = -240 * 16

        track_pen = QPen(QColor("#222632"), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        painter.setPen(track_pen)
        painter.drawArc(rect, start_angle, total_span)

        # Tick marks around the gauge
        num_ticks = 24
        for i in range(num_ticks + 1):
            frac = i / num_ticks
            deg = 210.0 - frac * 240.0
            rad = math.radians(deg)
            r_outer = size / 2.0 + 8
            r_inner = size / 2.0 + (2 if i % 4 == 0 else 5)
            x1 = cx + r_inner * math.cos(rad)
            y1 = cy - r_inner * math.sin(rad)
            x2 = cx + r_outer * math.cos(rad)
            y2 = cy - r_outer * math.sin(rad)
            tick_color = QColor(self.accent_color) if i % 4 == 0 else QColor("#394052")
            painter.setPen(QPen(tick_color, 2 if i % 4 == 0 else 1))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # Active temperature arc (25°C to 100°C)
        t_norm = max(0.0, min(1.0, (self.temp - 25.0) / 75.0))
        if self.temp >= 85:
            arc_color = QColor("#ff1e38")
        elif self.temp >= 72:
            arc_color = QColor("#ff8c00")
        else:
            arc_color = QColor(self.accent_color)

        active_pen = QPen(arc_color, 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        painter.setPen(active_pen)
        painter.drawArc(rect, start_angle, int(total_span * t_norm))

        # Inner subtle ring
        inner_rect = rect.adjusted(14, 14, -14, -14)
        painter.setPen(QPen(QColor("#1e222d"), 1))
        painter.drawEllipse(inner_rect)

        # Center Temperature readout
        painter.setFont(QFont("Segoe UI", 22, QFont.Weight.Black))
        painter.setPen(QPen(QColor("#ffffff")))
        temp_str = f"{self.temp:.0f}°C" if self.temp > 0 else "--°C"
        painter.drawText(QRectF(cx - 55, cy - 22, 110, 32), Qt.AlignmentFlag.AlignCenter, temp_str)

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#8c95a6")))
        painter.drawText(QRectF(cx - 50, cy + 12, 100, 16), Qt.AlignmentFlag.AlignCenter, translate("TEMPERATURA", _ui_language()))

        # Bottom RPM & Fan % bar with comfortable bottom padding
        rpm_y = max(cy + size * 0.25 + 14, h - 54)
        painter.setFont(QFont("Segoe UI", 13, QFont.Weight.Black))
        painter.setPen(QPen(QColor("#ffffff")))
        pct_txt = f"  ({self.fan_pct}%)" if self.fan_pct > 0 else "  (AUTO)"
        painter.drawText(QRectF(0, rpm_y, w, 22), Qt.AlignmentFlag.AlignCenter, f"{self.rpm} RPM")

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor(self.accent_color)))
        painter.drawText(QRectF(0, rpm_y + 22, w, 16), Qt.AlignmentFlag.AlignCenter, f"{translate('VENTOINHA', _ui_language())}{pct_txt}")


class FanCurvePlotWidget(QWidget):
    """
    NitroSense-styled 2D acoustic fan curve plot with configurable cap marker and live CPU/GPU markers.
    """
    points_changed = pyqtSignal(object)

    def __init__(self, parent=None, editable: bool = False):
        super().__init__(parent)
        self.setMinimumHeight(235)
        self.curve_points: List[Tuple[int, int]] = []
        self.current_cpu_temp: float = 0.0
        self.current_gpu_temp: float = 0.0
        self.curve_name: str = "Silenciosa"
        self.acoustic_cap: int = 80
        self.editable = editable
        self._drag_index: Optional[int] = None
        self._hover_index: Optional[int] = None
        if editable:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def set_acoustic_cap(self, cap: int):
        self.acoustic_cap = max(50, min(100, int(cap)))
        self.update()

    def set_curve_points(self, points: List[Tuple[int, int]], name: str = ""):
        self.curve_points = sorted(points, key=lambda p: p[0])
        if name:
            self.curve_name = name
        self.update()

    def _plot_bounds(self):
        return 48.0, float(self.width() - 22), 28.0, float(self.height() - 32)

    def _point_position(self, point: Tuple[int, int]):
        left, right, top, bottom = self._plot_bounds()
        plot_w, plot_h = right - left, bottom - top
        temp, speed = point
        return (left + ((temp - 30) / 70.0) * plot_w,
                bottom - (speed / 100.0) * plot_h)

    def _nearest_point(self, x: float, y: float, radius: float = 14.0) -> Optional[int]:
        nearest, nearest_distance = None, radius * radius
        for index, point in enumerate(self.curve_points):
            px, py = self._point_position(point)
            distance = (px - x) ** 2 + (py - y) ** 2
            if distance <= nearest_distance:
                nearest, nearest_distance = index, distance
        return nearest

    def _position_to_point(self, x: float, y: float) -> Tuple[int, int]:
        left, right, top, bottom = self._plot_bounds()
        temp = round(30 + (max(left, min(right, x)) - left) / max(1.0, right - left) * 70)
        speed = round((bottom - max(top, min(bottom, y))) / max(1.0, bottom - top) * 100)
        return max(30, min(100, temp)), max(0, min(self.acoustic_cap, speed))

    def mousePressEvent(self, event):
        if not self.editable:
            return super().mousePressEvent(event)
        x, y = event.position().x(), event.position().y()
        index = self._nearest_point(x, y)
        if event.button() == Qt.MouseButton.RightButton:
            if index is not None and len(self.curve_points) > 2:
                self.curve_points.pop(index)
                self.update()
                self.points_changed.emit(list(self.curve_points))
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_index = index
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self.editable:
            return super().mouseMoveEvent(event)
        if self._drag_index is None:
            hovered = self._nearest_point(event.position().x(), event.position().y())
            if hovered != self._hover_index:
                self._hover_index = hovered
                self.update()
            self.setCursor(Qt.CursorShape.SizeAllCursor if hovered is not None else Qt.CursorShape.CrossCursor)
            return
        index = self._drag_index
        temp, speed = self._position_to_point(event.position().x(), event.position().y())
        if index > 0:
            temp = max(self.curve_points[index - 1][0] + 1, temp)
        if index + 1 < len(self.curve_points):
            temp = min(self.curve_points[index + 1][0] - 1, temp)
        self.curve_points[index] = (temp, speed)
        self.update()
        self.points_changed.emit(list(self.curve_points))
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_index = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if not self.editable or event.button() != Qt.MouseButton.LeftButton:
            return super().mouseDoubleClickEvent(event)
        if len(self.curve_points) >= 12:
            event.accept()
            return
        left, right, top, bottom = self._plot_bounds()
        x, y = event.position().x(), event.position().y()
        if not (left <= x <= right and top <= y <= bottom):
            return
        point = self._position_to_point(x, y)
        if all(abs(point[0] - existing[0]) >= 3 for existing in self.curve_points):
            self.curve_points.append(point)
            self.curve_points.sort(key=lambda p: p[0])
            self.update()
            self.points_changed.emit(list(self.curve_points))
        event.accept()

    def set_current_temps(self, cpu_temp: float, gpu_temp: float):
        self.current_cpu_temp = cpu_temp
        self.current_gpu_temp = gpu_temp
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        left, right, top, bottom = 48, 22, 28, 32
        plot_w = w - left - right
        plot_h = h - top - bottom
        if plot_w <= 10 or plot_h <= 10:
            return

        painter.fillRect(0, 0, w, h, QColor("#13151b"))
        painter.fillRect(left, top, plot_w, plot_h, QColor("#0b0c10"))

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#e0e4ec")))
        painter.drawText(left, top - 8, translate(f"CURVA ACÚSTICA: {self.curve_name.upper()}", _ui_language()))

        painter.setFont(QFont("Segoe UI", 8))
        pen_grid = QPen(QColor("#202430"), 1, Qt.PenStyle.DashLine)
        pen_text = QPen(QColor("#7e8796"))

        for speed in range(0, 101, 25):
            y = int(top + plot_h - (speed / 100.0) * plot_h)
            painter.setPen(pen_grid)
            painter.drawLine(left, y, left + plot_w, y)
            painter.setPen(pen_text)
            painter.drawText(6, y + 4, f"{speed}%")

        # Configurable Acoustic Cap line
        y_cap = int(top + plot_h - (self.acoustic_cap / 100.0) * plot_h)
        painter.setPen(QPen(QColor(230, 0, 35, 160), 1, Qt.PenStyle.DotLine))
        painter.drawLine(left, y_cap, left + plot_w, y_cap)
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#ff455e")))
        cap_label_y = y_cap + 11 if self.acoustic_cap >= 97 else y_cap - 3
        painter.drawText(left + plot_w - 104, cap_label_y, translate(f"TETO ACÚSTICO {self.acoustic_cap}%", _ui_language()))

        t_min, t_max = 30, 100
        painter.setFont(QFont("Segoe UI", 8))
        for temp in range(30, 101, 10):
            x = int(left + ((temp - t_min) / (t_max - t_min)) * plot_w)
            painter.setPen(pen_grid)
            painter.drawLine(x, top, x, top + plot_h)
            painter.setPen(pen_text)
            painter.drawText(x - 12, h - 10, f"{temp}°C")

        painter.setPen(QPen(QColor("#2c3140"), 1))
        painter.drawRect(left, top, plot_w, plot_h)

        if self.curve_points:
            screen_pts = []
            for t, s in self.curve_points:
                ct = max(t_min, min(t_max, t))
                cs = max(0, min(100, s))
                px = left + ((ct - t_min) / (t_max - t_min)) * plot_w
                py = (top + plot_h) - (cs / 100.0) * plot_h
                screen_pts.append(QPointF(px, py))

            path = QPainterPath()
            path.moveTo(screen_pts[0].x(), top + plot_h)
            for pt in screen_pts:
                path.lineTo(pt)
            path.lineTo(screen_pts[-1].x(), top + plot_h)
            path.closeSubpath()

            grad = QLinearGradient(0, top, 0, top + plot_h)
            grad.setColorAt(0.0, QColor(230, 0, 35, 95))
            grad.setColorAt(0.6, QColor(230, 0, 35, 30))
            grad.setColorAt(1.0, QColor(230, 0, 35, 5))
            painter.fillPath(path, QBrush(grad))

            painter.setPen(QPen(QColor("#ff1e38"), 3))
            for i in range(len(screen_pts) - 1):
                painter.drawLine(screen_pts[i], screen_pts[i + 1])

            for index, pt in enumerate(screen_pts):
                painter.setBrush(QBrush(QColor("#ffffff")))
                painter.setPen(QPen(QColor("#e60023"), 2))
                radius = 8 if self.editable and index in (self._hover_index, self._drag_index) else (7 if self.editable else 5)
                painter.drawEllipse(pt, radius, radius)
                if self.editable and index in (self._hover_index, self._drag_index):
                    temp, speed = self.curve_points[index]
                    painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                    painter.setPen(QColor("#ffffff"))
                    painter.drawText(int(pt.x()) + 10, int(pt.y()) - 8, f"{temp}°C · {speed}%")

        if self.current_cpu_temp > 0:
            cx = left + ((max(t_min, min(t_max, self.current_cpu_temp)) - t_min) / (t_max - t_min)) * plot_w
            painter.setPen(QPen(QColor("#00c8ff"), 2, Qt.PenStyle.DashLine))
            painter.drawLine(int(cx), top, int(cx), top + plot_h)
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.setPen(QColor("#00c8ff"))
            painter.drawText(int(cx) - 24, top + 14, f"CPU {self.current_cpu_temp:.0f}°")

        if self.current_gpu_temp > 0:
            gx = left + ((max(t_min, min(t_max, self.current_gpu_temp)) - t_min) / (t_max - t_min)) * plot_w
            painter.setPen(QPen(QColor("#ffaa00"), 2, Qt.PenStyle.DashLine))
            painter.drawLine(int(gx), top, int(gx), top + plot_h)
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.setPen(QColor("#ffaa00"))
            painter.drawText(int(gx) + 4, top + 28, f"GPU {self.current_gpu_temp:.0f}°")


class CustomCurveManagerDialog(QDialog):
    """Manage multiple named custom curves using direct graph editing."""
    def __init__(self, parent, curve_manager: FanCurveManager, active_curve: str,
                 initial_points: List[Tuple[int, int]]):
        super().__init__(parent)
        self.setWindowTitle("Gerenciar Curvas Personalizadas")
        self.resize(940, 610)
        self.setStyleSheet(NITROSENSE_STYLE)
        self.curve_manager = curve_manager
        self.curves = {
            name: [(int(point[0]), int(point[1])) for point in points]
            for name, points in curve_manager.config.get("custom_curves", {}).items()
        }
        self.current_name: Optional[str] = None
        self.selected_curve: Optional[str] = None
        self.renamed_curves: Dict[str, str] = {}
        self.initial_points = list(initial_points)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)
        heading = QLabel("CURVAS PERSONALIZADAS")
        heading.setStyleSheet("font-size: 16px; font-weight: 900; color: #ff2e4c;")
        root.addWidget(heading)
        intro = QLabel("Crie e edite várias curvas. Arraste os nós no gráfico para ajustar temperatura e velocidade.")
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #8c95a6;")
        root.addWidget(intro)

        body = QHBoxLayout()
        body.setSpacing(14)
        left_panel = QVBoxLayout()
        self.curve_list = QListWidget()
        self.curve_list.currentItemChanged.connect(self._on_curve_selected)
        left_panel.addWidget(self.curve_list, 1)
        self.new_btn = QPushButton("Nova curva")
        self.new_btn.clicked.connect(self._create_curve)
        left_panel.addWidget(self.new_btn)
        self.duplicate_btn = QPushButton("Duplicar curva")
        self.duplicate_btn.clicked.connect(self._duplicate_curve)
        left_panel.addWidget(self.duplicate_btn)
        self.rename_btn = QPushButton("Renomear")
        self.rename_btn.clicked.connect(self._rename_curve)
        left_panel.addWidget(self.rename_btn)
        self.delete_btn = QPushButton("Excluir curva")
        self.delete_btn.setProperty("class", "delBtn")
        self.delete_btn.clicked.connect(self._delete_curve)
        left_panel.addWidget(self.delete_btn)
        body.addLayout(left_panel, 0)

        right_panel = QVBoxLayout()
        self.current_curve_lbl = QLabel("")
        self.current_curve_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #e0e4ec;")
        right_panel.addWidget(self.current_curve_lbl)
        self.plot = FanCurvePlotWidget(self, editable=True)
        self.plot.set_acoustic_cap(curve_manager.get_acoustic_cap())
        self.plot.setMinimumSize(660, 390)
        self.plot.points_changed.connect(self._on_plot_points_changed)
        right_panel.addWidget(self.plot, 1)
        help_label = QLabel("Arrastar nó: editar · Duplo clique: adicionar nó · Clique direito no nó: excluir (mínimo 2, máximo 12)")
        help_label.setWordWrap(True)
        help_label.setStyleSheet("color: #8c95a6; font-size: 11px;")
        right_panel.addWidget(help_label)
        body.addLayout(right_panel, 1)
        root.addLayout(body, 1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.save_btn = QPushButton("Salvar alterações")
        self.save_btn.setProperty("class", "primaryVivid")
        self.save_btn.clicked.connect(self._save_and_accept)
        buttons.addWidget(self.save_btn)
        root.addLayout(buttons)

        self._populate_curve_list(active_curve)

    def _populate_curve_list(self, preferred: Optional[str] = None):
        self.curve_list.blockSignals(True)
        self.curve_list.clear()
        for name in self.curves:
            self.curve_list.addItem(name)
        target = preferred if preferred in self.curves else next(iter(self.curves), None)
        if target:
            matches = self.curve_list.findItems(target, Qt.MatchFlag.MatchExactly)
            if matches:
                self.curve_list.setCurrentItem(matches[0])
        self.curve_list.blockSignals(False)
        self._load_curve(target)

    def _save_current_points(self):
        if self.current_name and self.current_name in self.curves:
            self.curves[self.current_name] = list(self.plot.curve_points)

    def _load_curve(self, name: Optional[str]):
        self.current_name = name
        has_curve = bool(name and name in self.curves)
        self.current_curve_lbl.setText(name or "Nenhuma curva selecionada")
        self.plot.set_curve_points(self.curves[name] if has_curve else [], name or "")
        self.rename_btn.setEnabled(has_curve)
        self.duplicate_btn.setEnabled(has_curve)
        self.delete_btn.setEnabled(has_curve)
        self.save_btn.setEnabled(True)

    def _on_curve_selected(self, current, previous):
        self._save_current_points()
        self._load_curve(current.text() if current else None)

    def _on_plot_points_changed(self, points):
        if self.current_name:
            self.curves[self.current_name] = [(int(temp), int(speed)) for temp, speed in points]

    def _ask_name(self, title: str, prompt: str, initial: str = "") -> Optional[str]:
        language = getattr(self.parent(), "ui_language", "pt")
        name, accepted = QInputDialog.getText(
            self, translate(title, language), translate(prompt, language), text=initial
        )
        if not accepted:
            return None
        name = name.strip()
        if not name:
            return None
        if name in BUILTIN_CURVE_NAMES:
            QMessageBox.warning(
                self, translate("Nome reservado", language),
                translate("Esse nome pertence a uma curva predefinida.", language),
            )
            return None
        return name

    def _create_curve(self):
        name = self._ask_name("Nova curva", "Nome da curva:")
        if not name:
            return
        if name in self.curves:
            language = getattr(self.parent(), "ui_language", "pt")
            QMessageBox.warning(self, translate("Nome já utilizado", language),
                                translate("Já existe uma curva com esse nome.", language))
            return
        self._save_current_points()
        seed = list(self.plot.curve_points) or list(self.initial_points)
        self.curves[name] = seed
        self._populate_curve_list(name)

    def _duplicate_curve(self):
        if not self.current_name:
            return
        self._save_current_points()
        name = self._ask_name("Duplicar curva", "Nome da nova curva:", f"{self.current_name} (Cópia)")
        if not name:
            return
        if name in self.curves:
            language = getattr(self.parent(), "ui_language", "pt")
            QMessageBox.warning(self, translate("Nome já utilizado", language),
                                translate("Já existe uma curva com esse nome.", language))
            return
        self.curves[name] = list(self.curves[self.current_name])
        self._populate_curve_list(name)

    def _rename_curve(self):
        if not self.current_name:
            return
        old_name = self.current_name
        name = self._ask_name("Renomear curva", "Novo nome:", old_name)
        if not name or name == old_name:
            return
        if name in self.curves:
            language = getattr(self.parent(), "ui_language", "pt")
            QMessageBox.warning(self, translate("Nome já utilizado", language),
                                translate("Já existe uma curva com esse nome.", language))
            return
        self._save_current_points()
        self.curves[name] = self.curves.pop(old_name)
        self.renamed_curves[old_name] = name
        self._populate_curve_list(name)

    def _delete_curve(self):
        if not self.current_name:
            return
        name = self.current_name
        language = getattr(self.parent(), "ui_language", "pt")
        answer = QMessageBox.question(
            self, translate("Excluir curva", language),
            translate(f"Deseja excluir a curva '{name}'?", language),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.curves.pop(name, None)
        next_name = next(iter(self.curves), None)
        self._populate_curve_list(next_name)

    def _save_and_accept(self):
        self._save_current_points()
        self.selected_curve = self.current_name if self.current_name in self.curves else None
        self.curve_manager.replace_custom_curves(self.curves)
        self.accept()


class TemperatureHistoryWidget(QWidget):
    """
    NitroSense-styled rolling 90-second temperature history monitor.
    CPU in Electric Cyan (#00c8ff), GPU in Nitro Crimson (#ff1e38).
    """
    MAX_SAMPLES = 60

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(235)
        self._cpu_history: List[float] = []
        self._gpu_history: List[float] = []

    def add_sample(self, cpu_temp: float, gpu_temp: float):
        if cpu_temp > 0 or gpu_temp > 0 or not self._cpu_history:
            self._cpu_history.append(cpu_temp)
            self._gpu_history.append(gpu_temp)
            if len(self._cpu_history) > self.MAX_SAMPLES:
                self._cpu_history.pop(0)
            if len(self._gpu_history) > self.MAX_SAMPLES:
                self._gpu_history.pop(0)
            self.update()

    def _temp_to_y(self, temp: float, top: int, plot_h: int) -> float:
        t_min, t_max = 30.0, 100.0
        clamped = max(t_min, min(t_max, temp))
        return (top + plot_h) - ((clamped - t_min) / (t_max - t_min)) * plot_h

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        left, right, top, bottom = 46, 20, 28, 32
        plot_w = w - left - right
        plot_h = h - top - bottom
        if plot_w <= 10 or plot_h <= 10:
            return

        painter.fillRect(0, 0, w, h, QColor("#13151b"))
        painter.fillRect(left, top, plot_w, plot_h, QColor("#0b0c10"))

        painter.setFont(QFont("Segoe UI", 8))
        pen_grid = QPen(QColor("#202430"), 1, Qt.PenStyle.DashLine)
        pen_text = QPen(QColor("#7e8796"))

        for temp in [30, 50, 70, 90, 100]:
            y = int(self._temp_to_y(temp, top, plot_h))
            painter.setPen(pen_grid)
            painter.drawLine(left, y, left + plot_w, y)
            painter.setPen(pen_text)
            painter.drawText(6, y + 4, f"{temp}°C")

        for i in range(5):
            x = int(left + (i / 4.0) * plot_w)
            painter.setPen(pen_grid)
            painter.drawLine(x, top, x, top + plot_h)

        painter.setPen(pen_text)
        painter.drawText(left, h - 10, "-90s")
        painter.drawText(left + int(plot_w * 0.5) - 10, h - 10, "-45s")
        painter.drawText(left + plot_w - 30, h - 10, translate("Agora", _ui_language()))

        painter.setPen(QPen(QColor("#2c3140"), 1))
        painter.drawRect(left, top, plot_w, plot_h)

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#e0e4ec")))
        painter.drawText(left, top - 8, translate("MONITORAMENTO TÉRMICO EM TEMPO REAL", _ui_language()))

        def draw_line(history: List[float], color: str, label: str, label_x: int):
            n = len(history)
            if n == 0:
                return
            if n == 1:
                pt = QPointF(left + plot_w, self._temp_to_y(history[0], top, plot_h))
                painter.setBrush(QBrush(QColor(color)))
                painter.setPen(QPen(QColor("#ffffff"), 1))
                painter.drawEllipse(pt, 4, 4)
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                painter.setPen(QPen(QColor(color)))
                painter.drawText(label_x, top - 8, f"{label} {history[0]:.0f}°C")
                return

            pts = []
            for i, t in enumerate(history):
                x = left + (i / max(1, self.MAX_SAMPLES - 1)) * plot_w
                y = self._temp_to_y(t, top, plot_h)
                pts.append(QPointF(x, y))

            path = QPainterPath()
            path.moveTo(pts[0].x(), top + plot_h)
            for pt in pts:
                path.lineTo(pt)
            path.lineTo(pts[-1].x(), top + plot_h)
            path.closeSubpath()

            fill_color = QColor(color)
            fill_color.setAlpha(30)
            painter.fillPath(path, QBrush(fill_color))

            painter.setPen(QPen(QColor(color), 2.5))
            for i in range(len(pts) - 1):
                painter.drawLine(pts[i], pts[i + 1])

            last_pt = pts[-1]
            painter.setBrush(QBrush(QColor(color)))
            painter.setPen(QPen(QColor("#ffffff"), 1.5))
            painter.drawEllipse(last_pt, 4, 4)

            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.setPen(QPen(QColor(color)))
            painter.drawText(label_x, top - 8, f"{label} {history[-1]:.0f}°C")

        draw_line(self._cpu_history, "#00c8ff", "CPU", left + plot_w - 138)
        draw_line(self._gpu_history, "#ff1e38", "GPU", left + plot_w - 66)


class AddAppDialog(QDialog):
    def __init__(self, parent=None, available_profiles: Optional[List[str]] = None,
                 available_curves: Optional[List[str]] = None, existing_rule: Optional[Dict] = None,
                 available_audio_presets: Optional[List[str]] = None):
        super().__init__(parent)
        self.setWindowTitle("Configurar Regra de Aplicativo" if not existing_rule else "Editar Regra")
        self.resize(540, 460)
        self.setStyleSheet(NITROSENSE_STYLE)

        self.available_profiles = available_profiles or ["low-power", "quiet", "balanced", "balanced-performance"]
        self.available_curves = ["Padrão do Sistema"] + (available_curves or [
            "Eco",
            "Silenciosa",
            "Normal",
            "Desempenho",
            "Turbo",
            "Personalizado"
        ])
        self.existing_rule = existing_rule
        self.available_audio_presets = list(available_audio_presets or [])
        if existing_rule and existing_rule.get("audio_preset") and existing_rule["audio_preset"] not in self.available_audio_presets:
            self.available_audio_presets.append(existing_rule["audio_preset"])

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)

        header = QLabel("PERFIL DE DESEMPENHO & CURVA POR APLICATIVO")
        header.setStyleSheet("font-size: 15px; font-weight: 900; color: #ff2e4c; letter-spacing: 0.8px;")
        layout.addWidget(header)

        sub = QLabel("Quando este aplicativo abrir, o DAMX NitroSense ativará automaticamente o modo e a curva acústica selecionados.")
        sub.setStyleSheet("color: #8c95a6; font-size: 12px;")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        form = QFormLayout()
        form.setSpacing(12)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ex: Steam, Cyberpunk 2077, Blender, VS Code")
        form.addRow("Nome do App:", self.name_edit)

        self.pattern_edit = QLineEdit()
        self.pattern_edit.setPlaceholderText("Ex: steam, cyberpunk2077, blender, code")
        form.addRow("Executável / Processo:", self.pattern_edit)

        picker_layout = QHBoxLayout()
        self.pick_game_btn = QPushButton("Selecionar jogo instalado...")
        self.pick_game_btn.clicked.connect(self._open_installed_game_picker)
        picker_layout.addWidget(self.pick_game_btn)
        self.pick_proc_btn = QPushButton("Selecionar dos Apps Abertos Agora...")
        self.pick_proc_btn.clicked.connect(self._open_process_picker)
        picker_layout.addWidget(self.pick_proc_btn)
        form.addRow("", picker_layout)

        self.profile_combo = QComboBox()
        self.profile_combo.addItems(self.available_profiles)
        form.addRow("Modo NitroSense:", self.profile_combo)

        self.curve_combo = QComboBox()
        self.curve_combo.setProperty("damx_i18n_skip_combo_items", True)
        self.curve_combo.addItems(self.available_curves)
        form.addRow("Curva Térmica Acústica:", self.curve_combo)

        self.audio_preset_combo = None
        if self.available_audio_presets:
            self.audio_preset_combo = QComboBox()
            self.audio_preset_combo.addItem("Usar padrão de áudio", "")
            self.audio_preset_combo.addItems(self.available_audio_presets)
            form.addRow("Preset EasyEffects:", self.audio_preset_combo)

        layout.addLayout(form)
        layout.addStretch()

        btn_box = QHBoxLayout()
        btn_box.addStretch()

        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("SALVAR REGRA", self)
        self.save_btn.setProperty("class", "primaryVivid")
        self.save_btn.clicked.connect(self._save)
        btn_box.addWidget(self.save_btn)

        layout.addLayout(btn_box)

        if self.existing_rule:
            self.name_edit.setText(self.existing_rule.get("name", ""))
            self.pattern_edit.setText(self.existing_rule.get("pattern", ""))
            prof = self.existing_rule.get("profile", "")
            idx = self.profile_combo.findText(prof)
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)

            curv = self.existing_rule.get("fan_curve", "Padrão do Sistema")
            c_idx = self.curve_combo.findText(curv)
            if c_idx >= 0:
                self.curve_combo.setCurrentIndex(c_idx)
            if self.audio_preset_combo is not None:
                audio_preset = self.existing_rule.get("audio_preset", "")
                audio_index = self.audio_preset_combo.findText(audio_preset) if audio_preset else 0
                self.audio_preset_combo.setCurrentIndex(max(0, audio_index))

    def _open_installed_game_picker(self):
        games = find_installed_games()
        diag = QDialog(self)
        diag.setWindowTitle("Selecionar jogo instalado")
        diag.resize(520, 420)
        diag.setStyleSheet(NITROSENSE_STYLE)
        layout = QVBoxLayout(diag)
        note = QLabel("Escolha um jogo para preencher o nome e sugerir o processo. Confira o processo antes de salvar, pois o executável pode variar.")
        note.setWordWrap(True)
        layout.addWidget(note)
        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["Jogo", "Launcher"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setRowCount(len(games))
        for row, game in enumerate(games):
            table.setItem(row, 0, QTableWidgetItem(game["name"]))
            table.setItem(row, 1, QTableWidgetItem(game["launcher"]))
        if games:
            table.selectRow(0)
        layout.addWidget(table)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(diag.reject)
        buttons.addWidget(cancel)
        select = QPushButton("Usar jogo selecionado")
        select.setProperty("class", "primaryVivid")
        select.setEnabled(bool(games))
        buttons.addWidget(select)

        def use_game():
            row = table.currentRow()
            if row >= 0:
                name = games[row]["name"]
                self.name_edit.setText(name)
                suggested_pattern = re.sub(r"[^a-zA-Z0-9_-]", "", name).lower()
                self.pattern_edit.setText(suggested_pattern)
                diag.accept()

        select.clicked.connect(use_game)
        layout.addLayout(buttons)
        if self.parent() is not None and hasattr(self.parent(), "ui_language"):
            translate_widget_tree(diag, self.parent().ui_language)
        diag.exec()

    def _open_process_picker(self):
        diag = QDialog(self)
        diag.setWindowTitle("Selecione um Processo em Execução")
        diag.resize(420, 500)
        diag.setStyleSheet(NITROSENSE_STYLE)

        d_layout = QVBoxLayout(diag)
        filter_edit = QLineEdit()
        filter_edit.setPlaceholderText("Filtrar processos abertos...")
        d_layout.addWidget(filter_edit)

        list_widget = QListWidget()
        list_widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        import psutil
        procs = sorted(list({p.info['name'] for p in psutil.process_iter(['name']) if p.info.get('name')}))
        for pr in procs:
            list_widget.addItem(pr)

        def filter_list(text):
            for i in range(list_widget.count()):
                item = list_widget.item(i)
                item.setHidden(text.lower() not in item.text().lower())

        filter_edit.textChanged.connect(filter_list)
        d_layout.addWidget(list_widget)

        select_btn = QPushButton("SELECIONAR")
        select_btn.setProperty("class", "primaryVivid")

        def on_select():
            selected = list_widget.currentItem()
            if selected:
                proc_name = selected.text()
                self.pattern_edit.setText(proc_name)
                if not self.name_edit.text():
                    self.name_edit.setText(proc_name.capitalize())
                diag.accept()

        select_btn.clicked.connect(on_select)
        d_layout.addWidget(select_btn)
        if self.parent() is not None and hasattr(self.parent(), "ui_language"):
            translate_widget_tree(diag, self.parent().ui_language)
        diag.exec()

    def _save(self):
        name = self.name_edit.text().strip()
        pattern = self.pattern_edit.text().strip()
        if not name or not pattern:
            QMessageBox.warning(self, translate("Atenção", getattr(self.parent(), "ui_language", "pt")), translate("Preencha o Nome e o Executável/Processo.", getattr(self.parent(), "ui_language", "pt")))
            return
        self.accept()

    def get_rule_data(self) -> Dict[str, Any]:
        display_curve = self.curve_combo.currentText()
        curve = PRESET_EN_TO_PT.get(display_curve, display_curve)
        if curve == "System Default":
            curve = "Padrão do Sistema"
        return {
            "name": self.name_edit.text().strip(),
            "pattern": self.pattern_edit.text().strip().lower(),
            "profile": self.profile_combo.currentText(),
            "fan_curve": curve,
            "audio_preset": self.audio_preset_combo.currentText()
                if self.audio_preset_combo is not None and self.audio_preset_combo.currentData() != ""
                else "",
            "match_type": "name_or_cmdline",
            "enabled": True
        }


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DAMX NitroSense - Controle Térmico & Perfis")
        self.resize(1040, 780)
        self.setStyleSheet(NITROSENSE_STYLE)

        self._force_quit = False
        self._tray_notified = False
        self.tray_icon: Optional[QSystemTrayIcon] = None

        self.hardware = DAMXHardwareController()
        self.rule_manager = AppRuleManager()
        # The fallback at app startup is always balanced. Manual mode changes
        # replace this value; automatic AC/battery switches never do.
        self.rule_manager.config["default_profile"] = "balanced"
        self.rule_manager.save_config()
        self.curve_manager = FanCurveManager()
        # Start in the requested baseline mode. AC/battery automation can
        # replace it on the first metrics refresh when that feature is enabled.
        startup_ok, startup_msg = self.hardware.set_thermal_profile("balanced", allow_prompt=False)
        if not startup_ok:
            logger.warning("Could not apply balanced startup profile: %s", startup_msg)
        elif self.curve_manager.config.get("manage_os_power_profile", False):
            self.hardware.apply_cpu_tuning_for_profile("balanced", self.curve_manager.config)
        self.ui_language = load_language()

        self.bridge = WatcherBridge()
        self.bridge.app_changed.connect(self._on_app_state_changed)

        self.curve_worker = FanCurveWorker(self.curve_manager, self.hardware)
        if self.curve_manager.config.get("enabled", True):
            self.curve_worker.start()

        self.watcher = AppProfileWatcher(
            self.rule_manager,
            self.hardware,
            curve_worker=self.curve_worker,
            on_app_changed=lambda rule: self.bridge.app_changed.emit(rule)
        )
        self.watcher.set_fan_config(self.curve_manager.config)

        self._virtual_turbo_active: bool = False
        self.mode_buttons: Dict[str, QPushButton] = {}
        self.tray_mode_actions: Dict[str, QAction] = {}
        self.tray_preset_actions: Dict[str, QAction] = {}
        self.peak_cpu_temp: float = 0.0
        self.peak_gpu_temp: float = 0.0
        self._cpu_temp_sum: float = 0.0
        self._gpu_temp_sum: float = 0.0
        self._temp_samples: int = 0
        self._fan_zero_since: Dict[str, Optional[float]] = {"CPU": None, "GPU": None}
        self._prediction_test: Optional[Dict[str, Any]] = None
        self.session_mode_seconds: Dict[str, float] = {}
        self._last_stats_ts: float = time.monotonic()
        self._last_power_state: Optional[str] = None
        self._power_enforce_until: float = 0.0
        self._power_manual_override: bool = False
        self._active_app_rule: Optional[Dict[str, Any]] = None
        self._audio_restore_preset: Optional[str] = None
        self._audio_current_preset: Optional[str] = None
        self._audio_current_device: str = ""
        self._device_audio_restore_preset: Optional[str] = None

        self._init_ui()
        self._init_tray()
        self._apply_ui_language()
        self.watcher.start()

        self.language_timer = QTimer(self)
        self.language_timer.timeout.connect(self._refresh_localized_text)
        self.language_timer.setInterval(150)
        if self.ui_language == "en":
            self.language_timer.start()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._refresh_metrics)
        self.refresh_timer.start(1500)

        self.audio_device_timer = QTimer(self)
        self.audio_device_timer.timeout.connect(self._refresh_audio_device_state)
        self.audio_device_timer.setInterval(2500)
        if getattr(self, "_easyeffects_available", False):
            self.audio_device_timer.start()

        self._refresh_metrics()

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_vbox = QVBoxLayout(central)
        main_vbox.setContentsMargins(0, 0, 0, 0)
        main_vbox.setSpacing(0)

        # --- TOP NITROSENSE HEADER BAR ---
        header_frame = QFrame()
        header_frame.setObjectName("nitroHeader")
        header_frame.setFixedHeight(68)
        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(20, 8, 20, 8)
        h_layout.setSpacing(16)

        # NitroSense Brand Logo
        brand_box = QVBoxLayout()
        brand_box.setSpacing(1)
        logo_row = QHBoxLayout()
        logo_row.setSpacing(8)
        slash = QLabel("◢")
        slash.setStyleSheet("color: #e60023; font-size: 20px; font-weight: 900;")
        logo_row.addWidget(slash)

        app_title = QLabel("NITROSENSE")
        app_title.setStyleSheet("font-size: 21px; font-weight: 900; color: #ffffff; letter-spacing: 3px;")
        logo_row.addWidget(app_title)

        damx_tag = QLabel("DAMX")
        damx_tag.setStyleSheet("""
            background-color: #e60023;
            color: #ffffff;
            font-size: 10px;
            font-weight: 900;
            padding: 2px 6px;
            border-radius: 3px;
            letter-spacing: 1px;
        """)
        logo_row.addWidget(damx_tag)
        logo_row.addStretch()
        brand_box.addLayout(logo_row)

        title_sub = QLabel("CONTROLE TÉRMICO ACÚSTICO & PERFIS AUTOMÁTICOS")
        title_sub.setStyleSheet("font-size: 10px; color: #7e8796; font-weight: 700; letter-spacing: 1.4px;")
        brand_box.addWidget(title_sub)
        h_layout.addLayout(brand_box)

        h_layout.addStretch()

        # Quick Mode Switcher Pills in Header (NitroSense style)
        mode_lbl = QLabel("MODO:")
        mode_lbl.setStyleSheet("color: #8c95a6; font-weight: 800; font-size: 11px; letter-spacing: 1px;")
        h_layout.addWidget(mode_lbl)

        self.header_mode_group = QButtonGroup(self)
        self.header_mode_group.setExclusive(True)

        profile_labels = {
            "low-power": "ECO",
            "quiet": "SILENCIOSO",
            "balanced": "EQUILIBRADO",
            "balanced-performance": "DESEMPENHO",
            "performance": "DESEMPENHO",
            "turbo": "TURBO"
        }

        available = self.hardware.get_available_profiles()
        display_profiles = list(available)
        if "turbo" not in display_profiles:
            display_profiles.append("turbo")
        current_prof = self.hardware.get_current_profile()
        for prof in display_profiles:
            label = profile_labels.get(prof, prof.upper())
            btn = QPushButton(label)
            btn.setProperty("class", "modePill")
            btn.setCheckable(True)
            if prof == current_prof:
                btn.setChecked(True)
            btn.clicked.connect(lambda checked, p=prof: self._on_header_mode_clicked(p))
            self.header_mode_group.addButton(btn)
            self.mode_buttons[prof] = btn
            h_layout.addWidget(btn)

        # AC / Battery Badge
        self.power_badge = QLabel("⚡ AC")
        self.power_badge.setStyleSheet("""
            background-color: #161820;
            color: #00c8ff;
            border: 1px solid #2a2e39;
            border-radius: 4px;
            padding: 6px 10px;
            font-weight: 800;
            font-size: 11px;
        """)
        h_layout.addWidget(self.power_badge)

        main_vbox.addWidget(header_frame)

        # --- BODY: LEFT SIDEBAR + STACKED PAGES ---
        body_hbox = QHBoxLayout()
        body_hbox.setContentsMargins(0, 0, 0, 0)
        body_hbox.setSpacing(0)

        # Left Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("nitroSidebar")
        sidebar.setFixedWidth(226)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(0, 14, 0, 14)
        sb_layout.setSpacing(4)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.nav_buttons: List[QPushButton] = []
        nav_items = [
            ("🏠   PAINEL INICIAL", 0),
            ("🌀   CURVAS DE FAN", 1),
            ("🎮   PERFIS POR APP", 2),
            ("🎧   EASYEFFECTS", 3),
            ("🔋   RECURSOS ACER", 4),
            ("⚙️   SISTEMA", 5),
        ]

        for text, idx in nav_items:
            nb = QPushButton(text)
            nb.setProperty("class", "navBtn")
            nb.setCheckable(True)
            if idx == 0:
                nb.setChecked(True)
            nb.clicked.connect(lambda checked=False, i=idx: self._switch_page(i))
            self.nav_group.addButton(nb)
            self.nav_buttons.append(nb)
            sb_layout.addWidget(nb)

        sb_layout.addStretch()

        # Sidebar bottom status card
        self.sidebar_status_card = QFrame()
        self.sidebar_status_card.setProperty("class", "nitroSubCard")
        ssc_layout = QVBoxLayout(self.sidebar_status_card)
        ssc_layout.setContentsMargins(4, 4, 4, 4)
        ssc_layout.setSpacing(4)

        self.status_dot_lbl = QLabel("● MONITORAMENTO ATIVO")
        self.status_dot_lbl.setStyleSheet("color: #00e676; font-weight: 900; font-size: 10px; letter-spacing: 0.4px;")
        self.status_dot_lbl.setWordWrap(True)
        ssc_layout.addWidget(self.status_dot_lbl)

        self.status_label = QLabel("MODO: BALANCED")
        self.status_label.setStyleSheet("color: #ffffff; font-weight: 800; font-size: 11px;")
        self.status_label.setWordWrap(True)
        ssc_layout.addWidget(self.status_label)

        self.sidebar_curve_lbl = QLabel("Curva: Silenciosa")
        self.sidebar_curve_lbl.setStyleSheet("color: #8c95a6; font-size: 10px;")
        self.sidebar_curve_lbl.setWordWrap(True)
        ssc_layout.addWidget(self.sidebar_curve_lbl)

        sb_wrap = QHBoxLayout()
        sb_wrap.setContentsMargins(12, 0, 12, 0)
        sb_wrap.addWidget(self.sidebar_status_card)
        sb_layout.addLayout(sb_wrap)

        body_hbox.addWidget(sidebar)

        # Main Stacked Pages
        self.pages = QStackedWidget()
        self.pages.setContentsMargins(18, 16, 18, 16)

        self.page_home = QWidget()
        self._init_page_home()
        self.pages.addWidget(self.page_home)

        self.page_curves = QWidget()
        self._init_page_curves()
        self.pages.addWidget(self.page_curves)

        self.page_apps = QWidget()
        self._init_page_apps()
        self.pages.addWidget(self.page_apps)

        self.page_audio = QWidget()
        self._init_page_audio()
        self.pages.addWidget(self.page_audio)

        self.page_acer = QWidget()
        self._init_page_acer()
        self.pages.addWidget(self.page_acer)

        self.page_settings = QWidget()
        self._init_page_settings()
        self.pages.addWidget(self.page_settings)

        body_hbox.addWidget(self.pages, 1)
        main_vbox.addLayout(body_hbox, 1)

    def _switch_page(self, index: int):
        self.pages.setCurrentIndex(index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)

    _PRESET_SOURCE_ROLE = int(Qt.ItemDataRole.UserRole) + 41

    def _curve_preset_name(self) -> str:
        index = self.preset_combo.currentIndex()
        source = self.preset_combo.itemData(index, self._PRESET_SOURCE_ROLE) if index >= 0 else None
        display = self.preset_combo.currentText()
        return str(source or PRESET_EN_TO_PT.get(display, display))

    def _set_curve_preset_name(self, source_name: str) -> None:
        for index in range(self.preset_combo.count()):
            source = self.preset_combo.itemData(index, self._PRESET_SOURCE_ROLE)
            if source == source_name or self.preset_combo.itemText(index) == source_name:
                self.preset_combo.setCurrentIndex(index)
                return

    def _apply_ui_language(self) -> None:
        translate_widget_tree(self, self.ui_language)
        app = QApplication.instance()
        if app is not None:
            app.setProperty("damx_language", self.ui_language)
        # Keep the preset's Portuguese config key separate from its localized label.
        self.preset_combo.blockSignals(True)
        for index in range(self.preset_combo.count()):
            source = self.preset_combo.itemData(index, self._PRESET_SOURCE_ROLE)
            if source is None:
                source = self.preset_combo.itemText(index)
                self.preset_combo.setItemData(index, source, self._PRESET_SOURCE_ROLE)
            self.preset_combo.setItemText(index, translate(source, self.ui_language))
        self.preset_combo.blockSignals(False)
        for dialog in self.findChildren(AddAppDialog):
            self._apply_dialog_language(dialog)
        self.setWindowTitle(
            "DAMX NitroSense - Thermal Control & Profiles"
            if self.ui_language == "en"
            else "DAMX NitroSense - Controle Térmico & Perfis"
        )
        language_timer = getattr(self, "language_timer", None)
        if language_timer is not None:
            if self.ui_language == "en":
                language_timer.start()
            else:
                language_timer.stop()

    def _refresh_localized_text(self) -> None:
        if self.ui_language == "en":
            translate_widget_tree(self, self.ui_language)

    def _message(self, kind: str, title: str, message: str, *args):
        show = getattr(QMessageBox, kind)
        return show(
            self,
            translate(title, self.ui_language),
            translate(message, self.ui_language),
            *args,
        )

    def _on_language_changed(self, index: int) -> None:
        language = self.language_combo.itemData(index)
        if language not in ("pt", "en") or language == self.ui_language:
            return
        self.ui_language = language
        try:
            save_language(language)
        except OSError as exc:
            logger.warning("Could not save UI language preference: %s", exc)
        self._apply_ui_language()
        self._refresh_metrics()

    def _apply_dialog_language(self, dialog: "AddAppDialog") -> None:
        translate_widget_tree(dialog, self.ui_language)
        role = self._PRESET_SOURCE_ROLE
        dialog.curve_combo.blockSignals(True)
        for index in range(dialog.curve_combo.count()):
            source = dialog.curve_combo.itemData(index, role)
            if source is None:
                source = dialog.curve_combo.itemText(index)
                dialog.curve_combo.setItemData(index, source, role)
            dialog.curve_combo.setItemText(index, translate(source, self.ui_language))
        dialog.curve_combo.blockSignals(False)

    # --- PAGE 0: PAINEL INICIAL (Official NitroSense Dashboard) ---

    def _init_page_home(self):
        layout = QVBoxLayout(self.page_home)
        layout.setSpacing(14)

        # Gauges + Quick Summary Row
        gauges_row = QHBoxLayout()
        gauges_row.setSpacing(14)

        self.cpu_gauge = NitroRadialGauge("CPU", "#00c8ff", self)
        gauges_row.addWidget(self.cpu_gauge, 1)

        self.gpu_gauge = NitroRadialGauge("GPU", "#ff1e38", self)
        gauges_row.addWidget(self.gpu_gauge, 1)

        # Right-side Quick Control Panel (like NitroSense right summary column)
        quick_card = QFrame()
        quick_card.setProperty("class", "nitroCard")
        qc_layout = QVBoxLayout(quick_card)
        qc_layout.setSpacing(10)

        qc_title = QLabel("RESUMO NITROSENSE")
        qc_title.setStyleSheet("color: #ff2e4c; font-weight: 900; font-size: 12px; letter-spacing: 1.2px;")
        qc_layout.addWidget(qc_title)

        self.home_preset_lbl = QLabel("Curva Ativa: --")
        self.home_preset_lbl.setStyleSheet("color: #ffffff; font-weight: 700; font-size: 12px;")
        self.home_preset_lbl.setWordWrap(True)
        qc_layout.addWidget(self.home_preset_lbl)

        self.home_app_lbl = QLabel("App Monitorado: Nenhum")
        self.home_app_lbl.setStyleSheet("color: #8c95a6; font-size: 12px;")
        self.home_app_lbl.setWordWrap(True)
        qc_layout.addWidget(self.home_app_lbl)

        cap_val = self.curve_manager.get_acoustic_cap()
        self.home_cap_lbl = QLabel(f"Teto Acústico: Máximo {cap_val}% RPM")
        self.home_cap_lbl.setStyleSheet("color: #00c8ff; font-weight: 700; font-size: 11px;")
        qc_layout.addWidget(self.home_cap_lbl)

        self.home_prediction_lbl = QLabel("Previsão térmica: aguardando tendência")
        self.home_prediction_lbl.setStyleSheet("color: #8c95a6; font-weight: 700; font-size: 11px;")
        self.home_prediction_lbl.setWordWrap(True)
        qc_layout.addWidget(self.home_prediction_lbl)

        self.home_fan_warning_lbl = QLabel("")
        self.home_fan_warning_lbl.setStyleSheet("color: #ff5252; font-weight: 800; font-size: 11px;")
        self.home_fan_warning_lbl.setWordWrap(True)
        self.home_fan_warning_lbl.hide()
        qc_layout.addWidget(self.home_fan_warning_lbl)

        self.home_sys_lbl = QLabel("CPU: --%  |  RAM: --%  |  Bateria: --%")
        self.home_sys_lbl.setStyleSheet("color: #d8dde6; font-weight: 700; font-size: 11px;")
        self.home_sys_lbl.setWordWrap(True)
        qc_layout.addWidget(self.home_sys_lbl)

        peaks_row = QHBoxLayout()
        peaks_row.setSpacing(8)
        self.home_peaks_lbl = QLabel("Picos da Sessão: CPU --°C  |  GPU --°C")
        self.home_peaks_lbl.setStyleSheet("color: #ffaa00; font-weight: 700; font-size: 11px;")
        peaks_row.addWidget(self.home_peaks_lbl, 1)

        self.reset_peaks_btn = QPushButton("Zerar")
        self.reset_peaks_btn.setToolTip("Reiniciar os picos, médias e tempo por modo desta sessão")
        self.reset_peaks_btn.setFixedHeight(24)
        self.reset_peaks_btn.setStyleSheet("padding: 2px 10px; font-size: 11px;")
        self.reset_peaks_btn.clicked.connect(self._reset_temp_peaks)
        peaks_row.addWidget(self.reset_peaks_btn)
        qc_layout.addLayout(peaks_row)

        self.home_avg_lbl = QLabel("Média Térmica: CPU --°C  |  GPU --°C")
        self.home_avg_lbl.setStyleSheet("color: #9aa3b2; font-weight: 700; font-size: 11px;")
        qc_layout.addWidget(self.home_avg_lbl)

        self.home_mode_time_lbl = QLabel("Tempo por Modo: --")
        self.home_mode_time_lbl.setStyleSheet("color: #8c95a6; font-size: 11px;")
        self.home_mode_time_lbl.setWordWrap(True)
        qc_layout.addWidget(self.home_mode_time_lbl)

        qc_layout.addStretch()

        go_curves_btn = QPushButton("CONFIGURAR CURVAS DE FAN →")
        go_curves_btn.setProperty("class", "primaryVivid")
        go_curves_btn.clicked.connect(lambda: self._switch_page(1))
        qc_layout.addWidget(go_curves_btn)

        go_apps_btn = QPushButton("GERENCIAR PERFIS POR APP →")
        go_apps_btn.clicked.connect(lambda: self._switch_page(2))
        qc_layout.addWidget(go_apps_btn)

        gauges_row.addWidget(quick_card, 1)
        layout.addLayout(gauges_row)

        # Live Temperature History Graph on Home Dashboard
        self.temp_history_widget = TemperatureHistoryWidget(self)
        layout.addWidget(self.temp_history_widget, 1)

    # --- PAGE 1: CURVAS DE FAN ---

    def _init_page_curves(self):
        layout = QVBoxLayout(self.page_curves)
        layout.setSpacing(12)

        # Top Control Row
        top_ctrl = QHBoxLayout()

        self.enable_curve_cb = QCheckBox("Ativar Curva Acústica Dinâmica")
        self.enable_curve_cb.setStyleSheet("font-size: 14px; font-weight: 800; color: #ff2e4c;")
        self.enable_curve_cb.setChecked(self.curve_manager.config.get("enabled", True))
        self.enable_curve_cb.toggled.connect(self._toggle_curve_enabled)
        top_ctrl.addWidget(self.enable_curve_cb)

        top_ctrl.addStretch()

        p_lbl = QLabel("PRESET ACÚSTICO:")
        p_lbl.setStyleSheet("color: #8c95a6; font-weight: 800; font-size: 11px;")
        top_ctrl.addWidget(p_lbl)

        self.preset_combo = QComboBox()
        self.preset_combo.setProperty("damx_i18n_skip_combo_items", True)
        presets = list(self.curve_manager.config.get("presets", {}).keys())
        for source_name in presets:
            self.preset_combo.addItem(translate(source_name, self.ui_language))
            self.preset_combo.setItemData(
                self.preset_combo.count() - 1, source_name, self._PRESET_SOURCE_ROLE
            )
        current_preset = self.curve_manager.config.get("selected_preset_cpu", "Silenciosa")
        p_idx = self.preset_combo.findData(current_preset, self._PRESET_SOURCE_ROLE)
        if p_idx >= 0:
            self.preset_combo.setCurrentIndex(p_idx)
        self.preset_combo.currentTextChanged.connect(self._on_curve_preset_changed)
        top_ctrl.addWidget(self.preset_combo)

        layout.addLayout(top_ctrl)

        # Preset Info Card
        self.preset_info_card = QFrame()
        self.preset_info_card.setProperty("class", "nitroCard")
        pi_layout = QHBoxLayout(self.preset_info_card)
        pi_layout.setContentsMargins(12, 8, 12, 8)
        self.preset_info_lbl = QLabel("")
        self.preset_info_lbl.setStyleSheet("color: #d8dde6; font-size: 12px;")
        self.preset_info_lbl.setWordWrap(True)
        pi_layout.addWidget(self.preset_info_lbl, 1)
        layout.addWidget(self.preset_info_card)

        # Acoustic Options
        opt_row = QHBoxLayout()
        self.acoustic_smooth_cb = QCheckBox("Amortecimento Acústico Adaptativo (Anti-Pulsos)")
        self.acoustic_smooth_cb.setToolTip(
            "Silencioso/Normal: rampa suave (6% subida / 5% descida por passo de 1,5s) com filtro térmico contra picos curtos.\n"
            "Desempenho/Turbo: resposta térmica filtrada e rampa gradual para reduzir pulsos, mantendo prioridade para picos críticos de temperatura."
        )
        self.acoustic_smooth_cb.setChecked(self.curve_manager.config.get("acoustic_smoothing", True))
        self.acoustic_smooth_cb.toggled.connect(self._toggle_acoustic_smoothing)
        opt_row.addWidget(self.acoustic_smooth_cb)

        opt_row.addWidget(QLabel("Intervalo mínimo entre mudanças:"))
        self.fan_change_interval_spin = QSpinBox()
        self.fan_change_interval_spin.setRange(0, 10)
        self.fan_change_interval_spin.setSuffix(" s")
        self.fan_change_interval_spin.setToolTip(
            "Evita enviar comandos de rotação repetidos em sequência. "
            "Temperaturas de 85 °C ou mais ignoram este intervalo por segurança. 0 desativa o limite."
        )
        self.fan_change_interval_spin.setValue(int(self.curve_manager.config.get("minimum_change_interval_seconds", 3)))
        self.fan_change_interval_spin.valueChanged.connect(self._on_fan_change_interval_changed)
        opt_row.addWidget(self.fan_change_interval_spin)

        self.sync_mode_cb = QCheckBox("Alinhar curva ao modo Acer (Eco / Silencioso / Equilibrado / Desempenho)")
        self.sync_mode_cb.setChecked(self.curve_manager.config.get("sync_with_acer_mode", True))
        self.sync_mode_cb.toggled.connect(self._toggle_sync_with_acer_mode)
        opt_row.addWidget(self.sync_mode_cb)
        opt_row.addStretch()

        self.auto_btn = QPushButton("Restaurar Modo Automático (BIOS)")
        self.auto_btn.clicked.connect(self._restore_auto_fans)
        opt_row.addWidget(self.auto_btn)

        layout.addLayout(opt_row)

        self.predictive_fan_cb = QCheckBox("Antecipar aumento de temperatura (somente Desempenho/Turbo)")
        self.predictive_fan_cb.setToolTip(
            "Estima a tendência usando várias leituras recentes para filtrar oscilações. "
            "Prevê uma subida curta e limitada após detectar aquecimento contínuo. "
            "A previsão é limitada e só atua nas curvas de Desempenho/Turbo."
        )
        self.predictive_fan_cb.setChecked(self.curve_manager.config.get("predictive_fan_enabled", True))
        self.predictive_fan_cb.toggled.connect(self._toggle_predictive_fan)
        layout.addWidget(self.predictive_fan_cb)

        prediction_test_group = QGroupBox("TESTE COMPARATIVO DA PREVISÃO")
        prediction_test_layout = QHBoxLayout(prediction_test_group)
        self.prediction_test_duration_spin = QSpinBox()
        self.prediction_test_duration_spin.setRange(30, 600)
        self.prediction_test_duration_spin.setValue(60)
        self.prediction_test_duration_spin.setSuffix(" s por etapa")
        prediction_test_layout.addWidget(QLabel("Duração:"))
        prediction_test_layout.addWidget(self.prediction_test_duration_spin)
        self.prediction_test_start_btn = QPushButton("Iniciar comparação")
        self.prediction_test_start_btn.setProperty("class", "cyanVivid")
        self.prediction_test_start_btn.clicked.connect(self._start_prediction_test)
        prediction_test_layout.addWidget(self.prediction_test_start_btn)
        self.prediction_test_stop_btn = QPushButton("Parar teste")
        self.prediction_test_stop_btn.setEnabled(False)
        self.prediction_test_stop_btn.clicked.connect(self._stop_prediction_test)
        prediction_test_layout.addWidget(self.prediction_test_stop_btn)
        self.prediction_test_status_lbl = QLabel("Compara quatro etapas alternadas e ignora os primeiros 10 s de cada etapa.")
        self.prediction_test_status_lbl.setWordWrap(True)
        prediction_test_layout.addWidget(self.prediction_test_status_lbl, 1)
        layout.addWidget(prediction_test_group)

        # Fan Curve Plot
        self.curve_plot = FanCurvePlotWidget(self)
        self.curve_plot.set_acoustic_cap(self.curve_manager.get_acoustic_cap(current_preset))
        initial_curve = self.curve_manager.get_curve(current_preset)
        self.curve_plot.set_curve_points(initial_curve.points, current_preset)
        layout.addWidget(self.curve_plot)

        self._update_preset_info_text(current_preset)

        manage_row = QHBoxLayout()
        manage_row.addStretch()
        self.manage_custom_curves_btn = QPushButton("Gerenciar curvas personalizadas...")
        self.manage_custom_curves_btn.setProperty("class", "primaryVivid")
        self.manage_custom_curves_btn.clicked.connect(self._open_custom_curve_manager)
        manage_row.addWidget(self.manage_custom_curves_btn)
        layout.addLayout(manage_row)
        layout.addStretch(1)

    # --- PAGE 2: PERFIS POR APP ---

    def _init_page_apps(self):
        layout = QVBoxLayout(self.page_apps)
        layout.setSpacing(14)

        header_row = QHBoxLayout()
        self.enable_watcher_cb = QCheckBox("Ativar Troca Automática de Modos & Curvas por Aplicativo")
        self.enable_watcher_cb.setStyleSheet("font-size: 14px; font-weight: 800; color: #ff2e4c;")
        self.enable_watcher_cb.setChecked(self.rule_manager.config.get("enabled", True))
        self.enable_watcher_cb.toggled.connect(self._toggle_watcher_enabled)
        header_row.addWidget(self.enable_watcher_cb)
        header_row.addStretch()

        self.matched_app_label = QLabel("Nenhum app monitorado em execução")
        self.matched_app_label.setStyleSheet("color: #8c95a6; font-style: italic;")
        header_row.addWidget(self.matched_app_label)
        self.conflict_check_btn = QPushButton("Diagnosticar conflitos")
        self.conflict_check_btn.clicked.connect(self._show_rule_conflicts)
        header_row.addWidget(self.conflict_check_btn)
        layout.addLayout(header_row)

        self.conflict_status_lbl = QLabel("")
        self.conflict_status_lbl.setWordWrap(True)
        layout.addWidget(self.conflict_status_lbl)

        self.app_table = QTableWidget()
        self.app_table.setAlternatingRowColors(True)
        self.app_table.setColumnCount(6)
        self.app_table.setHorizontalHeaderLabels(["Ativo", "Aplicativo / Jogo", "Processo", "Modo NitroSense", "Curva Associada", "Preset de Áudio"])
        self.app_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.app_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.app_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.app_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.app_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.app_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self.app_table)

        actions_row = QHBoxLayout()

        self.add_app_btn = QPushButton("+ ADICIONAR APLICATIVO")
        self.add_app_btn.setProperty("class", "primaryVivid")
        self.add_app_btn.clicked.connect(self._on_add_app)
        actions_row.addWidget(self.add_app_btn)

        self.installed_games_btn = QPushButton("Listar jogos instalados")
        self.installed_games_btn.clicked.connect(self._show_installed_games)
        actions_row.addWidget(self.installed_games_btn)

        self.edit_app_btn = QPushButton("Editar Regra")
        self.edit_app_btn.clicked.connect(self._on_edit_app)
        actions_row.addWidget(self.edit_app_btn)

        self.remove_app_btn = QPushButton("Remover Regra")
        self.remove_app_btn.setProperty("class", "delBtn")
        self.remove_app_btn.clicked.connect(self._on_remove_app)
        actions_row.addWidget(self.remove_app_btn)

        actions_row.addStretch()

        self.test_app_btn = QPushButton("Testar Regra Selecionada")
        self.test_app_btn.clicked.connect(self._on_test_rule)
        actions_row.addWidget(self.test_app_btn)

        layout.addLayout(actions_row)
        self._load_app_table()

    def _show_installed_games(self):
        games = find_installed_games()
        dialog = QDialog(self)
        dialog.setWindowTitle("Jogos instalados")
        dialog.resize(560, 420)
        layout = QVBoxLayout(dialog)
        note = QLabel("Jogos encontrados nos metadados locais da Steam, Heroic e Lutris.")
        note.setWordWrap(True)
        layout.addWidget(note)
        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["Jogo", "Launcher"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setRowCount(len(games))
        for row, game in enumerate(games):
            table.setItem(row, 0, QTableWidgetItem(game["name"]))
            table.setItem(row, 1, QTableWidgetItem(game["launcher"]))
        layout.addWidget(table)
        if not games:
            empty = QLabel("Nenhum jogo instalado foi encontrado. Verifique se os launchers usam os diretórios padrão.")
            empty.setWordWrap(True)
            layout.addWidget(empty)
        close_btn = QPushButton("Fechar")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
        translate_widget_tree(dialog, self.ui_language)
        dialog.exec()

    # --- PAGE 3: RECURSOS ACER NITROSENSE ---

    def _init_page_audio(self):
        layout = QVBoxLayout(self.page_audio)
        layout.setSpacing(14)

        title = QLabel("EASYEFFECTS — PRESETS DE ÁUDIO")
        title.setStyleSheet("font-size: 16px; font-weight: 900; color: #ff2e4c;")
        layout.addWidget(title)
        description = QLabel(
            "Escolha um preset padrão. Regras por aplicativo têm prioridade; sem uma regra específica, "
            "o DAMX usa o preset associado à saída atual e depois o padrão global."
        )
        description.setWordWrap(True)
        description.setStyleSheet("color: #8c95a6;")
        layout.addWidget(description)

        self.audio_not_installed_lbl = QLabel(
            "EasyEffects não foi detectado. Instale-o para listar e aplicar presets de áudio."
        )
        self.audio_not_installed_lbl.setWordWrap(True)
        self.audio_not_installed_lbl.setStyleSheet("color: #ffb300; font-weight: 700;")
        layout.addWidget(self.audio_not_installed_lbl)

        group = QGroupBox("PRESET DE ÁUDIO PADRÃO")
        group_layout = QVBoxLayout(group)
        group_layout.setSpacing(10)
        help_label = QLabel(
            "Usado como fallback quando não há preset definido para o aplicativo nem para a saída atual."
        )
        help_label.setWordWrap(True)
        help_label.setStyleSheet("color: #8c95a6;")
        group_layout.addWidget(help_label)

        row = QHBoxLayout()
        self.default_audio_preset_combo = QComboBox()
        self.default_audio_preset_combo.setMinimumWidth(240)
        self.default_audio_preset_combo.currentIndexChanged.connect(self._on_default_audio_preset_changed)
        row.addWidget(self.default_audio_preset_combo, 1)
        self.audio_refresh_btn = QPushButton("Atualizar lista")
        self.audio_refresh_btn.clicked.connect(self._refresh_easyeffects_presets)
        row.addWidget(self.audio_refresh_btn)
        self.audio_apply_btn = QPushButton("Aplicar preset padrão")
        self.audio_apply_btn.setProperty("class", "primaryVivid")
        self.audio_apply_btn.clicked.connect(self._apply_default_audio_preset)
        row.addWidget(self.audio_apply_btn)
        group_layout.addLayout(row)
        layout.addWidget(group)

        self.audio_status_lbl = QLabel("")
        self.audio_status_lbl.setWordWrap(True)
        layout.addWidget(self.audio_status_lbl)

        device_group = QGroupBox("PRESETS POR DISPOSITIVO DE SAÍDA")
        self.audio_device_group = device_group
        device_layout = QVBoxLayout(device_group)
        device_layout.setSpacing(10)
        device_help = QLabel(
            "Associe um preset a cada saída. O DAMX detecta a troca do dispositivo padrão e aplica a associação; regras específicas de aplicativo têm prioridade."
        )
        device_help.setWordWrap(True)
        device_help.setStyleSheet("color: #8c95a6;")
        device_layout.addWidget(device_help)

        device_form = QHBoxLayout()
        self.audio_device_combo = QComboBox()
        self.audio_device_combo.setMinimumWidth(220)
        device_form.addWidget(self.audio_device_combo, 1)
        self.audio_device_preset_combo = QComboBox()
        self.audio_device_preset_combo.setMinimumWidth(180)
        self.audio_device_preset_combo.addItem("Selecionar preset...", "")
        for preset in get_output_presets():
            self.audio_device_preset_combo.addItem(preset, preset)
        device_form.addWidget(self.audio_device_preset_combo, 1)
        self.audio_device_save_btn = QPushButton("Salvar associação")
        self.audio_device_save_btn.clicked.connect(self._save_audio_device_preset)
        device_form.addWidget(self.audio_device_save_btn)
        self.audio_device_refresh_btn = QPushButton("Atualizar dispositivos")
        self.audio_device_refresh_btn.clicked.connect(self._refresh_audio_devices)
        device_form.addWidget(self.audio_device_refresh_btn)
        device_layout.addLayout(device_form)

        self.audio_device_table = QTableWidget()
        self.audio_device_table.setColumnCount(2)
        self.audio_device_table.setHorizontalHeaderLabels(["Dispositivo", "Preset EasyEffects"])
        self.audio_device_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.audio_device_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.audio_device_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.audio_device_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.audio_device_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        device_layout.addWidget(self.audio_device_table)
        self.audio_device_remove_btn = QPushButton("Remover associação selecionada")
        self.audio_device_remove_btn.clicked.connect(self._remove_audio_device_preset)
        device_layout.addWidget(self.audio_device_remove_btn, alignment=Qt.AlignmentFlag.AlignRight)
        self.audio_device_status_lbl = QLabel("")
        self.audio_device_status_lbl.setWordWrap(True)
        device_layout.addWidget(self.audio_device_status_lbl)
        layout.addWidget(device_group)
        layout.addStretch()

        self._refresh_easyeffects_presets()
        self._refresh_audio_devices()
        self._audio_current_device = get_default_output_device()
        if self._audio_current_device:
            self._refresh_audio_device_state(force=True)

    def _init_page_acer(self):
        layout = QVBoxLayout(self.page_acer)
        layout.setSpacing(14)

        feats = self.hardware.get_nitro_features()

        # Battery Health & Calibration Group
        bat_group = QGroupBox("GERENCIAMENTO E SAÚDE DA BATERIA")
        bg_layout = QVBoxLayout(bat_group)
        bg_layout.setSpacing(12)

        self.bat_limiter_cb = QCheckBox("Limite de Carga da Bateria (80%) — Protege a vida útil da bateria")
        self.bat_limiter_cb.setChecked(feats.get("battery_limiter", False))
        self.bat_limiter_cb.setEnabled(feats.get("has_battery_limiter", False))
        self.bat_limiter_cb.toggled.connect(self._on_bat_limiter_toggled)
        bg_layout.addWidget(self.bat_limiter_cb)

        lim_desc = QLabel("Recomendado se você usa o notebook na tomada a maior parte do tempo. Interrompe a carga em 80% para evitar desgaste prematuro das células.")
        lim_desc.setStyleSheet("color: #8c95a6; font-size: 11px; margin-left: 28px;")
        lim_desc.setWordWrap(True)
        bg_layout.addWidget(lim_desc)

        self.bat_calibration_cb = QCheckBox("Calibração de Bateria Acer (Ciclo completo de descarga/recarga)")
        self.bat_calibration_cb.setChecked(feats.get("battery_calibration", False))
        self.bat_calibration_cb.setEnabled(feats.get("has_battery_calibration", False))
        self.bat_calibration_cb.toggled.connect(self._on_bat_calibration_toggled)
        bg_layout.addWidget(self.bat_calibration_cb)

        cal_desc = QLabel("Mantenha o carregador conectado ao ativar. O notebook descarregará e recarregará a bateria para recalibrar a leitura de porcentagem.")
        cal_desc.setStyleSheet("color: #8c95a6; font-size: 11px; margin-left: 28px;")
        cal_desc.setWordWrap(True)
        bg_layout.addWidget(cal_desc)

        layout.addWidget(bat_group)

        # Power-Off USB Charging & Keyboard Backlight Group
        hw_group = QGroupBox("CARREGAMENTO USB & ILUMINAÇÃO DO TECLADO")
        hg_layout = QVBoxLayout(hw_group)
        hg_layout.setSpacing(12)

        usb_row = QHBoxLayout()
        usb_lbl = QLabel("Carregamento USB com Notebook Desligado (Power-Off USB Charging):")
        usb_lbl.setStyleSheet("font-weight: 700; color: #e0e4ec;")
        usb_row.addWidget(usb_lbl)
        usb_row.addStretch()

        self.usb_charging_combo = QComboBox()
        self.usb_charging_combo.addItem("Desativado (0%)", 0)
        self.usb_charging_combo.addItem("Ativo até 10% de bateria", 10)
        self.usb_charging_combo.addItem("Ativo até 20% de bateria", 20)
        self.usb_charging_combo.addItem("Ativo até 30% de bateria", 30)
        curr_usb = feats.get("usb_charging", 0)
        usb_idx = self.usb_charging_combo.findData(curr_usb)
        if usb_idx >= 0:
            self.usb_charging_combo.setCurrentIndex(usb_idx)
        self.usb_charging_combo.setEnabled(feats.get("has_usb_charging", False))
        self.usb_charging_combo.currentIndexChanged.connect(self._on_usb_charging_changed)
        usb_row.addWidget(self.usb_charging_combo)
        hg_layout.addLayout(usb_row)

        self.kbd_timeout_cb = QCheckBox("Desligar luz de fundo do teclado automaticamente após 30 segundos sem uso")
        self.kbd_timeout_cb.setChecked(feats.get("backlight_timeout", False))
        self.kbd_timeout_cb.setEnabled(feats.get("has_backlight_timeout", False))
        self.kbd_timeout_cb.toggled.connect(self._on_kbd_timeout_toggled)
        hg_layout.addWidget(self.kbd_timeout_cb)

        layout.addWidget(hw_group)

        # Driver & Hardware Summary Card
        drv_group = QGroupBox("INFORMAÇÕES DO MÓDULO ACER NITROSENSE")
        dv_layout = QVBoxLayout(drv_group)
        self.driver_ver_lbl = QLabel(
            f"Driver Linuwu-Sense / Acer-WMI versão: {feats.get('driver_version', 'N/A')}"
        )
        self.driver_ver_lbl.setStyleSheet("color: #00c8ff; font-weight: 700;")
        dv_layout.addWidget(self.driver_ver_lbl)
        layout.addWidget(drv_group)

        layout.addStretch()

    # --- PAGE 4: SISTEMA & INTEGRAÇÃO ---

    def _init_page_settings(self):
        # ── Outer: page_settings holds only the scroll area ──────────────────
        outer = QVBoxLayout(self.page_settings)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 6, 14, 20)
        layout.setSpacing(16)

        scroll.setWidget(content)
        outer.addWidget(scroll)

        language_group = QGroupBox("LANGUAGE / IDIOMA")
        language_layout = QHBoxLayout(language_group)
        language_layout.addWidget(QLabel("Idioma da interface:"))
        self.language_combo = QComboBox()
        self.language_combo.addItem("Português (Brasil)", "pt")
        self.language_combo.addItem("English", "en")
        language_index = self.language_combo.findData(self.ui_language)
        if language_index >= 0:
            self.language_combo.setCurrentIndex(language_index)
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        language_layout.addWidget(self.language_combo)
        language_layout.addStretch()
        layout.addWidget(language_group)

        # ── Helper: uniform inner margins for every group ─────────────────────
        def _group_layout(grp: QGroupBox, spacing: int = 10) -> QVBoxLayout:
            gl = QVBoxLayout(grp)
            gl.setContentsMargins(16, 8, 16, 14)
            gl.setSpacing(spacing)
            return gl

        # ── 1. OS Power Profile ───────────────────────────────────────────────
        os_power_group = QGroupBox("CONTROLE DE PERFIL DE ENERGIA DO SISTEMA")
        op_layout = _group_layout(os_power_group, 10)
        op_sub = QLabel(
            "A troca entre perfis de energia é controlada pela seção Energia Automática. "
            "A opção abaixo habilita ajustes adicionais de EPP e Turbo Boost para o modo ativo."
        )
        op_sub.setStyleSheet("color: #8c95a6;")
        op_sub.setWordWrap(True)
        op_layout.addWidget(op_sub)

        self.manage_os_power_cb = QCheckBox(
            "Permitir que o DAMX ajuste EPP e Turbo Boost conforme o modo selecionado"
        )
        self.manage_os_power_cb.setToolTip(
            "Controla os ajustes adicionais de CPU (EPP e Turbo Boost). A troca automática de perfil\n"
            "entre tomada e bateria é ativada separadamente na seção Energia Automática."
        )
        self.manage_os_power_cb.setChecked(self.curve_manager.config.get("manage_os_power_profile", False))
        self.manage_os_power_cb.toggled.connect(self._on_manage_os_power_toggled)
        op_layout.addWidget(self.manage_os_power_cb)
        layout.addWidget(os_power_group)

        # ── 2. Automatic power policy (AC / Battery) ─────────────────────────
        self.radio_buttons: Dict[str, QRadioButton] = {}
        available = self.hardware.get_available_profiles()
        power_group = QGroupBox("ENERGIA AUTOMÁTICA (TOMADA VS. BATERIA)")
        pw_layout = _group_layout(power_group, 10)

        self.auto_power_cb = QCheckBox("Alternar modo automaticamente ao conectar/desconectar o carregador")
        self.auto_power_cb.setChecked(self.curve_manager.config.get("auto_power_switch", False))
        self.auto_power_cb.toggled.connect(self._on_power_settings_changed)
        pw_layout.addWidget(self.auto_power_cb)

        self.power_auto_status_lbl = QLabel("Aguardando leitura da alimentação.")
        self.power_auto_status_lbl.setStyleSheet("color: #8c95a6;")
        self.power_auto_status_lbl.setWordWrap(True)
        pw_layout.addWidget(self.power_auto_status_lbl)

        pw_row1 = QHBoxLayout()
        pw_row1.setSpacing(14)
        ac_lbl = QLabel("Na Tomada (AC):")
        ac_lbl.setStyleSheet("color: #8c95a6; font-weight: 700;")
        pw_row1.addWidget(ac_lbl)

        self.ac_profile_combo = QComboBox()
        self.ac_profile_combo.addItems(available)
        saved_ac = self.curve_manager.config.get("ac_profile", "balanced")
        if saved_ac not in available and available:
            saved_ac = "balanced" if "balanced" in available else available[0]
        if saved_ac in available:
            self.ac_profile_combo.setCurrentText(saved_ac)
        self.ac_profile_combo.currentTextChanged.connect(self._on_power_settings_changed)
        pw_row1.addWidget(self.ac_profile_combo, 1)

        bat_lbl = QLabel("Na Bateria:")
        bat_lbl.setStyleSheet("color: #8c95a6; font-weight: 700;")
        pw_row1.addWidget(bat_lbl)

        self.bat_profile_combo = QComboBox()
        battery_profiles = [
            profile for profile in available
            if profile.strip().lower() not in BATTERY_RESTRICTED_MODES
        ]
        self.bat_profile_combo.addItems(battery_profiles)
        if not battery_profiles:
            self.bat_profile_combo.addItem("Nenhum perfil de bateria compatível")
            self.bat_profile_combo.setEnabled(False)
        saved_bat = self.curve_manager.config.get("battery_profile", "low-power")
        if saved_bat not in battery_profiles and battery_profiles:
            saved_bat = "low-power" if "low-power" in battery_profiles else (
                "balanced" if "balanced" in battery_profiles else battery_profiles[0]
            )
        if saved_bat in battery_profiles:
            self.bat_profile_combo.setCurrentText(saved_bat)
        self.curve_manager.config["battery_profile"] = saved_bat if battery_profiles else ""
        self.bat_profile_combo.currentTextChanged.connect(self._on_power_settings_changed)
        pw_row1.addWidget(self.bat_profile_combo, 1)
        pw_layout.addLayout(pw_row1)

        pw_row2 = QHBoxLayout()
        pw_row2.setSpacing(14)
        self.low_bat_switch_cb = QCheckBox("Quando a bateria atingir ≤")
        self.low_bat_switch_cb.setChecked(self.curve_manager.config.get("low_battery_switch", True))
        self.low_bat_switch_cb.toggled.connect(self._on_power_settings_changed)
        pw_row2.addWidget(self.low_bat_switch_cb)

        self.low_bat_thresh_spin = QSpinBox()
        self.low_bat_thresh_spin.setRange(5, 80)
        self.low_bat_thresh_spin.setValue(int(self.curve_manager.config.get("low_battery_threshold", 25)))
        self.low_bat_thresh_spin.setSuffix(" %")
        self.low_bat_thresh_spin.setFixedWidth(90)
        self.low_bat_thresh_spin.valueChanged.connect(self._on_power_settings_changed)
        pw_row2.addWidget(self.low_bat_thresh_spin)

        arrow_lbl = QLabel("mudar para:")
        arrow_lbl.setStyleSheet("color: #8c95a6; font-weight: 700;")
        pw_row2.addWidget(arrow_lbl)

        self.low_bat_profile_combo = QComboBox()
        self.low_bat_profile_combo.addItems(battery_profiles)
        if not battery_profiles:
            self.low_bat_profile_combo.addItem("Nenhum perfil de bateria compatível")
            self.low_bat_profile_combo.setEnabled(False)
        saved_low_bat = self.curve_manager.config.get("low_battery_profile", "low-power")
        if saved_low_bat not in battery_profiles and battery_profiles:
            saved_low_bat = "low-power" if "low-power" in battery_profiles else (
                "balanced" if "balanced" in battery_profiles else battery_profiles[0]
            )
        if saved_low_bat in battery_profiles:
            self.low_bat_profile_combo.setCurrentText(saved_low_bat)
        self.curve_manager.config["low_battery_profile"] = saved_low_bat if battery_profiles else ""
        self.curve_manager.save_config()
        self.low_bat_profile_combo.currentTextChanged.connect(self._on_power_settings_changed)
        pw_row2.addWidget(self.low_bat_profile_combo, 1)
        pw_layout.addLayout(pw_row2)

        layout.addWidget(power_group)

        # ── 4. Acoustic cap ───────────────────────────────────────────────────
        cap_group = QGroupBox("TETO ACÚSTICO DAS VENTOINHAS (50% – 100%)")
        cg_layout = _group_layout(cap_group, 10)
        cg_sub = QLabel(
            "Defina o limite máximo de rotação das ventoinhas para cada curva "
            "(mínimo 50%, máximo 100% para fluxo total):"
        )
        cg_sub.setStyleSheet("color: #8c95a6;")
        cg_sub.setWordWrap(True)
        cg_layout.addWidget(cg_sub)

        cap_row = QHBoxLayout()
        cap_row.setSpacing(14)

        self.cap_preset_combo = QComboBox()
        self.cap_preset_combo.setMinimumWidth(150)
        for source_name in self.curve_manager.config.get("presets", {}).keys():
            self.cap_preset_combo.addItem(translate(source_name, self.ui_language), source_name)
        initial_cap_preset = self._curve_preset_name()
        cap_p_idx = self.cap_preset_combo.findData(initial_cap_preset)
        if cap_p_idx >= 0:
            self.cap_preset_combo.setCurrentIndex(cap_p_idx)
        self.cap_preset_combo.currentIndexChanged.connect(
            lambda _idx: self._sync_acoustic_cap_widgets(self.cap_preset_combo.currentData())
        )
        cap_row.addWidget(self.cap_preset_combo)

        current_cap = self.curve_manager.get_acoustic_cap(initial_cap_preset)
        self.acoustic_cap_slider = QSlider(Qt.Orientation.Horizontal)
        self.acoustic_cap_slider.setRange(50, 100)
        self.acoustic_cap_slider.setValue(current_cap)
        self.acoustic_cap_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.acoustic_cap_slider.setTickInterval(5)
        self.acoustic_cap_slider.valueChanged.connect(self._on_acoustic_cap_changed)
        cap_row.addWidget(self.acoustic_cap_slider, 1)

        self.acoustic_cap_spin = QSpinBox()
        self.acoustic_cap_spin.setRange(50, 100)
        self.acoustic_cap_spin.setValue(current_cap)
        self.acoustic_cap_spin.setSuffix(" %")
        self.acoustic_cap_spin.setFixedWidth(90)
        self.acoustic_cap_spin.valueChanged.connect(self._on_acoustic_cap_changed)
        cap_row.addWidget(self.acoustic_cap_spin)

        cg_layout.addLayout(cap_row)
        layout.addWidget(cap_group)

        # ── 5. Eco & Post-game Cooldown ───────────────────────────────────────
        eco_cooldown_group = QGroupBox("ECO (CPU) E RESFRIAMENTO PÓS-JOGO")
        ec_layout = _group_layout(eco_cooldown_group, 12)

        cd_row = QHBoxLayout()
        cd_row.setSpacing(12)
        self.postgame_cb = QCheckBox("Resfriamento pós-jogo ao fechar app:")
        self.postgame_cb.setChecked(self.curve_manager.config.get("postgame_cooldown_enabled", True))
        self.postgame_cb.toggled.connect(self._on_eco_cooldown_settings_changed)
        cd_row.addWidget(self.postgame_cb)

        self.postgame_secs_spin = QSpinBox()
        self.postgame_secs_spin.setRange(10, 120)
        self.postgame_secs_spin.setValue(int(self.curve_manager.config.get("postgame_cooldown_seconds", 45)))
        self.postgame_secs_spin.setSuffix(" s")
        self.postgame_secs_spin.setFixedWidth(85)
        self.postgame_secs_spin.valueChanged.connect(self._on_eco_cooldown_settings_changed)
        cd_row.addWidget(self.postgame_secs_spin)

        cd_temp_lbl = QLabel("ou até <")
        cd_temp_lbl.setStyleSheet("color: #8c95a6;")
        cd_row.addWidget(cd_temp_lbl)

        self.postgame_temp_spin = QSpinBox()
        self.postgame_temp_spin.setRange(45, 85)
        self.postgame_temp_spin.setValue(int(self.curve_manager.config.get("postgame_cooldown_max_temp", 60)))
        self.postgame_temp_spin.setSuffix(" °C")
        self.postgame_temp_spin.setFixedWidth(88)
        self.postgame_temp_spin.valueChanged.connect(self._on_eco_cooldown_settings_changed)
        cd_row.addWidget(self.postgame_temp_spin)

        cd_fan_lbl = QLabel("Fan:")
        cd_fan_lbl.setStyleSheet("color: #8c95a6;")
        cd_row.addWidget(cd_fan_lbl)

        self.postgame_fan_spin = QSpinBox()
        self.postgame_fan_spin.setRange(25, 80)
        self.postgame_fan_spin.setValue(int(self.curve_manager.config.get("postgame_cooldown_fan_pct", 45)))
        self.postgame_fan_spin.setSuffix(" %")
        self.postgame_fan_spin.setFixedWidth(82)
        self.postgame_fan_spin.valueChanged.connect(self._on_eco_cooldown_settings_changed)
        cd_row.addWidget(self.postgame_fan_spin)
        cd_row.addStretch()
        ec_layout.addLayout(cd_row)

        cpu_state = self.hardware.get_cpu_power_state()
        eco_row = QHBoxLayout()
        eco_row.setSpacing(14)
        self.eco_turbo_off_cb = QCheckBox("Desativar Turbo Boost no modo Eco")
        self.eco_turbo_off_cb.setChecked(self.curve_manager.config.get("eco_cpu_turbo_off", True))
        self.eco_turbo_off_cb.setEnabled(cpu_state.get("has_turbo_ctrl", False))
        self.eco_turbo_off_cb.toggled.connect(self._on_eco_cooldown_settings_changed)
        eco_row.addWidget(self.eco_turbo_off_cb)

        epp_lbl = QLabel("EPP no Eco:")
        epp_lbl.setStyleSheet("color: #8c95a6; font-weight: 700;")
        eco_row.addWidget(epp_lbl)

        self.eco_epp_combo = QComboBox()
        self.eco_epp_combo.addItems(["power", "balance_power", "balance_performance", "performance"])
        saved_epp = self.curve_manager.config.get("eco_cpu_epp", "power")
        if self.eco_epp_combo.findText(saved_epp) >= 0:
            self.eco_epp_combo.setCurrentText(saved_epp)
        self.eco_epp_combo.setEnabled(cpu_state.get("has_epp", False))
        self.eco_epp_combo.currentTextChanged.connect(self._on_eco_cooldown_settings_changed)
        eco_row.addWidget(self.eco_epp_combo)
        eco_row.addStretch()
        ec_layout.addLayout(eco_row)

        layout.addWidget(eco_cooldown_group)

        # ── 6. DAMX Daemon status ─────────────────────────────────────────────
        damx_group = QGroupBox("INTEGRAÇÃO COM O HARDWARE ACER / DAMX")
        dg_layout = _group_layout(damx_group, 8)
        self.damx_status_lbl = QLabel("Verificando comunicação com DAMX-Daemon...")
        self.damx_status_lbl.setStyleSheet("color: #00c8ff; font-weight: 700;")
        dg_layout.addWidget(self.damx_status_lbl)
        layout.addWidget(damx_group)

        # ── Driver/kernel and compatibility diagnostics ─────────────────────
        diagnostic_group = QGroupBox("DIAGNÓSTICO E COMPATIBILIDADE")
        diagnostic_layout = _group_layout(diagnostic_group, 8)
        self.driver_update_status_lbl = QLabel("Verificando o driver para o kernel atual...")
        self.driver_update_status_lbl.setWordWrap(True)
        self.driver_update_status_lbl.setStyleSheet("font-weight: 700;")
        diagnostic_layout.addWidget(self.driver_update_status_lbl)
        diagnostic_layout.addWidget(QLabel(
            "O relatório contém versões do sistema, modelo do equipamento e recursos detectados; "
            "não inclui usuário, hostname, processos ou configurações pessoais."
        ))

        self.compatibility_table = QTableWidget(0, 3)
        self.compatibility_table.setHorizontalHeaderLabels(["Recurso", "Estado", "Detalhes"])
        self.compatibility_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.compatibility_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.compatibility_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.compatibility_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.compatibility_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.compatibility_table.setMinimumHeight(190)
        diagnostic_layout.addWidget(self.compatibility_table)

        diagnostic_buttons = QHBoxLayout()
        self.refresh_diagnostics_btn = QPushButton("Verificar novamente")
        self.refresh_diagnostics_btn.clicked.connect(self._refresh_diagnostics)
        diagnostic_buttons.addWidget(self.refresh_diagnostics_btn)
        self.export_diagnostics_btn = QPushButton("Exportar diagnóstico…")
        self.export_diagnostics_btn.setProperty("class", "cyanVivid")
        self.export_diagnostics_btn.clicked.connect(self._export_diagnostics)
        diagnostic_buttons.addWidget(self.export_diagnostics_btn)
        diagnostic_buttons.addStretch()
        diagnostic_layout.addLayout(diagnostic_buttons)
        layout.addWidget(diagnostic_group)
        self._refresh_diagnostics()

        # ── 7. Autostart & tray ───────────────────────────────────────────────
        auto_group = QGroupBox("INICIALIZAÇÃO AUTOMÁTICA, SEGUNDO PLANO & MENU")
        ag_layout = _group_layout(auto_group, 10)

        self.autostart_cb = QCheckBox("Iniciar DAMX NitroSense automaticamente ao ligar o computador")
        self.autostart_cb.setChecked(self._is_autostart_enabled())
        self.autostart_cb.toggled.connect(self._toggle_autostart)
        ag_layout.addWidget(self.autostart_cb)

        self.start_minimized_cb = QCheckBox("Iniciar minimizado em segundo plano (bandeja do sistema) ao ligar")
        self.start_minimized_cb.setChecked(self.curve_manager.config.get("start_minimized", True))
        self.start_minimized_cb.toggled.connect(self._toggle_start_minimized)
        ag_layout.addWidget(self.start_minimized_cb)

        self.minimize_to_tray_cb = QCheckBox("Manter funcionando em segundo plano (bandeja) ao fechar a janela")
        self.minimize_to_tray_cb.setChecked(self.curve_manager.config.get("minimize_to_tray", True))
        self.minimize_to_tray_cb.toggled.connect(self._toggle_minimize_to_tray)
        ag_layout.addWidget(self.minimize_to_tray_cb)

        ag_layout.addSpacing(4)

        actions_grid = QGridLayout()
        actions_grid.setHorizontalSpacing(12)
        actions_grid.setVerticalSpacing(10)
        actions_grid.setColumnStretch(0, 1)
        actions_grid.setColumnStretch(1, 1)

        self.update_app_btn = QPushButton("Atualizar e Reiniciar App")
        self.update_app_btn.setProperty("class", "cyanVivid")
        self.update_app_btn.setMinimumHeight(36)
        self.update_app_btn.setToolTip(
            "Copia as alterações recentes do projeto DAMX-ProfileManager para a instalação local e reinicia o app."
        )
        self.update_app_btn.clicked.connect(self._update_and_restart_app)
        actions_grid.addWidget(self.update_app_btn, 0, 0)

        self.install_widget_btn = QPushButton("Instalar Widget no Painel do KDE Plasma")
        self.install_widget_btn.setProperty("class", "cyanVivid")
        self.install_widget_btn.setMinimumHeight(36)
        self.install_widget_btn.clicked.connect(self._install_plasma_widget)
        actions_grid.addWidget(self.install_widget_btn, 0, 1)

        self.reinstall_menu_btn = QPushButton("Atualizar Atalho no Menu de Aplicativos")
        self.reinstall_menu_btn.setMinimumHeight(36)
        self.reinstall_menu_btn.clicked.connect(self._reinstall_menu_entry)
        actions_grid.addWidget(self.reinstall_menu_btn, 1, 0)

        self.clear_cache_btn = QPushButton("Limpar Caches e Arquivos Temporários")
        self.clear_cache_btn.setMinimumHeight(36)
        self.clear_cache_btn.setToolTip(
            "Remove caches Python (__pycache__), arquivos temporários em /tmp/damx-* e logs rotacionados antigos."
        )
        self.clear_cache_btn.clicked.connect(self._clear_app_caches)
        actions_grid.addWidget(self.clear_cache_btn, 1, 1)

        ag_layout.addLayout(actions_grid)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #1e232e; max-height: 1px; margin-top: 4px; margin-bottom: 2px;")
        ag_layout.addWidget(sep)

        self.quit_app_btn = QPushButton("Encerrar Completamente")
        self.quit_app_btn.setProperty("class", "delBtn")
        self.quit_app_btn.setMinimumHeight(36)
        self.quit_app_btn.clicked.connect(self._quit_app)
        ag_layout.addWidget(self.quit_app_btn)

        layout.addWidget(auto_group)
        layout.addStretch()

    @staticmethod
    def _read_diagnostic_text(path: str) -> str:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as stream:
                return stream.read().strip()
        except OSError:
            return ""

    def _collect_diagnostics(self) -> Dict[str, Any]:
        kernel = platform.release()
        kernel_modules: Dict[str, List[str]] = {}
        for modules_root in glob.glob("/lib/modules/*"):
            release = os.path.basename(modules_root)
            matches = glob.glob(os.path.join(modules_root, "**", "linuwu_sense.ko*"), recursive=True)
            if matches:
                kernel_modules[release] = matches

        current_modules = kernel_modules.get(kernel, [])
        module_loaded = os.path.isdir("/sys/module/linuwu_sense")
        module_vermagic = ""
        module_signer = ""
        modinfo = shutil.which("modinfo")
        if current_modules and modinfo:
            for field, target in (("vermagic", "vermagic"), ("signer", "signer")):
                try:
                    result = subprocess.run(
                        [modinfo, "-F", field, current_modules[0]],
                        capture_output=True, text=True, timeout=2, check=False
                    )
                    if result.returncode == 0:
                        if target == "vermagic":
                            module_vermagic = result.stdout.strip()
                        else:
                            module_signer = result.stdout.strip()
                except (OSError, subprocess.TimeoutExpired):
                    pass

        other_kernel_modules = sorted(release for release in kernel_modules if release != kernel)
        module_kernel_version = module_vermagic.split()[0] if module_vermagic else ""
        if module_loaded:
            driver_state = "Ativo"
            driver_summary = f"Linuwu-Sense está carregado no kernel {kernel}."
        elif current_modules and module_kernel_version and module_kernel_version != kernel:
            driver_state = "Incompatível"
            driver_summary = (
                f"O módulo encontrado declara suporte ao kernel {module_kernel_version}, mas o kernel atual é {kernel}. "
                "Recompile/reinstale o driver para este kernel."
            )
        elif current_modules:
            driver_state = "Atenção"
            driver_summary = f"O módulo existe para {kernel}, mas não está carregado. Verifique assinatura e logs do kernel."
        elif other_kernel_modules:
            driver_state = "Atualização detectada"
            driver_summary = (
                f"Não há módulo para o kernel atual ({kernel}); há módulo para: "
                f"{', '.join(other_kernel_modules)}. Recompile/reinstale o driver após a atualização do kernel."
            )
        else:
            driver_state = "Não encontrado"
            driver_summary = f"Não foi encontrado módulo Linuwu-Sense para o kernel {kernel}."

        daemon_active = self.hardware.is_damx_daemon_active()
        fan_endpoint = bool(self.hardware.fan_speed_path and os.path.exists(self.hardware.fan_speed_path))
        profiles = self.hardware.get_available_profiles()
        profile_endpoint = os.path.exists(self.hardware.profile_path)
        temperatures = self.hardware.get_temperatures()
        fans = self.hardware.get_fan_speeds()
        cpu_state = self.hardware.get_cpu_power_state()
        acer_features = self.hardware.get_nitro_features()
        audio_available = bool(get_easyeffects_command())

        compatibility = [
            {
                "recurso": "Driver e ventoinhas",
                "estado": "Disponível" if (module_loaded or daemon_active or fan_endpoint) else "Indisponível",
                "detalhes": "Driver ativo" if module_loaded else ("DAMX-Daemon ativo" if daemon_active else ("Interface de controle encontrada" if fan_endpoint else "Sem interface de controle de ventoinhas")),
            },
            {
                "recurso": "Perfis de energia",
                "estado": "Disponível" if profile_endpoint else "Parcial",
                "detalhes": f"{', '.join(profiles)}" if profiles else "Nenhum perfil detectado",
            },
            {
                "recurso": "Sensores térmicos",
                "estado": "Disponível" if temperatures.get("cpu", 0) > 0 else "Indisponível",
                "detalhes": ", ".join(f"{name.upper()}: {value:.1f} °C" for name, value in temperatures.items() if value > 0) or "Nenhum sensor de temperatura detectado",
            },
            {
                "recurso": "Leitura de RPM",
                "estado": "Disponível" if fans.get("cpu_rpm", 0) or fans.get("gpu_rpm", 0) else "Parcial",
                "detalhes": f"CPU: {fans.get('cpu_rpm', 0)} RPM; GPU: {fans.get('gpu_rpm', 0)} RPM",
            },
            {
                "recurso": "Ajustes de CPU (EPP/Turbo)",
                "estado": "Disponível" if cpu_state.get("has_epp") or cpu_state.get("has_turbo_ctrl") else "Indisponível",
                "detalhes": f"EPP: {'sim' if cpu_state.get('has_epp') else 'não'}; controle de Turbo: {'sim' if cpu_state.get('has_turbo_ctrl') else 'não'}",
            },
            {
                "recurso": "Controles Acer adicionais",
                "estado": "Disponível" if any(acer_features.get(key) for key in ("has_battery_limiter", "has_battery_calibration", "has_usb_charging", "has_backlight_timeout")) else "Indisponível",
                "detalhes": "Limitador de bateria, calibração, USB desligado e iluminação do teclado são detectados individualmente.",
            },
            {
                "recurso": "EasyEffects",
                "estado": "Disponível" if audio_available else "Opcional",
                "detalhes": "Integração de presets de áudio disponível" if audio_available else "EasyEffects não foi encontrado; os outros recursos continuam disponíveis",
            },
        ]

        try:
            os_release = platform.freedesktop_os_release()
            distro = {"name": os_release.get("NAME", "Linux"), "version": os_release.get("VERSION_ID", "")}
        except (AttributeError, OSError):
            distro = {"name": "Linux", "version": ""}

        secure_boot = "desconhecido"
        mokutil = shutil.which("mokutil")
        if mokutil:
            try:
                result = subprocess.run([mokutil, "--sb-state"], capture_output=True, text=True, timeout=2, check=False)
                state_text = (result.stdout + result.stderr).strip()
                if "enabled" in state_text.lower():
                    secure_boot = "ativado"
                elif "disabled" in state_text.lower():
                    secure_boot = "desativado"
            except (OSError, subprocess.TimeoutExpired):
                pass

        return {
            "gerado_em": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "sistema": {
                "distribuicao": distro,
                "kernel": kernel,
                "arquitetura": platform.machine(),
                "python": platform.python_version(),
                "secure_boot": secure_boot,
                "modelo": self._read_diagnostic_text("/sys/class/dmi/id/product_name"),
                "fabricante": self._read_diagnostic_text("/sys/class/dmi/id/sys_vendor"),
            },
            "driver": {
                "estado": driver_state,
                "resumo": driver_summary,
                "carregado": module_loaded,
                "kernels_com_modulo": sorted(kernel_modules),
                "vermagic": module_vermagic,
                "assinante": module_signer,
            },
            "compatibilidade": compatibility,
            "privacidade": "Relatório não inclui nome de usuário, hostname, processos em execução, regras de apps nem arquivos de configuração pessoal.",
        }

    def _refresh_diagnostics(self):
        try:
            report = self._collect_diagnostics()
        except Exception as exc:
            logger.exception("Falha ao coletar diagnóstico do sistema")
            self.driver_update_status_lbl.setText(f"Não foi possível coletar o diagnóstico: {exc}")
            self.driver_update_status_lbl.setStyleSheet("color: #ff5252; font-weight: 700;")
            return

        self._last_diagnostics = report
        driver = report["driver"]
        self.driver_update_status_lbl.setText(driver["resumo"])
        color = "#00e676" if driver["estado"] == "Ativo" else "#ffb300"
        self.driver_update_status_lbl.setStyleSheet(f"color: {color}; font-weight: 700;")

        rows = report["compatibilidade"]
        self.compatibility_table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, key in enumerate(("recurso", "estado", "detalhes")):
                item = QTableWidgetItem(str(row[key]))
                if column == 1:
                    item.setForeground(QColor("#00e676" if row[key] == "Disponível" else "#ffb300" if row[key] in ("Parcial", "Opcional") else "#ff5252"))
                self.compatibility_table.setItem(row_index, column, item)

    def _export_diagnostics(self):
        try:
            report = self._collect_diagnostics()
        except Exception as exc:
            logger.exception("Falha ao coletar diagnóstico para exportação")
            self._message("warning", "Falha ao coletar diagnóstico", str(exc))
            return
        suggested = os.path.expanduser(f"~/damx-diagnostico-{time.strftime('%Y%m%d-%H%M%S')}.json")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar diagnóstico do DAMX",
            suggested,
            "Relatório JSON (*.json)",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as report_file:
                json.dump(report, report_file, indent=2, ensure_ascii=False)
        except OSError as exc:
            self._message("warning", "Falha ao exportar diagnóstico", str(exc))
            return
        self._message("information", "Diagnóstico exportado", f"Relatório salvo em:\n{path}")

    def _refresh_easyeffects_presets(self):
        combo = getattr(self, "default_audio_preset_combo", None)
        if combo is None:
            return
        presets = get_output_presets()
        installed = bool(get_easyeffects_command())
        self._easyeffects_available = installed
        previous = self.rule_manager.config.get("default_audio_preset", "")
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Sem preset padrão", "")
        for preset in presets:
            combo.addItem(preset, preset)
        selected = combo.findData(previous)
        combo.setCurrentIndex(max(0, selected))
        combo.setEnabled(installed and bool(presets))
        combo.blockSignals(False)
        self.audio_not_installed_lbl.setVisible(not installed)
        self.audio_refresh_btn.setEnabled(installed)
        self.audio_apply_btn.setEnabled(installed and bool(presets))
        self.audio_device_group.setEnabled(installed)
        device_preset_combo = getattr(self, "audio_device_preset_combo", None)
        if device_preset_combo is not None:
            previous_device_preset = device_preset_combo.currentData()
            device_preset_combo.blockSignals(True)
            device_preset_combo.clear()
            device_preset_combo.addItem("Selecionar preset...", "")
            for preset in presets:
                device_preset_combo.addItem(preset, preset)
            selected_device_preset = device_preset_combo.findData(previous_device_preset)
            device_preset_combo.setCurrentIndex(max(0, selected_device_preset))
            device_preset_combo.blockSignals(False)
        device_combo = getattr(self, "audio_device_combo", None)
        save_device_btn = getattr(self, "audio_device_save_btn", None)
        if save_device_btn is not None:
            save_device_btn.setEnabled(installed and bool(presets) and device_combo is not None and device_combo.count() > 0)
        if installed and not presets:
            self.audio_status_lbl.setText("Nenhum preset de saída encontrado. Crie ou importe um preset no EasyEffects e atualize a lista.")
        elif not installed:
            self.audio_status_lbl.setText("")

    def _refresh_audio_devices(self):
        device_combo = getattr(self, "audio_device_combo", None)
        if device_combo is None:
            return
        previous = device_combo.currentData()
        devices = get_output_devices()
        self._audio_devices_by_id = {device["id"]: device["name"] for device in devices}
        device_combo.blockSignals(True)
        device_combo.clear()
        for device in devices:
            device_combo.addItem(f"{device['name']} ({device['id']})", device["id"])
        preferred_device = previous or get_default_output_device()
        if preferred_device:
            preferred_index = device_combo.findData(preferred_device)
            if preferred_index >= 0:
                device_combo.setCurrentIndex(preferred_index)
        device_combo.blockSignals(False)
        device_combo.setEnabled(bool(devices) and self._easyeffects_available)
        self.audio_device_refresh_btn.setEnabled(self._easyeffects_available)
        self.audio_device_save_btn.setEnabled(bool(devices) and self._easyeffects_available and len(get_output_presets()) > 0)
        if not devices:
            self.audio_device_status_lbl.setText("Nenhum dispositivo de saída foi encontrado pelo PipeWire/PulseAudio.")
        else:
            self.audio_device_status_lbl.setText("")
        self._render_audio_device_mappings()

    def _render_audio_device_mappings(self):
        mappings = self.rule_manager.config.get("audio_device_presets", {})
        self.audio_device_table.setRowCount(len(mappings))
        for row, (device_id, preset) in enumerate(sorted(mappings.items(), key=lambda item: item[0].casefold())):
            display_name = self._audio_devices_by_id.get(device_id, device_id)
            device_item = QTableWidgetItem(display_name)
            device_item.setData(Qt.ItemDataRole.UserRole, device_id)
            self.audio_device_table.setItem(row, 0, device_item)
            self.audio_device_table.setItem(row, 1, QTableWidgetItem(preset))

    def _save_audio_device_preset(self):
        device_id = self.audio_device_combo.currentData()
        preset = self.audio_device_preset_combo.currentData()
        if not device_id or not preset:
            self.audio_device_status_lbl.setText("Selecione um dispositivo e um preset antes de salvar.")
            return
        mappings = self.rule_manager.config.setdefault("audio_device_presets", {})
        mappings[device_id] = preset
        self.rule_manager.save_config()
        self._render_audio_device_mappings()
        self.audio_device_status_lbl.setText(f"'{preset}' será usado em {self._audio_devices_by_id.get(device_id, device_id)}.")
        if device_id == get_default_output_device() and not (self._active_app_rule or {}).get("audio_preset"):
            self._refresh_audio_device_state(force=True)

    def _remove_audio_device_preset(self):
        row = self.audio_device_table.currentRow()
        if row < 0:
            self.audio_device_status_lbl.setText("Selecione uma associação na lista para removê-la.")
            return
        item = self.audio_device_table.item(row, 0)
        device_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if device_id:
            self.rule_manager.config.setdefault("audio_device_presets", {}).pop(device_id, None)
            self.rule_manager.save_config()
            self._render_audio_device_mappings()
            self.audio_device_status_lbl.setText("Associação removida.")
            if device_id == get_default_output_device():
                self._refresh_audio_device_state(force=True)

    def _resolve_context_audio_preset(self) -> str:
        active_rule = self._active_app_rule or {}
        if active_rule.get("audio_preset"):
            return active_rule["audio_preset"]
        device_preset = self.rule_manager.config.get("audio_device_presets", {}).get(self._audio_current_device)
        return device_preset or self.rule_manager.config.get("default_audio_preset", "") or ""

    def _refresh_audio_device_state(self, force: bool = False):
        current_device = get_default_output_device()
        if not current_device or (current_device == self._audio_current_device and not force):
            return
        self._audio_current_device = current_device
        target = self._resolve_context_audio_preset()
        if target:
            if not self._device_audio_restore_preset:
                self._device_audio_restore_preset = get_last_loaded_output_preset() or None
            if target != self._audio_current_preset:
                self._apply_audio_preset(target)
            device_name = self._audio_devices_by_id.get(current_device, current_device)
            self.audio_device_status_lbl.setText(f"Saída atual: {device_name} — preset ativo: {target}")
        elif not (self._active_app_rule or {}).get("audio_preset") and self._device_audio_restore_preset:
            if self._device_audio_restore_preset != self._audio_current_preset:
                self._apply_audio_preset(self._device_audio_restore_preset)
            self.audio_device_status_lbl.setText("Saída sem associação; preset de áudio anterior restaurado.")

    def _on_default_audio_preset_changed(self, _index):
        combo = getattr(self, "default_audio_preset_combo", None)
        if combo is None:
            return
        selected = combo.currentData() or ""
        self.rule_manager.config["default_audio_preset"] = selected
        self.rule_manager.save_config()
        if not self._active_app_rule or not self._active_app_rule.get("audio_preset"):
            self._apply_audio_preset(self._resolve_context_audio_preset())

    def _apply_default_audio_preset(self):
        combo = getattr(self, "default_audio_preset_combo", None)
        if combo is not None:
            self._apply_audio_preset(combo.currentData() or "")

    def _apply_audio_preset(self, preset: str) -> bool:
        if not preset:
            self.audio_status_lbl.setText("Nenhum preset padrão selecionado.")
            return False
        try:
            load_output_preset(preset)
            self._audio_current_preset = preset
            self.audio_status_lbl.setText(f"Preset ativo: {preset}")
            return True
        except (RuntimeError, ValueError) as exc:
            logger.warning("Falha ao aplicar preset EasyEffects '%s': %s", preset, exc)
            self.audio_status_lbl.setText(f"Falha ao aplicar '{preset}': {exc}")
            return False

    # --- Custom Curve Management ---

    def _open_custom_curve_manager(self):
        active_name = self._curve_preset_name()
        current_curve = self.curve_manager.get_curve(active_name)
        old_custom_names = set(self.curve_manager.get_custom_curve_names())
        dialog = CustomCurveManagerDialog(
            self, self.curve_manager, active_name, current_curve.points
        )
        translate_widget_tree(dialog, self.ui_language)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            removed_curves = old_custom_names - set(self.curve_manager.get_custom_curve_names())
            if removed_curves or dialog.renamed_curves:
                for rule in self.rule_manager.config.get("apps", []):
                    curve_name = rule.get("fan_curve")
                    if curve_name in dialog.renamed_curves:
                        target_name = curve_name
                        visited = set()
                        while target_name in dialog.renamed_curves and target_name not in visited:
                            visited.add(target_name)
                            target_name = dialog.renamed_curves[target_name]
                        rule["fan_curve"] = (
                            target_name if target_name in self.curve_manager.config.get("presets", {})
                            else "Padrão do Sistema"
                        )
                    elif curve_name in removed_curves:
                        rule["fan_curve"] = "Padrão do Sistema"
                self.rule_manager.save_config()
                active_rule = self.watcher.active_rule
                if active_rule:
                    active_curve = active_rule.get("fan_curve", "Padrão do Sistema")
                    self.curve_worker.set_app_curve_override(
                        active_curve if active_curve in self.curve_manager.config.get("presets", {}) else None
                    )
                self._load_app_table()
            selected = dialog.selected_curve
            if not selected or selected not in self.curve_manager.config.get("presets", {}):
                selected = active_name if active_name in self.curve_manager.config.get("presets", {}) else DEFAULT_CURVE_NAME
            self._refresh_curve_preset_combo(selected)

    def _refresh_curve_preset_combo(self, selected_name: str):
        presets = self.curve_manager.config.get("presets", {})
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for source_name in presets:
            self.preset_combo.addItem(translate(source_name, self.ui_language))
            self.preset_combo.setItemData(
                self.preset_combo.count() - 1, source_name, self._PRESET_SOURCE_ROLE
            )
        index = self.preset_combo.findData(selected_name, self._PRESET_SOURCE_ROLE)
        if index < 0:
            index = self.preset_combo.findData(DEFAULT_CURVE_NAME, self._PRESET_SOURCE_ROLE)
        self.preset_combo.setCurrentIndex(max(0, index))
        self.preset_combo.blockSignals(False)
        self._on_curve_preset_changed(self.preset_combo.currentText())

    def _on_curve_preset_changed(self, displayed_name: str):
        index = self.preset_combo.currentIndex()
        source_name = self.preset_combo.itemData(index, self._PRESET_SOURCE_ROLE) if index >= 0 else None
        preset_name = str(source_name or PRESET_EN_TO_PT.get(displayed_name, displayed_name))
        self.curve_manager.config["selected_preset_cpu"] = preset_name
        self.curve_manager.config["selected_preset_gpu"] = preset_name
        self.curve_manager.save_config()

        curve = self.curve_manager.get_curve(preset_name)
        self._sync_acoustic_cap_widgets(preset_name)
        self.curve_plot.set_curve_points(curve.points, preset_name)
        self._update_preset_info_text(preset_name)

    # --- Handlers ---

    def _display_curve_preset(self, preset_name: str):
        """Update curve UI widgets to display a preset without modifying saved config."""
        if not preset_name or preset_name not in self.curve_manager.config.get("presets", {}):
            return
        if self._curve_preset_name() != preset_name:
            self.preset_combo.blockSignals(True)
            self._set_curve_preset_name(preset_name)
            self.preset_combo.blockSignals(False)
            curve = self.curve_manager.get_curve(preset_name)
            self._sync_acoustic_cap_widgets(preset_name)
            self.curve_plot.set_curve_points(curve.points, preset_name)
            self._update_preset_info_text(preset_name)
        self.home_preset_lbl.setText(f"Curva Ativa: {preset_name}")
        self.sidebar_curve_lbl.setText(f"Curva: {preset_name}")

    def _sync_curve_ui_to_profile(self, profile: str):
        """Align active fan curve preset and UI widgets when the Acer platform mode changes."""
        override = self.curve_worker.override_preset_name
        if override and override in self.curve_manager.config.get("presets", {}):
            self._display_curve_preset(override)
            return
        synced = self.curve_manager.sync_preset_with_profile(profile, preserve_turbo=self._virtual_turbo_active)
        if synced:
            self._display_curve_preset(synced)

    def _on_header_mode_clicked(self, profile: str):
        if self.hardware.is_on_ac() is False and profile.strip().lower() in BATTERY_RESTRICTED_MODES:
            if hasattr(self, "power_auto_status_lbl"):
                self.power_auto_status_lbl.setText("Este modo não está disponível nos atalhos enquanto o notebook está na bateria.")
            return
        self._power_manual_override = True
        self._power_enforce_until = 0.0
        ok, msg = self.hardware.set_thermal_profile(profile)
        if ok:
            self._virtual_turbo_active = (
                profile == "turbo" and "turbo" not in self.hardware.get_available_profiles()
            )
            self._remember_manual_profile(profile)
            self._remember_power_state_for_manual_override()
            if self.curve_manager.config.get("manage_os_power_profile", False):
                self.hardware.apply_cpu_tuning_for_profile(profile, self.curve_manager.config)
            self.status_label.setText(f"MODO: {profile.upper()}")
            self._sync_curve_ui_to_profile(profile)
        else:
            self._power_manual_override = False
            self._message("warning",  "Erro ao mudar modo", msg)

    def _toggle_curve_enabled(self, enabled: bool):
        self.curve_manager.config["enabled"] = enabled
        self.curve_manager.save_config()
        if enabled:
            self.curve_worker.start()
        else:
            self.curve_worker.stop()
            self.hardware.set_fan_speed(0, 0)

    def _toggle_acoustic_smoothing(self, enabled: bool):
        self.curve_manager.config["acoustic_smoothing"] = enabled
        self.curve_manager.save_config()

    def _on_fan_change_interval_changed(self, seconds: int):
        self.curve_manager.config["minimum_change_interval_seconds"] = int(seconds)
        self.curve_manager.save_config()

    def _toggle_predictive_fan(self, enabled: bool):
        self.curve_manager.config["predictive_fan_enabled"] = bool(enabled)
        self.curve_manager.save_config()

    def _start_prediction_test(self):
        if not self.curve_manager.config.get("enabled", False):
            self.prediction_test_status_lbl.setText("Ative a curva dinâmica antes de iniciar a comparação.")
            return
        profile = (self.hardware.get_current_profile() or "").strip().lower()
        selected_curve = self.curve_manager.config.get("selected_preset_cpu", "")
        performance_mode = profile in ("balanced-performance", "performance", "turbo") or selected_curve in ("Desempenho", "Turbo")
        if not performance_mode:
            self.prediction_test_status_lbl.setText("Ative o modo Desempenho/Turbo para iniciar a comparação.")
            return

        duration = self.prediction_test_duration_spin.value()
        snapshot = self.curve_worker.get_status_snapshot()
        self._prediction_test = {
            "phases": ["off", "on", "on", "off"],
            "phase_index": 0,
            "phase": "off",
            "phase_started": time.monotonic(),
            "duration": duration,
            "original_enabled": bool(self.curve_manager.config.get("predictive_fan_enabled", True)),
            "results": {},
            "stats": self._new_prediction_test_stats(snapshot.get("command_count", 0)),
        }
        self._set_prediction_test_option(False)
        self.predictive_fan_cb.setEnabled(False)
        self.prediction_test_start_btn.setEnabled(False)
        self.prediction_test_stop_btn.setEnabled(True)
        self.prediction_test_status_lbl.setText(f"Etapa 1/4: previsão desligada — {duration} s")

    @staticmethod
    def _new_prediction_test_stats(command_start: int) -> Dict[str, Any]:
        return {
            "cpu_sum": 0.0, "cpu_samples": 0,
            "gpu_sum": 0.0, "gpu_samples": 0,
            "command_start": int(command_start), "commands": 0,
        }

    def _set_prediction_test_option(self, enabled: bool):
        self.curve_manager.config["predictive_fan_enabled"] = bool(enabled)
        self.curve_manager.save_config()
        self.predictive_fan_cb.blockSignals(True)
        self.predictive_fan_cb.setChecked(bool(enabled))
        self.predictive_fan_cb.blockSignals(False)

    def _stop_prediction_test(self):
        if self._prediction_test is None:
            return
        self._finish_prediction_test(completed=False)

    def _finish_prediction_test(self, completed: bool):
        test = self._prediction_test
        if test is None:
            return
        self._set_prediction_test_option(test["original_enabled"])
        self._prediction_test = None
        self.predictive_fan_cb.setEnabled(True)
        self.prediction_test_start_btn.setEnabled(True)
        self.prediction_test_stop_btn.setEnabled(False)
        if not completed:
            self.prediction_test_status_lbl.setText("Teste interrompido; configuração original restaurada.")
            return

        off = test["results"].get("off", {})
        on = test["results"].get("on", {})
        def average(stats: Dict[str, Any], sensor: str) -> str:
            count = stats.get(f"{sensor}_samples", 0)
            return f"{stats[f'{sensor}_sum'] / count:.1f}°C" if count else "sem leitura"

        self.prediction_test_status_lbl.setText(
            f"Concluído — CPU média: desligada {average(off, 'cpu')} / ligada {average(on, 'cpu')}; "
            f"GPU média: desligada {average(off, 'gpu')} / ligada {average(on, 'gpu')}; "
            f"comandos de fan (desligada/ligada): {off.get('commands', 0)} / {on.get('commands', 0)}. "
            "Compare com cargas semelhantes para interpretar o resultado."
        )

    def _update_prediction_test(self, cpu_temp: float, gpu_temp: float):
        test = self._prediction_test
        if test is None:
            return
        if not self.curve_worker.get_status_snapshot().get("performance_mode", False):
            self._finish_prediction_test(completed=False)
            self.prediction_test_status_lbl.setText("Teste encerrado porque o modo Desempenho/Turbo deixou de estar ativo.")
            return

        elapsed = time.monotonic() - test["phase_started"]
        stats = test["stats"]
        warmup = min(10.0, test["duration"] * 0.2)
        if elapsed >= warmup:
            if cpu_temp > 0:
                stats["cpu_sum"] += cpu_temp
                stats["cpu_samples"] += 1
            if gpu_temp > 0:
                stats["gpu_sum"] += gpu_temp
                stats["gpu_samples"] += 1
        command_count = self.curve_worker.get_status_snapshot().get("command_count", 0)
        stats["commands"] = max(0, int(command_count) - stats["command_start"])

        remaining = max(0, int(test["duration"] - elapsed))
        phase_label = "previsão desligada" if test["phase"] == "off" else "previsão ligada"
        stage = test["phase_index"] + 1
        self.prediction_test_status_lbl.setText(f"Etapa {stage}/4: {phase_label} — {remaining} s restantes")
        if elapsed < test["duration"]:
            return

        aggregate = test["results"].setdefault(test["phase"], {
            "cpu_sum": 0.0, "cpu_samples": 0, "gpu_sum": 0.0, "gpu_samples": 0, "commands": 0,
        })
        for key in ("cpu_sum", "cpu_samples", "gpu_sum", "gpu_samples", "commands"):
            aggregate[key] += stats[key]

        test["phase_index"] += 1
        if test["phase_index"] >= len(test["phases"]):
            self._finish_prediction_test(completed=True)
            return

        test["phase"] = test["phases"][test["phase_index"]]
        test["phase_started"] = time.monotonic()
        test["stats"] = self._new_prediction_test_stats(command_count)
        self._set_prediction_test_option(test["phase"] == "on")
        phase_label = "previsão desligada" if test["phase"] == "off" else "previsão ligada"
        self.prediction_test_status_lbl.setText(
            f"Etapa {test['phase_index'] + 1}/4: {phase_label} — {test['duration']} s"
        )

    def _toggle_sync_with_acer_mode(self, enabled: bool):
        self.curve_manager.config["sync_with_acer_mode"] = enabled
        self.curve_manager.save_config()
        if enabled:
            self._sync_curve_ui_to_profile(self.hardware.get_current_profile())

    def _restore_auto_fans(self):
        self.enable_curve_cb.setChecked(False)
        self.hardware.set_fan_speed(0, 0)
        self._message("information",  "Modo Automático", "Velocidade das fans restaurada para o controle automático da BIOS/DAMX.")

    def _sync_acoustic_cap_widgets(self, preset_name: Optional[str] = None):
        target_preset = preset_name or self._curve_preset_name()
        if hasattr(self, "cap_preset_combo"):
            idx = self.cap_preset_combo.findData(target_preset)
            if idx >= 0 and self.cap_preset_combo.currentIndex() != idx:
                self.cap_preset_combo.blockSignals(True)
                self.cap_preset_combo.setCurrentIndex(idx)
                self.cap_preset_combo.blockSignals(False)
        cap = self.curve_manager.get_acoustic_cap(target_preset)
        if hasattr(self, "acoustic_cap_slider") and self.acoustic_cap_slider.value() != cap:
            self.acoustic_cap_slider.blockSignals(True)
            self.acoustic_cap_slider.setValue(cap)
            self.acoustic_cap_slider.blockSignals(False)
        if hasattr(self, "acoustic_cap_spin") and self.acoustic_cap_spin.value() != cap:
            self.acoustic_cap_spin.blockSignals(True)
            self.acoustic_cap_spin.setValue(cap)
            self.acoustic_cap_spin.blockSignals(False)
        if hasattr(self, "home_cap_lbl"):
            self.home_cap_lbl.setText(f"Teto Acústico ({target_preset}): Máximo {cap}% RPM")
        if hasattr(self, "curve_plot") and target_preset == self._curve_preset_name():
            self.curve_plot.set_acoustic_cap(cap)

    def _on_acoustic_cap_changed(self, value: int):
        target_preset = (
            self.cap_preset_combo.currentData()
            if hasattr(self, "cap_preset_combo") and self.cap_preset_combo.currentData()
            else self._curve_preset_name()
        )
        cap = self.curve_manager.set_acoustic_cap(value, target_preset)
        self._sync_acoustic_cap_widgets(target_preset)

        if target_preset == self._curve_preset_name():
            curve = self.curve_manager.get_curve(target_preset)
            self.curve_plot.set_curve_points(curve.points, target_preset)
            self._update_preset_info_text(target_preset)

    def _update_preset_info_text(self, preset_name: str):
        cap_val = self.curve_manager.get_acoustic_cap(preset_name)
        descriptions = {
            "Eco": "<b>Modo Eco (Economia de Energia):</b> Mantém as ventoinhas desligadas ou em rotação mínima (0–12% até 55°C), reduzindo o consumo da bateria e atuando apenas quando a temperatura sobe.",
            "Silenciosa": "<b>Modo Silencioso (Quiet):</b> Ventoinhas desligadas ou inaudíveis em tarefas leves (0–14% até 56°C, 22% em 68°C) com rampa suave, priorizando o máximo silêncio.",
            "Normal": "<b>Modo Normal (Equilibrado):</b> Rotação discreta para escritório e uso em público (12–18% até 62°C, 28% em 72°C), mantendo refrigeração firme sob carga até 80%.",
            "Desempenho": f"<b>Modo Desempenho (Stealth Gaming):</b> Versão bem mais silenciosa do Turbo (20–24% até 60°C, ~48% em 80°C) com rampa suave para conforto auditivo, chegando até {cap_val}% em picos térmicos.",
            "Turbo": f"<b>Modo Turbo (Máxima Refrigeração):</b> Base confortável em cargas leves (24–34% até 58°C) com resfriamento firme sob carga intensa (60–{cap_val}% a partir de 78°C).",
            "Personalizado": f"<b>Curva Personalizada:</b> Defina seus próprios pontos de temperatura e velocidade livremente (limitado a {cap_val}% máx)."
        }
        desc = descriptions.get(preset_name, "Curva de ventoinha com amortecimento acústico.")
        self.preset_info_lbl.setText(desc)
        self.home_preset_lbl.setText(f"Curva Ativa: {preset_name}")
        self.sidebar_curve_lbl.setText(f"Curva: {preset_name}")

    def _on_bat_limiter_toggled(self, checked: bool):
        ok, msg = self.hardware.set_battery_limiter(checked)
        if not ok:
            self.bat_limiter_cb.blockSignals(True)
            self.bat_limiter_cb.setChecked(not checked)
            self.bat_limiter_cb.blockSignals(False)
            self._message("warning",  "Erro", msg)

    def _on_bat_calibration_toggled(self, checked: bool):
        ok, msg = self.hardware.set_battery_calibration(checked)
        if not ok:
            self.bat_calibration_cb.blockSignals(True)
            self.bat_calibration_cb.setChecked(not checked)
            self.bat_calibration_cb.blockSignals(False)
            self._message("warning",  "Erro", msg)

    def _on_usb_charging_changed(self, index: int):
        val = self.usb_charging_combo.currentData()
        if val is None:
            return
        ok, msg = self.hardware.set_usb_charging(int(val))
        if not ok:
            self._message("warning",  "Erro", msg)

    def _on_kbd_timeout_toggled(self, checked: bool):
        ok, msg = self.hardware.set_backlight_timeout(checked)
        if not ok:
            self.kbd_timeout_cb.blockSignals(True)
            self.kbd_timeout_cb.setChecked(not checked)
            self.kbd_timeout_cb.blockSignals(False)
            self._message("warning",  "Erro", msg)

    def _refresh_metrics(self):
        curr_prof = self.hardware.get_current_profile()
        if self._virtual_turbo_active:
            if curr_prof in ("balanced-performance", "performance"):
                curr_prof = "turbo"
            else:
                self._virtual_turbo_active = False
        self.status_label.setText(f"MODO: {curr_prof.upper()}")

        if curr_prof in self.mode_buttons and not self.mode_buttons[curr_prof].isChecked():
            self.mode_buttons[curr_prof].setChecked(True)

        bat = self.hardware.get_battery_info()
        on_ac = bat.get("on_ac")
        self._update_power_mode_options(on_ac)
        bat_pct = bat.get("capacity", 100)
        if on_ac is None:
            self.power_badge.setText(f"⚡ {bat_pct}% — fonte desconhecida")
        else:
            self.power_badge.setText(f"⚡ {bat_pct}% AC" if on_ac else f"🔋 {bat_pct}%")

        self._evaluate_power_auto_switch(on_ac, bat_pct)
        curr_prof = self.hardware.get_current_profile()
        if self._virtual_turbo_active:
            if curr_prof in ("balanced-performance", "performance"):
                curr_prof = "turbo"
            else:
                self._virtual_turbo_active = False
        self.status_label.setText(f"MODO: {curr_prof.upper()}")
        if curr_prof in self.mode_buttons and not self.mode_buttons[curr_prof].isChecked():
            self.mode_buttons[curr_prof].setChecked(True)

        sys_usage = self.hardware.get_system_usage()
        self.home_sys_lbl.setText(
            f"CPU: {sys_usage['cpu_pct']:.0f}%  |  RAM: {sys_usage['ram_pct']:.0f}%  |  Bateria: {bat_pct}% ({bat.get('status', '')})"
        )

        fans = self.hardware.get_fan_speeds()
        temps = self.hardware.get_temperatures()

        cpu_t = temps.get('cpu', 0.0)
        gpu_t = temps.get('gpu', 0.0)
        self._refresh_prediction_indicator()
        self._refresh_fan_stall_warning(fans)
        self._update_prediction_test(cpu_t, gpu_t)

        if cpu_t > 0:
            self.peak_cpu_temp = max(self.peak_cpu_temp, cpu_t)
        if gpu_t > 0:
            self.peak_gpu_temp = max(self.peak_gpu_temp, gpu_t)
        p_cpu_str = f"{self.peak_cpu_temp:.0f}°C" if self.peak_cpu_temp > 0 else "--°C"
        p_gpu_str = f"{self.peak_gpu_temp:.0f}°C" if self.peak_gpu_temp > 0 else "--°C"
        self.home_peaks_lbl.setText(f"Picos da Sessão: CPU {p_cpu_str}  |  GPU {p_gpu_str}")

        now_ts = time.monotonic()
        dt = max(0.0, min(10.0, now_ts - self._last_stats_ts))
        self._last_stats_ts = now_ts
        self.session_mode_seconds[curr_prof] = self.session_mode_seconds.get(curr_prof, 0.0) + dt

        if cpu_t > 0 or gpu_t > 0:
            self._cpu_temp_sum += cpu_t
            self._gpu_temp_sum += gpu_t
            self._temp_samples += 1

        if self._temp_samples > 0:
            avg_cpu = self._cpu_temp_sum / self._temp_samples
            avg_gpu = self._gpu_temp_sum / self._temp_samples
            self.home_avg_lbl.setText(f"Média Térmica: CPU {avg_cpu:.1f}°C  |  GPU {avg_gpu:.1f}°C")

        self.home_mode_time_lbl.setText(self._format_mode_times())

        self.cpu_gauge.set_metrics(cpu_t, fans.get('cpu_rpm', 0), fans.get('cpu_pct', 0))
        self.gpu_gauge.set_metrics(gpu_t, fans.get('gpu_rpm', 0), fans.get('gpu_pct', 0))

        self.curve_plot.set_current_temps(cpu_t, gpu_t)
        self.temp_history_widget.add_sample(cpu_t, gpu_t)

        override_preset = self.curve_worker.override_preset_name
        if override_preset and override_preset in self.curve_manager.config.get("presets", {}):
            self._display_curve_preset(override_preset)
            active_preset = override_preset
        else:
            active_preset = self.curve_manager.config.get("selected_preset_cpu", "")
            if self.curve_manager.config.get("sync_with_acer_mode", True):
                self._sync_curve_ui_to_profile(curr_prof)
                active_preset = self.curve_manager.config.get("selected_preset_cpu", active_preset)
            elif active_preset:
                self._display_curve_preset(active_preset)
        self.home_preset_lbl.setText(f"Curva Ativa: {active_preset}")
        self.sidebar_curve_lbl.setText(f"Curva: {active_preset}")

        self._write_live_status(curr_prof, active_preset, cpu_t, gpu_t, fans, on_ac, bat_pct)

        if self.hardware.is_damx_daemon_active():
            self.damx_status_lbl.setText("✓ DAMX-Daemon Oficial detectado e sincronizado via /var/run/DAMX.sock")
            self.damx_status_lbl.setStyleSheet("color: #00c8ff; font-weight: 700;")
        elif os.path.exists(self.hardware.nitro_sense_dir):
            self.damx_status_lbl.setText("✓ Driver Linuwu-Sense ativo diretamente (Modo WMI Completo)")
            self.damx_status_lbl.setStyleSheet("color: #00e676; font-weight: 700;")
        elif self.hardware.is_linuwu_driver_active():
            self.damx_status_lbl.setText("✓ Driver oficial acer_wmi (predator_v4) ativo — Perfis EC, Temps e RPM ativos")
            self.damx_status_lbl.setStyleSheet("color: #00e676; font-weight: 700;")
        else:
            self.damx_status_lbl.setText("⚠ Modo CPU/Software ativo (driver Linuwu-Sense ausente — controle de fans indisponível neste kernel)")
            self.damx_status_lbl.setStyleSheet("color: #ffb300; font-weight: 700;")

        translate_widget_tree(self, self.ui_language)

    def _refresh_prediction_indicator(self):
        snapshot = self.curve_worker.get_status_snapshot()
        if not self.curve_manager.config.get("enabled", False) or not snapshot.get("control_active", False):
            self.home_prediction_lbl.setText("Previsão térmica: controle dinâmico de fan desativado")
            self.home_prediction_lbl.setStyleSheet("color: #8c95a6; font-weight: 700; font-size: 11px;")
        elif not snapshot.get("prediction_enabled", False):
            self.home_prediction_lbl.setText("Previsão térmica: desligada")
            self.home_prediction_lbl.setStyleSheet("color: #8c95a6; font-weight: 700; font-size: 11px;")
        elif not snapshot.get("performance_mode", False):
            self.home_prediction_lbl.setText("Previsão térmica: disponível nos modos Desempenho/Turbo")
            self.home_prediction_lbl.setStyleSheet("color: #8c95a6; font-weight: 700; font-size: 11px;")
        elif snapshot.get("prediction_active", False):
            self.home_prediction_lbl.setText(
                "Previsão ativa — CPU: "
                f"{snapshot.get('cpu_temp', 0):.0f} → {snapshot.get('cpu_predicted_temp', 0):.0f}°C "
                f"(+{max(0.0, snapshot.get('cpu_rise_rate', 0)):.1f}°C/s); "
                "GPU: "
                f"{snapshot.get('gpu_temp', 0):.0f} → {snapshot.get('gpu_predicted_temp', 0):.0f}°C "
                f"(+{max(0.0, snapshot.get('gpu_rise_rate', 0)):.1f}°C/s)"
            )
            self.home_prediction_lbl.setStyleSheet("color: #00c8ff; font-weight: 800; font-size: 11px;")
        else:
            self.home_prediction_lbl.setText("Previsão térmica: monitorando tendência de temperatura")
            self.home_prediction_lbl.setStyleSheet("color: #8c95a6; font-weight: 700; font-size: 11px;")

    def _refresh_fan_stall_warning(self, fans: Dict[str, Any]):
        snapshot = self.curve_worker.get_status_snapshot()
        if not self.curve_manager.config.get("enabled", False) or not snapshot.get("control_active", False):
            self._fan_zero_since = {"CPU": None, "GPU": None}
            self.home_fan_warning_lbl.clear()
            self.home_fan_warning_lbl.hide()
            return
        hwmon_path = getattr(self.hardware, "hwmon_path", None)
        now = time.monotonic()
        warnings = []
        for name, target_key, rpm_key, sensor_file, pct_key in (
            ("CPU", "cpu_target", "cpu_rpm", "fan1_input", "cpu_pct"),
            ("GPU", "gpu_target", "gpu_rpm", "fan2_input", "gpu_pct"),
        ):
            has_rpm_sensor = bool(hwmon_path and os.path.exists(os.path.join(hwmon_path, sensor_file)))
            requested = snapshot.get(target_key)
            if requested is None:
                requested = fans.get(pct_key, 0)
            rpm = int(fans.get(rpm_key, 0) or 0)
            if has_rpm_sensor and requested >= 35 and rpm <= 0:
                if self._fan_zero_since[name] is None:
                    self._fan_zero_since[name] = now
                elif now - self._fan_zero_since[name] >= 8.0:
                    warnings.append(name)
            else:
                self._fan_zero_since[name] = None

        if warnings:
            self.home_fan_warning_lbl.setText(
                "⚠ RPM zerado com comando de rotação ativo: " + ", ".join(warnings) + ". Verifique a ventoinha."
            )
            self.home_fan_warning_lbl.show()
        else:
            self.home_fan_warning_lbl.clear()
            self.home_fan_warning_lbl.hide()

    def _on_app_state_changed(self, active_rule):
        previous_rule = self._active_app_rule
        if active_rule and not previous_rule and get_easyeffects_command():
            self._audio_restore_preset = get_last_loaded_output_preset() or None
        self._active_app_rule = active_rule
        if active_rule:
            app_name = active_rule.get("name")
            prof = active_rule.get("profile")
            curv = active_rule.get("fan_curve", "Padrão do Sistema")
            txt = f"● Ativo: {app_name} | Modo: {prof} | Curva: {curv}"
            self.matched_app_label.setText(txt)
            self.matched_app_label.setStyleSheet("color: #ff2e4c; font-weight: 800;")
            self.home_app_lbl.setText(f"App Ativo: {app_name} ({prof})")
            self.home_app_lbl.setStyleSheet("color: #ff2e4c; font-weight: 700; font-size: 12px;")
            target_audio = self._resolve_context_audio_preset()
            if target_audio:
                if target_audio != self._audio_current_preset:
                    self._apply_audio_preset(target_audio)
            elif previous_rule and previous_rule.get("audio_preset"):
                restore = self._audio_restore_preset or ""
                if restore != self._audio_current_preset:
                    self._apply_audio_preset(restore)
            actual_prof = self.hardware.get_current_profile()
            if prof:
                expected_prof = self.hardware.resolve_profile_name(prof)
                if actual_prof != expected_prof:
                    ok, msg = self.hardware.set_thermal_profile(prof, allow_prompt=True)
                    if ok:
                        if self.curve_manager.config.get("manage_os_power_profile", False):
                            self.hardware.apply_cpu_tuning_for_profile(prof, self.curve_manager.config)
                        actual_prof = self.hardware.get_current_profile()
                    else:
                        logger.warning("Could not apply app profile '%s': %s", prof, msg)
            self.status_label.setText(f"MODO: {actual_prof.upper()}")
            if actual_prof in self.mode_buttons:
                self.mode_buttons[actual_prof].setChecked(True)
            if curv and curv != "Padrão do Sistema" and curv in self.curve_manager.config.get("presets", {}):
                if self.curve_worker.override_preset_name != curv:
                    self.curve_worker.set_app_curve_override(curv)
                self._display_curve_preset(curv)
            else:
                self._sync_curve_ui_to_profile(actual_prof)
        else:
            if previous_rule:
                # The watcher restores default_profile after an app exits.
                self._last_power_state = None
            self.matched_app_label.setText("Nenhum app monitorado em execução")
            self.matched_app_label.setStyleSheet("color: #8c95a6; font-style: italic;")
            self.home_app_lbl.setText("App Monitorado: Nenhum em execução")
            self.home_app_lbl.setStyleSheet("color: #8c95a6; font-size: 12px;")
            restore = self._resolve_context_audio_preset() or self._audio_restore_preset or ""
            if restore and restore != self._audio_current_preset:
                self._apply_audio_preset(restore)
            self._audio_restore_preset = None
            actual_prof = self.hardware.get_current_profile()
            self.status_label.setText(f"MODO: {actual_prof.upper()}")
            if actual_prof in self.mode_buttons:
                self.mode_buttons[actual_prof].setChecked(True)
            self._sync_curve_ui_to_profile(actual_prof)
        if getattr(self, "tray_icon", None) is not None:
            self._update_tray_menu()

    def _load_app_table(self):
        apps = self.rule_manager.config.get("apps", [])
        self.app_table.setRowCount(len(apps))

        for row, app in enumerate(apps):
            cb = QCheckBox()
            cb.setChecked(app.get("enabled", True))
            cb.toggled.connect(lambda chk, r=app.get("id"): self._toggle_rule_enabled(r, chk))
            cb_container = QWidget()
            cb_l = QHBoxLayout(cb_container)
            cb_l.addWidget(cb)
            cb_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_l.setContentsMargins(0, 0, 0, 0)
            self.app_table.setCellWidget(row, 0, cb_container)

            self.app_table.setItem(row, 1, QTableWidgetItem(app.get("name", "")))
            self.app_table.setItem(row, 2, QTableWidgetItem(app.get("pattern", "")))
            self.app_table.setItem(row, 3, QTableWidgetItem(app.get("profile", "").upper()))
            self.app_table.setItem(row, 4, QTableWidgetItem(app.get("fan_curve", "Padrão do Sistema")))
            self.app_table.setItem(row, 5, QTableWidgetItem(app.get("audio_preset") or "Padrão"))
        self._refresh_rule_conflicts()

    def _refresh_rule_conflicts(self):
        conflicts = self.rule_manager.find_conflicts()
        if not conflicts:
            self.conflict_status_lbl.setText("✓ Nenhum conflito de regras habilitadas detectado.")
            self.conflict_status_lbl.setStyleSheet("color: #00e676; font-weight: 700;")
            return
        first = conflicts[0]
        self.conflict_status_lbl.setText(
            f"⚠ {len(conflicts)} possível(is) conflito(s). Exemplo: '{first['first'].get('name')}' e "
            f"'{first['second'].get('name')}' têm padrões sobrepostos. Verifique qual regra será aplicada."
        )
        self.conflict_status_lbl.setStyleSheet("color: #ffb300; font-weight: 700;")

    def _show_rule_conflicts(self):
        conflicts = self.rule_manager.find_conflicts()
        if not conflicts:
            self._message("information", "Diagnóstico de Regras", "Nenhum conflito de regras habilitadas foi identificado.")
            return
        details = []
        for index, conflict in enumerate(conflicts, 1):
            first, second, winner = conflict["first"], conflict["second"], conflict["winner"]
            details.append(
                f"{index}. {first.get('name')} [{first.get('pattern')}] ↔ "
                f"{second.get('name')} [{second.get('pattern')}]\n"
                f"   {conflict['reason']}. Será aplicada: {winner.get('name')} "
                f"(o DAMX prioriza o padrão mais longo; empates seguem a ordem da tabela)."
            )
        self._message(
            "warning", "Conflitos entre Regras",
            "As regras abaixo podem corresponder ao mesmo processo e configuram ações diferentes:\n\n"
            + "\n\n".join(details),
        )

    def _toggle_rule_enabled(self, rule_id, enabled):
        for app in self.rule_manager.config.get("apps", []):
            if app.get("id") == rule_id:
                app["enabled"] = enabled
                self.rule_manager.save_config()
                break
        self._refresh_rule_conflicts()

    def _toggle_watcher_enabled(self, enabled):
        self.rule_manager.config["enabled"] = enabled
        self.rule_manager.save_config()

    def _on_add_app(self):
        curves = list(self.curve_manager.config.get("presets", {}).keys())
        audio_presets = get_output_presets() if get_easyeffects_command() else []
        diag = AddAppDialog(self, self.hardware.get_available_profiles(), curves,
                            available_audio_presets=audio_presets)
        self._apply_dialog_language(diag)
        if diag.exec() == QDialog.DialogCode.Accepted:
            data = diag.get_rule_data()
            self.rule_manager.add_rule(
                name=data["name"],
                pattern=data["pattern"],
                profile=data["profile"],
                fan_curve=data["fan_curve"],
                match_type=data["match_type"],
                audio_preset=data["audio_preset"]
            )
            self._load_app_table()

    def _on_edit_app(self):
        row = self.app_table.currentRow()
        if row < 0:
            self._message("information",  "Aviso", "Selecione uma regra na tabela para editar.")
            return
        apps = self.rule_manager.config.get("apps", [])
        if row < len(apps):
            rule = apps[row]
            curves = list(self.curve_manager.config.get("presets", {}).keys())
            audio_presets = get_output_presets() if get_easyeffects_command() else []
            diag = AddAppDialog(self, self.hardware.get_available_profiles(), curves,
                                existing_rule=rule, available_audio_presets=audio_presets)
            self._apply_dialog_language(diag)
            if diag.exec() == QDialog.DialogCode.Accepted:
                new_data = diag.get_rule_data()
                new_data["id"] = rule["id"]
                self.rule_manager.update_rule(rule["id"], new_data)
                self._load_app_table()

    def _on_remove_app(self):
        row = self.app_table.currentRow()
        if row < 0:
            self._message("information",  "Aviso", "Selecione uma regra na tabela para remover.")
            return
        apps = self.rule_manager.config.get("apps", [])
        if row < len(apps):
            rule = apps[row]
            reply = self._message("question",  "Confirmar Remoção",
                f"Deseja remover a regra para '{rule.get('name')}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.rule_manager.remove_rule(rule["id"])
                self._load_app_table()

    def _on_test_rule(self):
        row = self.app_table.currentRow()
        if row < 0:
            self._message("information",  "Aviso", "Selecione uma regra na tabela para testar.")
            return
        apps = self.rule_manager.config.get("apps", [])
        if row < len(apps):
            rule = apps[row]
            prof = rule.get("profile")
            curv = rule.get("fan_curve")
            if self.curve_manager.config.get("manage_os_power_profile", False):
                self.hardware.set_thermal_profile(prof)
            if curv and curv != "Padrão do Sistema":
                self.curve_worker.set_app_curve_override(curv)
            self._message("information",  "Teste Aplicado",
                f"Curva '{curv}' aplicada temporariamente para teste!"
                if not self.curve_manager.config.get("manage_os_power_profile", False)
                else f"Modo '{prof}' e Curva '{curv}' aplicados temporariamente para teste!"
            )

    # --- Tray, Autostart & Single Instance ---

    def _get_icon_path(self) -> str:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        local_icon = os.path.join(script_dir, "icon.png")
        if os.path.exists(local_icon):
            return local_icon
        return local_icon

    def _create_app_icon(self) -> QIcon:
        icon_path = self._get_icon_path()
        if os.path.exists(icon_path):
            return QIcon(icon_path)
        pix = QPixmap(64, 64)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(QColor("#0b0c10")))
        p.setPen(QPen(QColor("#e60023"), 4))
        p.drawEllipse(4, 4, 56, 56)
        p.setPen(QPen(QColor("#ffffff")))
        p.setFont(QFont("Segoe UI", 24, QFont.Weight.Black))
        p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "N")
        p.end()
        return QIcon(pix)

    def _format_mode_times(self) -> str:
        if not self.session_mode_seconds:
            return "Tempo por Modo: --"
        mode_names = {
            "low-power": "Eco",
            "quiet": "Silenciosa",
            "balanced": "Normal",
            "balanced-performance": "Desempenho",
            "performance": "Turbo",
            "turbo": "Turbo",
        }
        parts = []
        for prof, secs in sorted(self.session_mode_seconds.items(), key=lambda kv: kv[1], reverse=True):
            s = int(secs)
            if s < 60:
                t_str = f"{s}s"
            elif s < 3600:
                t_str = f"{s // 60}m"
            else:
                t_str = f"{s // 3600}h{(s % 3600) // 60:02d}m"
            parts.append(f"{mode_names.get(prof, prof.capitalize())} {t_str}")
        return "Tempo por Modo: " + " • ".join(parts[:4])

    def _write_live_status(
        self,
        profile: str,
        curve: str,
        cpu_temp: float,
        gpu_temp: float,
        fans: Dict[str, Any],
        on_ac: Optional[bool],
        bat_pct: int,
    ):
        try:
            status_dir = os.path.expanduser("~/.config/damx")
            os.makedirs(status_dir, exist_ok=True)
            payload = {
                "profile": profile,
                "curve": curve,
                "cpu_temp": round(cpu_temp, 1),
                "gpu_temp": round(gpu_temp, 1),
                "cpu_rpm": fans.get("cpu_rpm", 0),
                "gpu_rpm": fans.get("gpu_rpm", 0),
                "on_ac": on_ac,
                "bat_pct": bat_pct,
                "ts": int(time.time()),
            }
            with open(os.path.join(status_dir, "live_status.json"), "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
        except Exception:
            pass

    def _install_plasma_widget(self):
        import subprocess, shutil
        pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plasmoid", "com.damx.nitrosense")
        if not os.path.isdir(pkg_dir) or not os.path.isfile(os.path.join(pkg_dir, "metadata.json")):
            self._message("warning",  "Widget não encontrado", f"Pasta do widget não encontrada em:\n{pkg_dir}")
            return
        kpkg = shutil.which("kpackagetool6")
        if not kpkg:
            self._message("warning",
                "KDE Plasma 6 não detectado",
                "Este widget requer Plasma 6 e a ferramenta kpackagetool6.",
            )
            return

        res = subprocess.run(
            [kpkg, "--type", "Plasma/Applet", "--upgrade", pkg_dir],
            capture_output=True, text=True, timeout=20,
        )
        if res.returncode != 0:
            res = subprocess.run(
                [kpkg, "--type", "Plasma/Applet", "--install", pkg_dir],
                capture_output=True, text=True, timeout=20,
            )
        if res.returncode != 0:
            detail = (res.stderr or res.stdout).strip() or "O kpackagetool6 não informou o motivo."
            self._message("warning", "Erro ao instalar widget", detail)
            return

        verify_result = subprocess.run(
            [kpkg, "--type", "Plasma/Applet", "--show", "com.damx.nitrosense"],
            capture_output=True, text=True, timeout=15,
        )
        if verify_result.returncode != 0:
            detail = (verify_result.stderr or verify_result.stdout).strip()
            self._message(
                "warning", "Não foi possível confirmar a instalação do widget",
                detail or "O kpackagetool6 não encontrou com.damx.nitrosense após a instalação.",
            )
            return

        qdbus = shutil.which("qdbus6") or shutil.which("qdbus-qt6") or shutil.which("qdbus")
        if not qdbus:
            self._message(
                "warning", "Widget instalado, mas não adicionado ao painel",
                "O pacote foi instalado. Não encontrei qdbus6 para adicioná-lo automaticamente. "
                "Abra Adicionar Widgets no Plasma e procure por DAMX NitroSense.",
            )
            return

        plasma_script = r'''var pluginId = "com.damx.nitrosense";
var panelList = panels();
var alreadyAdded = false;
for (var i = 0; i < panelList.length; ++i) {
    var widgets = panelList[i].widgets();
    for (var j = 0; j < widgets.length; ++j) {
        if (widgets[j].type === pluginId) alreadyAdded = true;
    }
}
if (!alreadyAdded) {
    if (panelList.length > 0) {
        panelList[0].addWidget(pluginId);
    } else {
        var newPanel = new Panel();
        newPanel.location = "bottom";
        newPanel.addWidget(pluginId);
    }
}'''
        try:
            add_result = subprocess.run(
                [qdbus, "org.kde.plasmashell", "/PlasmaShell",
                 "org.kde.PlasmaShell.evaluateScript", plasma_script],
                capture_output=True, text=True, timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._message(
                "warning", "Widget instalado, mas não adicionado ao painel",
                f"O pacote foi instalado, mas o Plasma não respondeu ao pedido para adicioná-lo.\n{exc}",
            )
            return

        if add_result.returncode != 0:
            detail = (add_result.stderr or add_result.stdout).strip()
            self._message(
                "warning", "Widget instalado, mas não adicionado ao painel",
                "O pacote está instalado, mas não consegui incluí-lo no painel. "
                "Tente novamente após reiniciar o Plasma.\n" + detail,
            )
            return

        self._message(
            "information", "Widget DAMX NitroSense instalado",
            "O widget foi instalado e adicionado ao painel do KDE Plasma.",
        )

    def _reset_temp_peaks(self):
        temps = self.hardware.get_temperatures()
        cpu_t = max(0.0, float(temps.get("cpu", 0.0)))
        gpu_t = max(0.0, float(temps.get("gpu", 0.0)))
        self.peak_cpu_temp = cpu_t
        self.peak_gpu_temp = gpu_t
        self._cpu_temp_sum = cpu_t if cpu_t > 0 else 0.0
        self._gpu_temp_sum = gpu_t if gpu_t > 0 else 0.0
        self._temp_samples = 1 if (cpu_t > 0 or gpu_t > 0) else 0
        self.session_mode_seconds.clear()
        self._last_stats_ts = time.monotonic()

        p_cpu_str = f"{self.peak_cpu_temp:.0f}°C" if self.peak_cpu_temp > 0 else "--°C"
        p_gpu_str = f"{self.peak_gpu_temp:.0f}°C" if self.peak_gpu_temp > 0 else "--°C"
        self.home_peaks_lbl.setText(f"Picos da Sessão: CPU {p_cpu_str}  |  GPU {p_gpu_str}")
        if self._temp_samples > 0:
            self.home_avg_lbl.setText(f"Média Térmica: CPU {cpu_t:.1f}°C  |  GPU {gpu_t:.1f}°C")
        else:
            self.home_avg_lbl.setText("Média Térmica: CPU --°C  |  GPU --°C")
        self.home_mode_time_lbl.setText("Tempo por Modo: --")

    def _on_manage_os_power_toggled(self, enabled: bool):
        self.curve_manager.config["manage_os_power_profile"] = enabled
        self.curve_manager.save_config()
        self.watcher.set_fan_config(self.curve_manager.config)
        self._last_power_state = None  # force re-evaluation on next tick

    def _on_power_settings_changed(self, *args):
        self.curve_manager.config["auto_power_switch"] = self.auto_power_cb.isChecked()
        self.curve_manager.config["ac_profile"] = self.ac_profile_combo.currentText()
        self.curve_manager.config["battery_profile"] = self.bat_profile_combo.currentText()
        self.curve_manager.config["low_battery_switch"] = self.low_bat_switch_cb.isChecked()
        self.curve_manager.config["low_battery_threshold"] = self.low_bat_thresh_spin.value()
        self.curve_manager.config["low_battery_profile"] = self.low_bat_profile_combo.currentText()
        self.curve_manager.save_config()
        self.watcher.set_fan_config(self.curve_manager.config)
        self._last_power_state = None
        self._power_manual_override = False
        battery = self.hardware.get_battery_info()
        self._evaluate_power_auto_switch(battery.get("on_ac"), int(battery.get("capacity", 100)))

    def _remember_manual_profile(self, profile: str):
        """Remember the user's explicit mode choice as the app-rule fallback."""
        if profile not in self.hardware.get_available_profiles():
            return
        self.rule_manager.config["default_profile"] = profile
        self.rule_manager.save_config()

    def _remember_power_state_for_manual_override(self):
        """Keep auto-power logic from undoing a manual mode selection in the same power state."""
        self._power_manual_override = True
        self._power_enforce_until = 0.0
        if not self.curve_manager.config.get("auto_power_switch", False):
            return
        battery = self.hardware.get_battery_info()
        on_ac = battery.get("on_ac")
        if on_ac is None:
            self._last_power_state = None
        elif on_ac:
            self._last_power_state = "ac"
        elif (
            self.curve_manager.config.get("low_battery_switch", True)
            and int(battery.get("capacity", 100)) <= int(self.curve_manager.config.get("low_battery_threshold", 25))
        ):
            self._last_power_state = "low_bat"
        else:
            self._last_power_state = "bat"

    def _on_eco_cooldown_settings_changed(self, *args):
        self.curve_manager.config["postgame_cooldown_enabled"] = self.postgame_cb.isChecked()
        self.curve_manager.config["postgame_cooldown_seconds"] = self.postgame_secs_spin.value()
        self.curve_manager.config["postgame_cooldown_max_temp"] = float(self.postgame_temp_spin.value())
        self.curve_manager.config["postgame_cooldown_fan_pct"] = self.postgame_fan_spin.value()
        self.curve_manager.config["eco_cpu_turbo_off"] = self.eco_turbo_off_cb.isChecked()
        self.curve_manager.config["eco_cpu_epp"] = self.eco_epp_combo.currentText()
        self.curve_manager.save_config()
        self.watcher.set_fan_config(self.curve_manager.config)
        if self.curve_manager.config.get("manage_os_power_profile", False):
            curr_prof = self.hardware.get_current_profile()
        if self._virtual_turbo_active:
            if curr_prof in ("balanced-performance", "performance"):
                curr_prof = "turbo"
            else:
                self._virtual_turbo_active = False
            if (curr_prof or "").lower() in ("low-power", "eco"):
                self.hardware.apply_cpu_tuning_for_profile(curr_prof, self.curve_manager.config)

    def _apply_profile_and_sync(
        self, profile: str, notify_msg: Optional[str] = None, allow_prompt: bool = True
    ) -> bool:
        ok, msg = self.hardware.set_thermal_profile(profile, allow_prompt=allow_prompt)
        if not ok:
            self._last_profile_apply_error = msg
            return False
        self._last_profile_apply_error = ""
        self._virtual_turbo_active = (
            profile == "turbo" and "turbo" not in self.hardware.get_available_profiles()
        )
        if self.curve_manager.config.get("manage_os_power_profile", False):
            self.hardware.apply_cpu_tuning_for_profile(profile, self.curve_manager.config)
        self.status_label.setText(f"MODO: {profile.upper()}")
        if profile in self.mode_buttons:
            self.mode_buttons[profile].setChecked(True)
        self._sync_curve_ui_to_profile(profile)
        if (
            notify_msg
            and self.tray_icon is not None
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            self.tray_icon.showMessage(
                "DAMX NitroSense",
                notify_msg,
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
        return True

    def _evaluate_power_auto_switch(self, on_ac: Optional[bool], bat_pct: int):
        cfg = self.curve_manager.config
        if not cfg.get("auto_power_switch", False):
            self._last_power_state = None
            if hasattr(self, "power_auto_status_lbl"):
                self.power_auto_status_lbl.setText("Troca automática desativada.")
            return
        if (
            self._active_app_rule is not None
            or self.watcher.active_rule is not None
            or self.curve_worker.override_preset_name
        ):
            self._last_power_state = None
            if hasattr(self, "power_auto_status_lbl"):
                self.power_auto_status_lbl.setText("Aguardando o app monitorado terminar para aplicar o perfil de energia.")
            return

        if on_ac is None:
            self._last_power_state = None
            self.power_auto_status_lbl.setText("Não foi possível detectar se o notebook está na tomada ou na bateria.")
            return

        threshold = int(cfg.get("low_battery_threshold", 25))
        if on_ac:
            state = "ac"
            target_profile = cfg.get("ac_profile", "balanced")
            reason = f"Carregador conectado → modo {target_profile.upper()}"
        elif cfg.get("low_battery_switch", True) and bat_pct <= threshold:
            state = "low_bat"
            target_profile = cfg.get("low_battery_profile", "low-power")
            reason = f"Bateria em {bat_pct}% (≤ {threshold}%) → modo {target_profile.upper()}"
        else:
            state = "bat"
            target_profile = cfg.get("battery_profile", "low-power")
            reason = f"Na bateria ({bat_pct}%) → modo {target_profile.upper()}"

        if not target_profile:
            self._last_power_state = state
            self.power_auto_status_lbl.setText("Este hardware não oferece um perfil permitido para uso na bateria.")
            return

        if state != self._last_power_state:
            is_initial = self._last_power_state is None
            if is_initial and self._power_manual_override:
                self._last_power_state = state
                self.power_auto_status_lbl.setText(
                    f"Modo manual {self.hardware.get_current_profile().upper()} mantido até a próxima troca de alimentação."
                )
                return
            self._power_manual_override = False
            applied = True
            if self.hardware.get_current_profile() != target_profile:
                applied = self._apply_profile_and_sync(
                    target_profile,
                    notify_msg=None if is_initial else reason,
                    # A single auth prompt is necessary on systems missing the
                    # installer's passwordless sysfs rule. Failed attempts are latched below.
                    allow_prompt=True,
                )
            if applied:
                self._last_power_state = state
                # Enforce target briefly after a source transition so OS or firmware events do not revert it.
                self._power_enforce_until = time.monotonic() + 8.0
                self.power_auto_status_lbl.setText(reason)
            else:
                # Latch this state after a failed attempt so a rejected/cancelled
                # pkexec dialog is not reopened on every 1.5-second metrics refresh.
                self._last_power_state = state
                self._power_enforce_until = 0.0
                self.power_auto_status_lbl.setText(
                    f"Não foi possível aplicar {target_profile}: {self._last_profile_apply_error}. "
                    "Altere a configuração ou reconecte o carregador para tentar novamente."
                )
        elif not self._power_manual_override and time.monotonic() < self._power_enforce_until:
            if self.hardware.get_current_profile() != target_profile:
                if not self._apply_profile_and_sync(
                    target_profile,
                    notify_msg=None,
                    allow_prompt=False,
                ):
                    self.power_auto_status_lbl.setText(f"Não foi possível aplicar {target_profile}: {self._last_profile_apply_error}")

    def _init_tray(self):
        app_icon = self._create_app_icon()
        self.setWindowIcon(app_icon)

        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray_icon = QSystemTrayIcon(app_icon, self)
        self.tray_icon.setToolTip("DAMX NitroSense (Em segundo plano)")

        self.tray_menu = QMenu(self)
        self.tray_menu.setStyleSheet("""
            QMenu {
                background-color: #13151b;
                color: #f0f2f5;
                border: 1px solid #e60023;
                border-radius: 6px;
                padding: 6px;
            }
            QMenu::item {
                padding: 7px 20px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: rgba(230, 0, 35, 0.25);
                color: #ffffff;
            }
            QMenu::item:disabled {
                color: #8c95a6;
            }
        """)

        self.tray_status_action = QAction("DAMX NitroSense Ativo", self)
        self.tray_status_action.setEnabled(False)
        self.tray_menu.addAction(self.tray_status_action)
        self.tray_menu.addSeparator()

        # Direct 1-click mode switching at the top level of the taskbar tray menu
        self.tray_mode_actions.clear()
        mode_labels = {
            "low-power": "Modo: Eco",
            "quiet": "Modo: Silenciosa",
            "balanced": "Modo: Normal",
            "balanced-performance": "Modo: Desempenho",
            "performance": "Modo: Turbo",
            "turbo": "Modo: Turbo",
        }
        for prof in self.hardware.get_available_profiles():
            label = mode_labels.get(prof, f"Modo: {prof.capitalize()}")
            act = QAction(label, self)
            act.setCheckable(True)
            act.triggered.connect(lambda checked=False, p=prof, lbl=label: self._on_tray_mode_selected(p, lbl))
            self.tray_menu.addAction(act)
            self.tray_mode_actions[prof] = act

        self.tray_menu.addSeparator()

        open_action = QAction("Abrir DAMX NitroSense", self)
        open_action.triggered.connect(self._show_and_raise)
        self.tray_menu.addAction(open_action)

        self.tray_curve_action = QAction("Curva Dinâmica Ativada", self)
        self.tray_curve_action.setCheckable(True)
        self.tray_curve_action.setChecked(self.curve_manager.config.get("enabled", True))
        self.tray_curve_action.triggered.connect(lambda chk: self.enable_curve_cb.setChecked(chk))
        self.tray_menu.addAction(self.tray_curve_action)

        self.tray_presets_menu = QMenu("Preset Acústico", self.tray_menu)
        self.tray_preset_actions.clear()
        for p_name in self.curve_manager.config.get("presets", {}).keys():
            act = QAction(p_name, self)
            act.setCheckable(True)
            act.triggered.connect(lambda checked=False, name=p_name: self._on_tray_preset_selected(name))
            self.tray_presets_menu.addAction(act)
            self.tray_preset_actions[p_name] = act
        self.tray_menu.addMenu(self.tray_presets_menu)

        self.tray_menu.addSeparator()
        quit_action = QAction("Sair Completamente", self)
        quit_action.triggered.connect(self._quit_app)
        self.tray_menu.addAction(quit_action)

        self.tray_menu.aboutToShow.connect(self._update_tray_menu)
        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_mode_selected(self, profile: str, label: str) -> bool:
        if self.hardware.is_on_ac() is False and profile.strip().lower() in BATTERY_RESTRICTED_MODES:
            if self.tray_icon is not None:
                self.tray_icon.showMessage(
                    "DAMX NitroSense",
                    "Este modo não está disponível nos atalhos enquanto o notebook está na bateria.",
                    QSystemTrayIcon.MessageIcon.Warning,
                    2500,
                )
            return False
        self._power_manual_override = True
        self._power_enforce_until = 0.0
        if self._apply_profile_and_sync(profile, notify_msg=f"Modo alterado para {label}"):
            self._remember_manual_profile(profile)
            self._remember_power_state_for_manual_override()
            self._refresh_metrics()
            return True
        else:
            self._power_manual_override = False
            error = getattr(self, "_last_profile_apply_error", "Falha ao aplicar o perfil.")
            if hasattr(self, "power_auto_status_lbl"):
                self.power_auto_status_lbl.setText(f"Não foi possível aplicar {profile}: {error}")
            if self.tray_icon is not None:
                self.tray_icon.showMessage(
                    "Falha ao alterar modo",
                    error,
                    QSystemTrayIcon.MessageIcon.Warning,
                    4000,
                )
            return False

    def _on_tray_preset_selected(self, preset_name: str):
        self._set_curve_preset_name(preset_name)
        if self.tray_icon is not None and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.showMessage(
                "DAMX NitroSense",
                f"Curva alterada para {preset_name}",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )

    def _update_tray_menu(self):
        self._update_power_mode_options(self.hardware.is_on_ac())
        curr_prof = self.hardware.get_current_profile()
        if self._virtual_turbo_active:
            if curr_prof in ("balanced-performance", "performance"):
                curr_prof = "turbo"
            else:
                self._virtual_turbo_active = False
        prof = curr_prof.upper()
        temps = self.hardware.get_temperatures()
        preset = self.curve_worker.override_preset_name or self.curve_manager.config.get("selected_preset_cpu", "")
        self.tray_status_action.setText(
            f"Modo: {prof} | CPU {temps.get('cpu', 0):.0f}°C | GPU {temps.get('gpu', 0):.0f}°C"
        )
        self.tray_curve_action.setChecked(self.enable_curve_cb.isChecked())
        for p, act in self.tray_mode_actions.items():
            act.setChecked(p == curr_prof)
        for p_name, act in self.tray_preset_actions.items():
            act.setChecked(p_name == preset)
        self.tray_icon.setToolTip(f"DAMX NitroSense ({prof}) - {preset}")

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self._show_and_raise()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            on_ac = self.hardware.is_on_ac()
            available = self.hardware.get_available_profiles()
            if on_ac is False:
                available = [p for p in available if p.strip().lower() not in BATTERY_RESTRICTED_MODES]
            if available:
                curr = self.hardware.get_current_profile()
                idx = available.index(curr) if curr in available else -1
                nxt = available[(idx + 1) % len(available)]
                self._on_tray_mode_selected(nxt, nxt.capitalize())

    def _update_power_mode_options(self, on_ac: Optional[bool]):
        if on_ac is None:
            return
        restrict = not on_ac
        for profile, button in self.mode_buttons.items():
            button.setVisible(not restrict or profile.strip().lower() not in BATTERY_RESTRICTED_MODES)
        for profile, action in self.tray_mode_actions.items():
            action.setVisible(not restrict or profile.strip().lower() not in BATTERY_RESTRICTED_MODES)

    def _show_and_raise(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self):
        self._force_quit = True
        self.close()
        QApplication.quit()

    def _is_autostart_enabled(self) -> bool:
        path = os.path.expanduser("~/.config/autostart/damx-profile-manager.desktop")
        return os.path.exists(path)

    def _toggle_start_minimized(self, enabled: bool):
        self.curve_manager.config["start_minimized"] = enabled
        self.curve_manager.save_config()
        if self._is_autostart_enabled():
            self._toggle_autostart(True)

    def _toggle_minimize_to_tray(self, enabled: bool):
        self.curve_manager.config["minimize_to_tray"] = enabled
        self.curve_manager.save_config()

    def _toggle_autostart(self, enabled: bool):
        autostart_dir = os.path.expanduser("~/.config/autostart")
        os.makedirs(autostart_dir, exist_ok=True)
        desktop_file = os.path.join(autostart_dir, "damx-profile-manager.desktop")

        if enabled:
            script_path = os.path.abspath(__file__)
            icon_path = self._get_icon_path()
            icon_val = icon_path if os.path.exists(icon_path) else "damx"
            min_flag = " --minimized" if self.curve_manager.config.get("start_minimized", True) else ""
            content = f"""[Desktop Entry]
Type=Application
Name=DAMX NitroSense - Curvas & Perfis
Comment=Curvas acusticas e perfis por app para Acer Nitro/Predator
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "{script_path}"{min_flag}
Icon={icon_val}
Terminal=false
Categories=Utility;System;
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
StartupNotify=false
"""
            with open(desktop_file, "w") as f:
                f.write(content)
        else:
            if os.path.exists(desktop_file):
                os.remove(desktop_file)

    def _find_source_repo_dir(self) -> Optional[str]:
        candidates = []
        saved_dir = self.curve_manager.config.get("source_repo_dir")
        if saved_dir:
            candidates.append(saved_dir)

        script_dir = os.path.dirname(os.path.abspath(__file__))
        if os.path.isdir(os.path.join(script_dir, ".git")):
            candidates.append(script_dir)

        candidates.extend([
            os.path.expanduser("~/Documentos/MyProjects/DAMX-ProfileManager"),
            os.path.expanduser("~/Documents/MyProjects/DAMX-ProfileManager"),
            os.path.expanduser("~/Projetos/DAMX-ProfileManager"),
            os.path.expanduser("~/Projects/DAMX-ProfileManager"),
            os.path.expanduser("~/DAMX-ProfileManager"),
        ])

        for candidate in candidates:
            if candidate and os.path.isfile(os.path.join(candidate, "damx_gui.py")):
                return os.path.abspath(candidate)

        chosen = QFileDialog.getExistingDirectory(
            self,
            "Selecionar pasta do projeto DAMX-ProfileManager",
            os.path.expanduser("~"),
        )
        if chosen and os.path.isfile(os.path.join(chosen, "damx_gui.py")):
            return os.path.abspath(chosen)
        return None

    def _update_and_restart_app(self):
        source_dir = self._find_source_repo_dir()
        if not source_dir:
            self._message(
                "warning",
                "Projeto não encontrado",
                "Não foi possível localizar a pasta do projeto DAMX-ProfileManager com damx_gui.py.",
            )
            return

        self.curve_manager.config["source_repo_dir"] = source_dir
        self.curve_manager.save_config()

        install_dir = os.path.expanduser("~/.local/share/damx-profile-manager")
        os.makedirs(install_dir, exist_ok=True)

        updated_files = []
        if os.path.abspath(source_dir) != os.path.abspath(install_dir):
            patterns = ["damx_*.py", "99-damx-acerdev.rules", "icon.png"]
            for pattern in patterns:
                for src_path in glob.glob(os.path.join(source_dir, pattern)):
                    dst_path = os.path.join(install_dir, os.path.basename(src_path))
                    shutil.copy2(src_path, dst_path)
                    updated_files.append(os.path.basename(src_path))
            plasmoid_src = os.path.join(source_dir, "plasmoid")
            plasmoid_dst = os.path.join(install_dir, "plasmoid")
            if os.path.isdir(plasmoid_src):
                shutil.copytree(plasmoid_src, plasmoid_dst, dirs_exist_ok=True)

        target_script = os.path.join(install_dir, "damx_gui.py")
        if not os.path.isfile(target_script):
            target_script = os.path.abspath(__file__)

        # Release IPC server and single-instance lock so the restarted instance does not exit as a duplicate.
        if hasattr(self, "_ipc_server") and self._ipc_server is not None:
            self._ipc_server.close()
            self._ipc_server = None
        QLocalServer.removeServer(IPC_SERVER_NAME)
        _release_instance_lock()
        logger.info("Action: _update_and_restart_app spawning restarted instance")

        try:
            env = os.environ.copy()
            env.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
            subprocess.Popen(
                [sys.executable, target_script],
                cwd=os.path.dirname(target_script),
                env=env,
                start_new_session=True,
            )
        except Exception as e:
            self._message("warning", "Erro ao reiniciar", f"Arquivos atualizados ({len(updated_files)}), mas falhou ao reiniciar: {e}")
            return

        self._quit_app()

    def _clear_app_caches(self):
        removed_items = 0
        freed_bytes = 0

        def _dir_size(path: str) -> int:
            total = 0
            for root_dir, _, files in os.walk(path):
                for fn in files:
                    try:
                        total += os.path.getsize(os.path.join(root_dir, fn))
                    except OSError:
                        pass
            return total

        # 1. Remove __pycache__ in installed dir and source repo (if present)
        candidate_roots = [
            os.path.dirname(os.path.abspath(__file__)),
            os.path.expanduser("~/.local/share/damx-profile-manager"),
        ]
        source_dir = self._find_source_repo_dir()
        if source_dir:
            candidate_roots.append(source_dir)

        seen_dirs = set()
        for root_path in candidate_roots:
            if not root_path or not os.path.isdir(root_path):
                continue
            for pycache in glob.glob(os.path.join(root_path, "**", "__pycache__"), recursive=True):
                norm = os.path.abspath(pycache)
                if norm in seen_dirs:
                    continue
                seen_dirs.add(norm)
                try:
                    freed_bytes += _dir_size(norm)
                    shutil.rmtree(norm)
                    removed_items += 1
                except OSError as e:
                    logger.warning(f"Failed to remove pycache {norm}: {e}")

        # 2. Remove ~/.cache/damx
        user_cache_dir = os.path.expanduser("~/.cache/damx")
        if os.path.isdir(user_cache_dir):
            try:
                freed_bytes += _dir_size(user_cache_dir)
                shutil.rmtree(user_cache_dir)
                removed_items += 1
            except OSError as e:
                logger.warning(f"Failed to remove cache dir {user_cache_dir}: {e}")

        # 3. Remove stale /tmp/damx-* files (preserving active lock and IPC socket)
        active_paths = {
            os.path.abspath(INSTANCE_LOCK_PATH),
            os.path.abspath(f"/tmp/{IPC_SERVER_NAME}"),
        }
        for tmp_path in glob.glob("/tmp/damx-*"):
            abs_tmp = os.path.abspath(tmp_path)
            if abs_tmp in active_paths:
                continue
            try:
                if os.path.isdir(abs_tmp):
                    freed_bytes += _dir_size(abs_tmp)
                    shutil.rmtree(abs_tmp)
                else:
                    freed_bytes += os.path.getsize(abs_tmp)
                    os.remove(abs_tmp)
                removed_items += 1
            except OSError as e:
                logger.warning(f"Failed to remove temp path {abs_tmp}: {e}")

        # 4. Remove old rotated log files (keep active damx.log)
        log_dir = os.path.expanduser("~/.config/damx/logs")
        if os.path.isdir(log_dir):
            for rotated in glob.glob(os.path.join(log_dir, "damx.log.*")):
                try:
                    freed_bytes += os.path.getsize(rotated)
                    os.remove(rotated)
                    removed_items += 1
                except OSError as e:
                    logger.warning(f"Failed to remove old log {rotated}: {e}")

        freed_kb = freed_bytes / 1024.0
        logger.info(f"Action: _clear_app_caches removed={removed_items} freed={freed_kb:.1f}KB")
        self._message(
            "info",
            "Limpeza Concluída",
            f"Caches e arquivos temporários limpos com sucesso.\n\n"
            f"Itens removidos: {removed_items}\n"
            f"Espaço liberado: {freed_kb:.1f} KB",
        )

    def _reinstall_menu_entry(self):
        dest_dir = os.path.expanduser("~/.local/share/applications")
        os.makedirs(dest_dir, exist_ok=True)
        desktop_file = os.path.join(dest_dir, "damx-manager.desktop")

        icon_path = self._get_icon_path()

        script_path = os.path.abspath(__file__)
        content = f"""[Desktop Entry]
Type=Application
Name=DAMX NitroSense - Curvas & Perfis
GenericName=Gerenciador de Fans e Perfis Térmicos
Comment=Curvas de ventoinha acústicas e perfis automáticos por aplicativo para Acer Nitro e Predator
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "{script_path}"
Icon={icon_path}
Terminal=false
Categories=Settings;System;HardwareSettings;Utility;
Keywords=acer;nitro;nitrosense;predator;fan;cooling;performance;damx;linuwu;
StartupNotify=true
Actions=Eco;Silenciosa;Normal;Desempenho;

[Desktop Action Eco]
Name=Modo Eco (Economia)
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "{script_path}" --set-mode low-power

[Desktop Action Silenciosa]
Name=Modo Silenciosa (Quiet)
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "{script_path}" --set-mode quiet

[Desktop Action Normal]
Name=Modo Normal (Balanced)
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "{script_path}" --set-mode balanced

[Desktop Action Desempenho]
Name=Modo Desempenho (Performance)
Exec=env QT_QPA_PLATFORM="wayland;xcb" python3 "{script_path}" --set-mode balanced-performance
"""
        try:
            with open(desktop_file, "w") as f:
                f.write(content)
            import subprocess
            subprocess.run(["update-desktop-database", dest_dir], capture_output=True)
            self._message("information",  "Menu Atualizado", "Atalho do DAMX NitroSense atualizado no menu de aplicativos com sucesso!")
        except Exception as e:
            self._message("warning",  "Erro", f"Falha ao criar atalho no menu: {e}")

    def closeEvent(self, event):
        keep_in_tray = (
            not self._force_quit
            and self.curve_manager.config.get("minimize_to_tray", True)
            and self.tray_icon is not None
            and QSystemTrayIcon.isSystemTrayAvailable()
        )
        if keep_in_tray:
            event.ignore()
            self.hide()
            if not self._tray_notified:
                self.tray_icon.showMessage(
                    "DAMX NitroSense",
                    "O gerenciador continua funcionando em segundo plano na bandeja do sistema.",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
                self._tray_notified = True
            return

        if self._prediction_test is not None:
            self._finish_prediction_test(completed=False)
        self.watcher.stop()
        self.curve_worker.stop()
        self.refresh_timer.stop()
        if hasattr(self, "language_timer"):
            self.language_timer.stop()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        if hasattr(self, "_ipc_server") and self._ipc_server is not None:
            self._ipc_server.close()
        super().closeEvent(event)


IPC_SERVER_NAME = f"damx-profile-manager-ipc-{os.getuid()}"
INSTANCE_LOCK_PATH = f"/tmp/damx-profile-manager-{os.getuid()}.lock"
_INSTANCE_LOCK_FD: Optional[int] = None


def _acquire_instance_lock() -> bool:
    """Acquire an exclusive non-blocking file lock to prevent multiple DAMX GUI instances."""
    global _INSTANCE_LOCK_FD
    if _INSTANCE_LOCK_FD is not None:
        return True
    try:
        fd = os.open(INSTANCE_LOCK_PATH, os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        _INSTANCE_LOCK_FD = fd
        return True
    except (BlockingIOError, OSError):
        try:
            os.close(fd)
        except Exception:
            pass
        return False


def _release_instance_lock():
    global _INSTANCE_LOCK_FD
    if _INSTANCE_LOCK_FD is not None:
        try:
            fcntl.flock(_INSTANCE_LOCK_FD, fcntl.LOCK_UN)
            os.close(_INSTANCE_LOCK_FD)
        except OSError:
            pass
        _INSTANCE_LOCK_FD = None


def _notify_existing_instance(minimized: bool, set_mode: Optional[str] = None) -> Optional[bool]:
    sock = QLocalSocket()
    sock.connectToServer(IPC_SERVER_NAME)
    if sock.waitForConnected(400):
        if set_mode:
            sock.write(f"SET_MODE:{set_mode}\n".encode("utf-8"))
            sock.waitForBytesWritten(400)
            if not sock.waitForReadyRead(2000):
                sock.disconnectFromServer()
                return False
            response = bytes(sock.readAll()).decode("utf-8", errors="replace").strip()
            sock.disconnectFromServer()
            return response.startswith("OK:")
        elif not minimized:
            sock.write(b"SHOW")
            sock.waitForBytesWritten(400)
        sock.disconnectFromServer()
        return True
    return None


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
    start_minimized = "--minimized" in sys.argv or "--background" in sys.argv

    set_mode: Optional[str] = None
    if "--set-mode" in sys.argv:
        idx = sys.argv.index("--set-mode")
        if idx + 1 < len(sys.argv):
            set_mode = sys.argv[idx + 1].strip().lower()
            start_minimized = True

    app = QApplication(sys.argv)
    app.setApplicationName("DAMX NitroSense")
    app.setDesktopFileName("damx-manager")

    existing_result = _notify_existing_instance(start_minimized, set_mode=set_mode)
    if existing_result is not None:
        logger.info(f"Single-instance IPC handled existing instance (set_mode={set_mode}, ok={existing_result})")
        if set_mode and existing_result:
            print(f"OK:{set_mode}")
        elif set_mode:
            print("Falha: a instância ativa não confirmou a troca de modo.", file=sys.stderr)
        sys.exit(0 if existing_result else 1)

    if not _acquire_instance_lock():
        # Another instance owns the lock (e.g. still starting up); retry IPC briefly and exit.
        for _ in range(5):
            time.sleep(0.2)
            retry_res = _notify_existing_instance(start_minimized, set_mode=set_mode)
            if retry_res is not None:
                logger.info(f"Single-instance lock busy; IPC retry succeeded (ok={retry_res})")
                sys.exit(0 if retry_res else 1)
        logger.warning("Duplicate DAMX instance blocked by single-instance file lock")
        sys.exit(0 if not set_mode else 1)

    logger.info(f"Starting DAMX-GUI PID={os.getpid()} minimized={start_minimized} set_mode={set_mode}")
    app.setQuitOnLastWindowClosed(False)

    window = MainWindow()
    if set_mode:
        if not window._on_tray_mode_selected(set_mode, set_mode.capitalize()):
            sys.exit(1)

    QLocalServer.removeServer(IPC_SERVER_NAME)
    ipc_server = QLocalServer(window)
    if ipc_server.listen(IPC_SERVER_NAME):
        def _on_new_connection():
            conn = ipc_server.nextPendingConnection()
            if conn:
                conn.waitForReadyRead(300)
                msg = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip()
                if msg.startswith("SET_MODE:"):
                    mode = msg.split(":", 1)[1].strip().lower()
                    succeeded = bool(mode) and window._on_tray_mode_selected(mode, mode.capitalize())
                    if succeeded:
                        conn.write(f"OK:{mode}\n".encode("utf-8"))
                    else:
                        conn.write("ERR:O modo foi recusado ou não pôde ser aplicado.\n".encode("utf-8"))
                    conn.waitForBytesWritten(300)
                elif msg == "SHOW" or not msg:
                    window._show_and_raise()
                conn.close()

        ipc_server.newConnection.connect(_on_new_connection)
    window._ipc_server = ipc_server

    if start_minimized and QSystemTrayIcon.isSystemTrayAvailable():
        window.hide()
    else:
        window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
