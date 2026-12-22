from typing import Iterable, Protocol
import os
import winreg
import time
from dataclasses import dataclass
from pathlib import Path

SIGNATURE = (0x53, 0x45, 0x43, 0x55)    # Signature for the command packet
CMD_READ = 1
CMD_WRITE = 2
CMD_TYPE_THERMAL = 0x4C     # Queries thermal profile
RETURN_CODES = {
    0: "OK",
    2: "Wrong Signature", 
    3: "Unknown Command", 
    4: "Unknown Command Type", 
    5: "Invalid Parameters"
}
# Error code given by WMI when a non-admin process asks for protected data
WBEM_E_ACCESS_DENIED = -2147217405

@dataclass
class Reading:
    """Raw answer from the BIOS: status code + data bytes."""
    code: int       # See RETURN_CODES
    data: bytes     # First byte is the mode

class BackendProtocol(Protocol):
    def open(self) -> None: ...
    def close(self) -> None: ...
    def read_mode(self) -> int | None: ...
    def write_mode(self, value: int, *, force: bool = False) -> None: ...
    def find_hp_app_id(self) -> Path | None: ...

def _is_access_denied(exc: Exception) -> bool:
    """True if a pywin32 COM error is WMI Access Denied"""
    info = getattr(exc, "excepinfo", None)
    return bool(info) and len(info) > 5 and info[5] == WBEM_E_ACCESS_DENIED

