from typing import Protocol
import argparse
import ctypes
import subprocess
import sys
import time
from dataclasses import dataclass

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

def _is_access_denied(exc: Exception) -> bool:
    """True if a pwin32COM error is WMI Access Denied"""
    info = getattr(exc, "excepinfo", None)
    return bool(info) and len(info) > 5 and info[5] == WBEM_E_ACCESS_DENIED

class Backend:
    """Backend for reading the current thermal profile from the BIOS via WMI."""
    
    def __init__(self, variant_arrays: bool = False) -> None:
        # If sending byte arraysd fails with a 'type mismatch' error, construct
        # backend (variant_arrays=True) to send arrays of integers instead of bytes.
        self._variant_arrays = variant_arrays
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
    
    def _set_bytes(self, obj, name: str, values) -> None:
        """Set a byte-array property (Sign, hpqBData) on a WMI object."""
        prop = obj.Properties_(name)
        if self._variant_arrays:
            import pythoncom
            from win32com.client import VARIANT
            
            prop.Value = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_UI1, bytes(values))
        else:
            prop.Value = bytes(values)
        
    def _read_raw(self, size: int) -> Reading:
        """Make one call to the BIOS and return the raw answer
        
        Call shape: OutData = hpqBIOSInt4(InData)
        'Int4' means answer is a 4-byte block
        """
        # Get method's parameter bag and fill InData
        method = self._svc.Get("hpqBIntM").Methods_("hpqBIOSInt4")
        params = method.InParameters.SpawnInstance_()
        
        # InData is an object (class hpqBDataIn), request packet
        packet = self._svc.Get("hpqBDataIn").SpawnInstance_()
        self._set_bytes(packet, "Sign", SIGNATURE)
        packet.Properties_("Command").Value = CMD_READ
        packet.Properties_("CommandType").Value = CMD_TYPE_THERMAL
        packet.Properties_("Size").Value = size
        self._set_bytes(packet, "hpqBData", [0] * 128)  # 128 zero bytes of payload
        params.Properties_("InData").Value = packet
        
        # Call method ib hpqBIntM instance, BIOS fills in OutData
        result = self._inst.ExecMethod_("hpqBIOSInt4", params)
        
        
        # Unpack answer (status code, data bytes)
        out = result.Properties_("OutData").Value
        code = int(out.properties_("rwReturnCode").Value)
        data = bytes(out.properties_("Data").Value or ())
        return Reading(code, data)
        
        
    def read_mode(self) -> int | None:
        """Return the current mode number, or None if the read failed."""
        if self._inst is None:
            self._connect()
        
        try:
            last_problem = "no attempt made"
            for size in (0, 4):
                reading = self._read_raw(size)
                if reading.code == 0 and reading.data:
                    return reading.data[0]
                last_problem = (
                    f"return code {reading.code} ({RETURN_CODES.get(reading.code, 'unknown')}), "
                    f"{len(reading.data)} data bytes, input size {size}"
                )
            raise RuntimeError(f"BIOS refused read: {last_problem}")
        except Exception:
            self._svc = None
            self._inst = None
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