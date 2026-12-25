import subprocess
from ctypes import Structure, byref, wintypes
from ctypes import windll

from PySide6.QtCore import QObject, QPoint, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from hpmode.backend import BackendProtocol
from hpmode.mode import MODES, UNKNOWN, Mode, describe
from hpmode.startup import is_startup_enabled, set_startup_enabled
import winreg

MYHP_APP_ID: str | None = None
_UNSET = object()
REG_KEY = r"Software\hpmode"


class SYSTEM_POWER_STATUS(Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def read_ac_power() -> bool | None:
    status = SYSTEM_POWER_STATUS()
    if not windll.kernel32.GetSystemPowerStatus(byref(status)):
        return None
    if status.ACLineStatus == 0:
        return False
    if status.ACLineStatus == 1:
        return True
    return None


def make_icon(mode: Mode) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    foreground = QColor("#f3f3f3")
    p.setPen(
        QPen(
            foreground,
            4,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.setBrush(Qt.BrushStyle.NoBrush)

    if mode.name == "Performance":
        p.drawArc(12, 12, 40, 40, 30 * 16, 120 * 16)
        p.drawLine(32, 34, 45, 21)
        p.setBrush(foreground)
        p.drawEllipse(29, 31, 6, 6)
    elif mode.name == "Balanced":
        p.drawLine(32, 13, 32, 48)
        p.drawLine(17, 20, 47, 20)
        p.drawLine(21, 20, 16, 37)
        p.drawLine(43, 20, 48, 37)
        p.drawLine(11, 37, 21, 37)
        p.drawLine(43, 37, 53, 37)
        p.drawLine(23, 51, 41, 51)
        p.drawLine(27, 47, 37, 47)
    elif mode.name == "Cool":
        p.drawLine(32, 13, 32, 51)
        p.drawLine(15, 22, 49, 42)
        p.drawLine(15, 42, 49, 22)
        for x, y, branches in (
            (32, 20, ((26, 14), (38, 14))),
            (32, 44, ((26, 50), (38, 50))),
            (22, 26, ((14, 26), (17, 19))),
            (42, 38, ((47, 45), (50, 38))),
            (22, 38, ((14, 38), (17, 45))),
            (42, 26, ((47, 19), (50, 26))),
        ):
            for branch_x, branch_y in branches:
                p.drawLine(x, y, branch_x, branch_y)
    elif mode.name == "Quiet":
        moon = QPainterPath()
        moon.moveTo(45, 15)
        moon.cubicTo(37, 18, 32, 25, 32, 33)
        moon.cubicTo(32, 41, 38, 47, 46, 48)
        moon.cubicTo(35, 54, 20, 49, 15, 39)
        moon.cubicTo(8, 26, 18, 13, 31, 12)
        moon.cubicTo(37, 11, 42, 12, 45, 15)
        p.drawPath(moon)
    elif mode.name == "Power Saver":
        p.drawRoundedRect(12, 19, 37, 27, 4, 4)
        p.drawRect(49, 27, 4, 11)
        bolt = QPainterPath()
        bolt.moveTo(35, 21)
        bolt.lineTo(25, 34)
        bolt.lineTo(33, 34)
        bolt.lineTo(29, 44)
        bolt.lineTo(41, 29)
        bolt.lineTo(33, 29)
        bolt.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(foreground)
        p.drawPath(bolt)
    elif mode.name == "Smart Sense":
        brain = QPainterPath()
        brain.moveTo(32, 13)
        brain.cubicTo(28, 9, 23, 11, 21, 15)
        brain.cubicTo(15, 13, 12, 18, 14, 23)
        brain.cubicTo(9, 26, 11, 33, 15, 35)
        brain.cubicTo(10, 40, 14, 46, 20, 46)
        brain.cubicTo(21, 52, 28, 53, 32, 48)
        brain.cubicTo(36, 53, 43, 52, 44, 46)
        brain.cubicTo(50, 46, 54, 40, 49, 35)
        brain.cubicTo(53, 32, 54, 26, 50, 23)
        brain.cubicTo(52, 17, 47, 13, 43, 15)
        brain.cubicTo(40, 10, 35, 10, 32, 13)
        p.drawPath(brain)
        p.drawLine(32, 14, 32, 48)
        left_fold = QPainterPath()
        left_fold.moveTo(21, 17)
        left_fold.cubicTo(27, 18, 25, 23, 22, 26)
        left_fold.cubicTo(18, 27, 17, 30, 20, 33)
        left_fold.cubicTo(24, 34, 24, 38, 21, 42)
        p.drawPath(left_fold)
        right_fold = QPainterPath()
        right_fold.moveTo(43, 17)
        right_fold.cubicTo(37, 18, 39, 23, 42, 26)
        right_fold.cubicTo(46, 27, 47, 30, 44, 33)
        right_fold.cubicTo(40, 34, 40, 38, 43, 42)
        p.drawPath(right_fold)
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(foreground)
        if mode.name == "Unavailable":
            p.drawRoundedRect(17, 29, 30, 6, 3, 3)
        else:
            p.setPen(
                QPen(foreground, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            font = QFont(p.font())
            font.setPixelSize(42)
            font.setBold(True)
            p.setFont(font)
            p.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "?")

    p.end()
    return QIcon(pixmap)


class Poller(QObject):
    result = Signal(object)
    battery_result = Signal(object)
    write_result = Signal(object)

    def __init__(self, backend: BackendProtocol, interval_ms: int) -> None:
        super().__init__()
        self._backend = backend
        self._interval_ms = interval_ms
        self._opened = False

    @Slot()
    def begin(self) -> None:
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(self._interval_ms)
        self._poll()  # initial poll

    @Slot()
    def _poll(self) -> None:
        try:
            if not self._opened:
                self._backend.open()
                self._opened = True
            value = self._backend.read_mode()
            ac_power = read_ac_power()
        except Exception as e:  # noqa: BLE001 - backend/COM errors vary by device and driver
            print(f"Error reading mode: {e}")
            self.result.emit((None, str(e)))
            return
        self.result.emit((value, None))
        self.battery_result.emit(ac_power)

    @Slot(int)
    def write_mode(self, value: int) -> None:
        try:
            if not self._opened:
                self._backend.open()
                self._opened = True
            self._backend.write_mode(value)
        except Exception as e:  # noqa: BLE001 - backend/COM errors vary by device and driver
            self._poll()
            self.write_result.emit((value, str(e)))
            return
        self._poll()
        self.write_result.emit((value, None))

    @Slot()
    def close(self) -> None:
        if hasattr(self, "_timer"):
            self._timer.stop()
        self._backend.close()
        self._opened = False


class TrayController(QObject):
    write_requested = Signal(int)

    def __init__(self, backend: BackendProtocol, interval_ms: int = 5000) -> None:
        super().__init__()
        if not QSystemTrayIcon.isSystemTrayAvailable():
            raise RuntimeError("System tray is not available on this device.")
        self.backend = backend
        self.interval_ms = interval_ms
        self._current: object = _UNSET
        self._battery_ac_power: bool | None = None
        MYHP_APP_ID = self.backend.find_hp_app_id()
        print(MYHP_APP_ID)

        # Tray icon and right click menu
        self._tray = QSystemTrayIcon()
        self._menu = QMenu()
        self._mode_actions: dict[int, QAction] = {}
        self._mode_group = QActionGroup(self._menu)
        self._mode_group.setExclusionPolicy(
            QActionGroup.ExclusionPolicy.ExclusiveOptional
        )
        for value, mode in MODES.items():
            action = self._menu.addAction(mode.name)
            action.setCheckable(True)
            self._mode_group.addAction(action)
            self._mode_actions[value] = action
            action.triggered.connect(
                lambda _checked=False, mode_value=value: self._request_mode(mode_value)
            )
        self._menu.addSeparator()
        self._status_action = self._menu.addAction("Reading...")
        self._status_action.setEnabled(False)
        self._menu.addSeparator()
        open_action = self._menu.addAction("Open HP App")
        open_action.setEnabled(MYHP_APP_ID is not None)
        open_action.triggered.connect(lambda: self.open_myhp())
        self._menu.addSeparator()
        self._startup_action = self._menu.addAction("Open on system start")
        self._startup_action.setCheckable(True)
        try:
            self._startup_action.setChecked(is_startup_enabled())
        except OSError as exc:
            self._startup_action.setEnabled(False)
            self._startup_action.setToolTip(f"Could not read startup setting: {exc}")
            print(f"Could not read startup setting: {exc}")
        self._startup_action.toggled.connect(self._set_startup_enabled)

        # Power options menu
        self._power_menu = self._menu.addMenu("Power options")
        self._power_switch_enabled_action = self._power_menu.addAction(
            "Battery switching"
        )
        self._power_switch_enabled_action.setCheckable(True)
        self._power_switch_enabled_action.toggled.connect(self._set_battery_switching)
        power_switching_enabled = bool(
            self._load_setting("battery_switching", default=False)
        )
        self._power_menu.addSeparator()
        self._battery_power_menu = self._power_menu.addMenu("On Battery")
        self._battery_power_menu.setEnabled(power_switching_enabled)
        self._battery_power_menu_action_group = QActionGroup(self._battery_power_menu)
        self._battery_power_menu_action_group.setExclusionPolicy(
            QActionGroup.ExclusionPolicy.ExclusiveOptional
        )
        battery_mode = self._load_setting("battery_power_mode", default="")
        for _value, mode in MODES.items():
            action = self._battery_power_menu.addAction(mode.name)
            action.setCheckable(True)
            action.setChecked(mode.name == battery_mode)
            self._battery_power_menu_action_group.addAction(action)
            action.toggled.connect(
                lambda checked=False, mode_name=mode.name: (
                    self._set_battery_switching_state("Battery", mode_name)
                    if checked
                    else None
                )
            )
        self._plugged_in_power_menu = self._power_menu.addMenu("Plugged In")
        self._plugged_in_power_menu.setEnabled(power_switching_enabled)
        self._plugged_in_power_menu_action_group = QActionGroup(
            self._plugged_in_power_menu
        )
        self._plugged_in_power_menu_action_group.setExclusionPolicy(
            QActionGroup.ExclusionPolicy.ExclusiveOptional
        )
        plugged_in_mode = self._load_setting("plugged_in_power_mode", default="")
        for _value, mode in MODES.items():
            action = self._plugged_in_power_menu.addAction(mode.name)
            action.setCheckable(True)
            action.setChecked(mode.name == plugged_in_mode)
            self._plugged_in_power_menu_action_group.addAction(action)
            action.toggled.connect(
                lambda checked=False, mode_name=mode.name: (
                    self._set_battery_switching_state("Charging", mode_name)
                    if checked
                    else None
                )
            )
        self._power_switch_enabled_action.setChecked(power_switching_enabled)

        # Exit button
        self._menu.addSeparator()
        self._menu.addAction("Exit").triggered.connect(lambda: QApplication.quit())
        self._tray.setContextMenu(self._menu)
        self._tray.setToolTip("HP Mode")
        self._tray.activated.connect(self._on_activated)

        self._on_result((None, None))
        self._tray.show()

        # Polling thread
        self._thread = QThread()
        self._poller = Poller(self.backend, self.interval_ms)
        self._poller.moveToThread(self._thread)
        self._thread.started.connect(self._poller.begin)
        self._poller.result.connect(self._on_result)  # main thread delivery
        self._poller.battery_result.connect(self._on_battery_result)
        self.write_requested.connect(self._poller.write_mode)
        self._poller.write_result.connect(self._on_write_result)
        self._thread.finished.connect(self._poller.close)

        self._thread.start()

    @Slot(object)
    def _on_result(self, result: tuple[int | None, str | None]) -> None:
        value, error = result
        state = (value, error)
        if state == self._current:
            # No need to redraw
            return
        self._current = state
        mode = describe(value) if isinstance(value, int) else describe(None)
        mode_name = (
            f"{mode.name} ({value})"
            if mode is UNKNOWN and isinstance(value, int)
            else mode.name
        )
        print(f"Current mode: {mode_name}")
        self._status_action.setText(
            f"{mode_name}: {error}" if error else f"Current mode: {mode_name}"
        )
        self._tray.setIcon(make_icon(mode))
        self._tray.setToolTip(
            f"HP Mode: {mode_name}" if not error else f"HP Mode: unavailable ({error})"
        )
        current_value = value if isinstance(value, int) and value in MODES else None
        for mode_value, action in self._mode_actions.items():
            action.setChecked(mode_value == current_value)

    @Slot(object)
    def _on_battery_result(self, ac_power: bool | None) -> None:
        if ac_power is None:
            return
        if not bool(self._load_setting("battery_switching", default=False)):
            self._battery_ac_power = ac_power
            return
        if ac_power == self._battery_ac_power:
            return

        self._battery_ac_power = ac_power
        setting_name = "plugged_in_power_mode" if ac_power else "battery_power_mode"
        mode_name = self._load_setting(setting_name, default="")
        mode_value = next(
            (value for value, mode in MODES.items() if mode.name == mode_name),
            None,
        )
        if mode_value is not None:
            self._request_mode(mode_value)

    def _request_mode(self, value: int) -> None:
        self._status_action.setText(f"Setting mode: {MODES[value].name}...")
        self.write_requested.emit(value)

    def _set_startup_enabled(self, enabled: bool) -> None:
        try:
            set_startup_enabled(enabled)
        except OSError as exc:
            self._startup_action.setChecked(not enabled)
            self._status_action.setText(f"Could not update startup setting: {exc}")
            print(f"Could not update startup setting: {exc}")
        else:
            state = "enabled" if enabled else "disabled"
            self._status_action.setText(f"Open on system start {state}")

    def _save_setting(self, name: str, value: int | bool | str) -> None:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, REG_KEY, reserved=0, access=winreg.KEY_WRITE
        ) as key:
            if isinstance(value, bool):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
            elif isinstance(value, int):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            elif isinstance(value, str):
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            else:
                raise TypeError(
                    f"Value {value} is not a supported registry entry type."
                )

    def _load_setting(self, name: str, default=None):
        try:
            with winreg.OpenKeyEx(
                winreg.HKEY_CURRENT_USER, REG_KEY, reserved=0, access=winreg.KEY_READ
            ) as key:
                value, reg_type = winreg.QueryValueEx(key, name)
        except FileNotFoundError:
            return default
        except OSError as exc:
            print(f"Could not read setting {name}: {exc}")
            return default

        if reg_type == winreg.REG_DWORD and isinstance(default, bool):
            return bool(value)
        return value

    def _set_battery_switching(self, enabled: bool) -> None:
        """Sets the state of the battery switching setting (true, false)"""
        try:
            self._save_setting("battery_switching", enabled)
        except OSError as exc:
            self._power_switch_enabled_action.setChecked(not enabled)
            self._status_action.setText(f"Could not update battery switching: {exc}")
            print(f"Could not update battery switching: {exc}")
            return

        self._battery_power_menu.setEnabled(enabled)
        self._plugged_in_power_menu.setEnabled(enabled)
        self._status_action.setText(
            f"Battery switching {'enabled' if enabled else 'disabled'}"
        )
        if enabled:
            ac_power = read_ac_power()
            if ac_power is not None:
                self._battery_ac_power = None
                self._on_battery_result(ac_power)

    def _set_battery_switching_state(self, key: str, mode: str) -> None:
        """Sets the power mode for the different charging states

        key:    Battery or Charging
        mode:   HP Power Mode
        """
        if not any(u.name == mode for u in MODES.values()):
            raise ValueError(f"{mode} is not a valid mode ({MODES.values()})")
        setting_name = {
            "Battery": "battery_power_mode",
            "Charging": "plugged_in_power_mode",
        }.get(key)
        if setting_name is None:
            raise ValueError(f"{key} is not a valid power state")
        try:
            self._save_setting(setting_name, mode)
        except OSError as exc:
            self._status_action.setText(
                f"Could not save {key.lower()} power mode: {exc}"
            )
            print(f"Could not save {key.lower()} power mode: {exc}")
            return
        self._status_action.setText(f"{key} mode set to {mode}")

    @Slot(object)
    def _on_write_result(self, result: tuple[int, str | None]) -> None:
        value, error = result
        mode = MODES[value]
        self._restore_current_mode()
        if error:
            print(f"Error setting mode to {mode.name}: {error}")
            self._status_action.setText(f"Could not set {mode.name}: {error}")
        else:
            self._status_action.setText(f"Switched to {mode.name}")

    def _restore_current_mode(self) -> None:
        current_value = (
            self._current[0]
            if isinstance(self._current, tuple)
            and isinstance(self._current[0], int)
            and self._current[0] in MODES
            else None
        )
        for mode_value, action in self._mode_actions.items():
            action.setChecked(mode_value == current_value)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:  # this is a left click
            if self._menu.isVisible():
                self._menu.hide()
                return
            self._menu.ensurePolished()
            menu_size = self._menu.sizeHint()
            tray_geometry = self._tray.geometry()
            if tray_geometry.isNull():
                anchor = QCursor.pos()
                x = anchor.x() - menu_size.width() // 2
                y = anchor.y() - menu_size.height()
            else:
                x = tray_geometry.center().x() - menu_size.width() // 2
                y = tray_geometry.top() - menu_size.height()
                anchor = tray_geometry.center()

            screen = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                x = max(area.left(), min(x, area.right() - menu_size.width() + 1))
                y = max(area.top(), y)
            self._menu.popup(QPoint(x, y))

    def open_myhp(self) -> None:
        if MYHP_APP_ID is None:
            return
        try:
            subprocess.Popen(["start", "shell:AppsFolder\\" + MYHP_APP_ID], shell=True)
        except Exception as e:
            print(f"Failed to open HP App: {e}")

    def shutdown(self) -> None:
        self._thread.quit()
        self._thread.wait(3000)
        self._tray.hide()