class Backend:
    """Backend for reading the current thermal profile from the BIOS via WMI."""
    
    def __init__(self, variant_arrays: bool = False, 
                 writeable_modes: Iterable[int] = (),
                 verify_timeout: float = 1.5) -> None:
        # If sending byte arraysd fails with a 'type mismatch' error, construct
        # backend (variant_arrays=True) to send arrays of integers instead of bytes.
        self._variant_arrays = variant_arrays
        # The only mode numbers that write_mode() will ever send. Empty (default)
        # means that backend is read-only. Pass numbers from mode table
        self._writeable_modes = set(writeable_modes)
        # After a write, how long to wait for firmware to report new mode
        self._verify_timeout = verify_timeout
        self._com_ready = False     # Flag to indicate COM initialization
        self._svc = None            # connection to root\wmi namespace
        self._inst = None           # hpqBIntM object instance

    def open(self) -> None:
        """Opens the connection to the low-level WMI interface."""
        import pythoncom
        
        pythoncom.CoInitialize()
        self._com_ready = True
        try:
            self._connect()
        except Exception:
            self.close()
            raise
    
    def _connect(self) -> None:
        """Connects to root\\wmi and finds object that exposes BIOS methods."""
        import win32com.client
        
        locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
        svc = locator.ConnectServer(".", "root\\wmi")
        try:
            instances = list(svc.Execquery("SELECT * FROM hpqBIntM"))
        except Exception as exc:
            if _is_access_denied(exc):
                raise PermissionError("Access denied to WMI. Try running as Administrator.") from exc
            raise
        if not instances:
            raise RuntimeError("hpqBIntM WMI class not found. Is this an HP laptop?")
        self._svc = svc
        self._inst = instances[0]   # normally, there is only one
        
    def close(self) -> None:
        """Closes the connection to the low-level WMI interface."""
        self._svc = None
        self._inst = None
        if self._com_ready:
            import pythoncom
            
            pythoncom.CoUninitialize()
            self._com_ready = False
    
    def _drop_connection(self) -> None:
        """Forget WMI objects so that next call reconnects. Facilitates recovery after sleep/resume cycle."""
        self._svc = None
        self._inst = None
    
    def find_hp_app_id(self) -> Path | None:
        """Finds and returns Windows ID of the HP app on device"""
        candidate_paths: list[Path] = []
        
        program_files = [
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", "")
        ]
        relative_exes = [
            r"HP\HP Command Ecenter\HPCommandCenter.exe",
            r"HP\OMEN Gaming Hub\OmenCommandCenterBackground.exe",
            r"Packages\AD2F1837.HPJumpStarts_v10x8vjag6ke6\LocalState\..."
        ]
        
        for base in program_files:
            if not base:
                continue
            for rel in relative_exes[:3]:
                candidate_paths.append(Path(base) / rel)
        
        reg_roots = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths")
        ]
        app_names = (
            "HPCommandCenter.exe", 
            "OmenCommandCenter.exe", 
        )
        
        for root, base_key in reg_roots:
            for exe_name in app_names:
                try:
                    with winreg.OpenKey(root, f"{base_key}\\{exe_name}") as key:
                        val, _ = winreg.QueryValueEx(key, None)
                        if val:
                            candidate_paths.append(Path(val.strip('"')))
                except OSError:
                    continue
        
        for path in candidate_paths:
            if path.is_file():
                return path
            
        windows_apps = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "WindowsApps"
        package_prefixes = (
            "AD2F1837.HPCommandCenter",
            "AD2F1837.OMENCommandCenter",
        )
        try:
            if windows_apps.exists():
                for pkg_dir in windows_apps.iterdir():
                    if not pkg_dir.is_dir() or not pkg_dir.name.startswith(package_prefixes):
                        continue
                    for exe in pkg_dir.glob("*.exe"):
                        name_lower = exe.name.lower()
                        if any(k in name_lower for k in ("commandcenter", "omen", "hpapp", "support")):
                            return exe
        except PermissionError:
            pass
            
        return None
    
    def _set_bytes(self, obj, name: str, values) -> None:
        """Set a byte-array property (Sign, hpqBData) on a WMI object."""
        prop = obj.Properties_(name)
        if self._variant_arrays:
            import pythoncom
            from win32com.client import VARIANT
            
            prop.Value = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_UI1, bytes(values))
        else:
            prop.Value = bytes(values)
        
    def _call(self, method: str, command: int, payload: bytes, size: int) -> Reading:
        """Make one call to the BIOS and return the raw answer
        
        method      which WMI method to use. Number in the name is how many bytes of 
                    data the BIOS sends back: 'hpqBIOSInt4' returns 4 bytes (reads), 
                    'hpqBIOSInt0' = none writes only status codes
        command     CMD_READ or CMD_WRITE
        payload     sent data (padded with zeroes to the 128 bytes of a full packet)
        size        how many of the bytes are information (not padding)
        """
        
        if self._svc is None:
            raise Exception("SVC not defined")
        if self._inst is None:
            raise Exception("Instance not defined")
        
        # Get method's parameter bag and fill InData
        met = self._svc.Get("hpqBIntM").Methods_(method)
        params = met.InParameters.SpawnInstance_()
        
        # InData is an object (class hpqBDataIn), request packet
        packet = self._svc.Get("hpqBDataIn").SpawnInstance_()
        self._set_bytes(packet, "Sign", SIGNATURE)
        packet.Properties_("Command").Value = command
        packet.Properties_("CommandType").Value = CMD_TYPE_THERMAL
        packet.Properties_("Size").Value = size
        self._set_bytes(packet, "hpqBData", payload.ljust(128, b"\x00"))  # 128 zero bytes of payload
        params.Properties_("InData").Value = packet
        
        # Call method ib hpqBIntM instance, BIOS fills in OutData
        result = self._inst.ExecMethod_(method, params)
        
        
        # Unpack answer (status code, data bytes)
        out = result.Properties_("OutData").Value
        code = int(out.Properties_("rwReturnCode").Value)
        try:
            data = bytes(out.Properties_("Data").Value or ())
        except Exception:
            data = b""      # hpqBIOSInt0's answer has no Data property
        return Reading(code, data)
        
        
    def read_state(self) -> bytes:
        """Return the 4-byte answer (mode byte + other 3 bytes)
        
        Full 4 bytes are required by the write path, which must send back those 3 bytes
        unchanged. Raises if BIOS refuses. Does not amend connection on failure. 
        """
        if self._inst is None:
            self._connect()
        
        try:
            last_problem = "no attempt made"
            for size in (0, 4):
                reading = self._call("hpqBIOSInt4", CMD_READ, b"", size)
                if reading.code == 0 and len(reading.data) >= 4:
                    return reading.data[:4]
                last_problem = (
                    f"return code {reading.code} ({RETURN_CODES.get(reading.code, 'unknown')}), "
                    f"{len(reading.data)} data bytes, input size {size}"
                )
            raise RuntimeError(f"BIOS refused read: {last_problem}")
        except Exception:
            self._drop_connection()
            raise 
    
    def read_mode(self) -> int | None:
        """Return the current mode number. Raises if read fails."""
        try:
            return self.read_state()[0]
        except Exception:
            self._drop_connection()
            raise
    
    def write_mode(self, value: int, *, force: bool = False) -> None:
        """Ask firmware to switch to mode `value`, then check for succesful completion.
        """
        if value not in self._writeable_modes:
            raise PermissionError(
                f"Mode {value} is not enabled for writing "
                f"(writeable modes: {sorted(self._writeable_modes) or 'none - backend is read only'})"
            )
        try:
            before = self.read_state()
            if before[0] == value and not force:
                return  # don't force change for same value

            payload = bytes([value]) + before[1:]   # change only byte 0
            reading = self._call("hpqBIOSInt0", CMD_WRITE, payload, 128)
            if reading.code != 0:
                raise RuntimeError(
                    f"BIOS refused the write: return code {reading.code} "
                    f"({RETURN_CODES.get(reading.code, 'unknown')})"
                )

            deadline = time.monotonic() + self._verify_timeout
            while True:
                after = self.read_state()
                if after[0] == value:
                    return
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.25)
            
            self._call("hpqBIOSInt0", CMD_WRITE, before, 128)
            raise RuntimeError(f"Write was accepted but mode is still {after[0]} "
                               f"Restored the original {before[0]}"
                               )
        except Exception:
            self._drop_connection()
            raise
        
        
class FakeBackend:
    """Fake backend for testing, returns a rotating mode number."""
    
    def __init__(self) -> None:
        self._sequence = [1, 0, 2, 3, 4, 5]
        self._i = -1
    
    def open(self) -> None:
        pass
    
    def close(self) -> None:
        pass
    
    def read_mode(self) -> int | None:
        self._i = (self._i + 1) % len(self._sequence)
        return self._sequence[self._i]