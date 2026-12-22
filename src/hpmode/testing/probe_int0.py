"""
probe_int0.py - READ-ONLY probe. Sends the READ command (never write) through two
different WMI methods to see whether hpqBIOSInt0 works at all on this laptop.

Run from an ADMIN terminal, same way as write_test.py, with the tray app closed:
    python probe_int0.py
"""
import traceback

from hpmode.backend import CMD_READ, RETURN_CODES, Backend


def main() -> None:
    backend = Backend()
    backend.open()
    try:
        for method in ("hpqBIOSInt4", "hpqBIOSInt0"):
            for size in (0, 1, 4, 128):
                try:
                    r = backend._call(method, CMD_READ, b"", size)
                    print(
                        f"{method} size={size}: code {r.code} "
                        f"({RETURN_CODES.get(r.code, 'unknown')}), "
                        f"data = {r.data.hex(' ') or '(none)'}"
                    )
                except Exception as exc:
                    print(f"{method} size={size}: FAILED {type(exc).__name__}: {exc}")
                    traceback.print_exc()
    finally:
        backend.close()


if __name__ == "__main__":
    main()