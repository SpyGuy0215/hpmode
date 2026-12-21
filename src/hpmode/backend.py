from typing import Protocol

class BackendProtocol(Protocol):
    def open(self) -> None: ...
    def close(self) -> None: ...
    def read_mode(self) -> int | None: ...

class Backend:
    def open(self) -> None:
        pass
    def close(self) -> None:
        pass
    def read_mode(self) -> int | None:
        """Return the current mode number, or None if the read failed."""
        pass