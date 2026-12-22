from typing import Self

from hpmode import startup


class FakeRegistry:
    HKEY_CURRENT_USER = object()
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self) -> None:
        self.values: dict[str, tuple[str, int, str]] = {}

    def OpenKey(self, *_args: object) -> "FakeRegistry":
        return self

    def CreateKeyEx(self, *_args: object) -> "FakeRegistry":
        return self

    def SetValueEx(
        self, _key: object, name: str, _reserved: int, kind: int, value: str
    ) -> None:
        self.values[name] = (name, kind, value)

    def QueryValueEx(self, _key: object, name: str) -> tuple[str, int]:
        if name not in self.values:
            raise FileNotFoundError(name)
        _, kind, value = self.values[name]
        return value, kind

    def DeleteValue(self, _key: object, name: str) -> None:
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        pass


def test_startup_setting_can_be_enabled_and_disabled(monkeypatch) -> None:
    registry = FakeRegistry()
    monkeypatch.setattr(startup, "winreg", registry)

    assert startup.is_startup_enabled() is False

    startup.set_startup_enabled(True)

    assert startup.is_startup_enabled() is True
    assert registry.values[startup.VALUE_NAME] == (
        startup.VALUE_NAME,
        registry.REG_SZ,
        startup.startup_command(),
    )

    startup.set_startup_enabled(False)

    assert startup.is_startup_enabled() is False


def test_frozen_startup_command_launches_the_application_executable(monkeypatch) -> None:
    executable = r"C:\Program Files\HP Mode\hpmode.exe"
    monkeypatch.setattr(startup.sys, "frozen", True, raising=False)
    monkeypatch.setattr(startup.sys, "executable", executable)

    assert startup.startup_command() == f'"{executable}"'
