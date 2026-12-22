"""
write_test.py - staged test of Backend.write_mode(), run OUTSIDE the tray app.

Run from an ADMIN terminal in the project folder, with the tray app closed:
    uv run python write_test.py

Step 1 sends a no-op write (the exact bytes the firmware just reported), which
should change nothing. Step 2 switches to a mode you choose, checks it with a
read-back, and offers to switch back. If anything looks wrong, set the mode
in myHP (or restart the laptop) to get back to a normal state.
"""
import traceback

from hpmode.backend import Backend

ALLOWED = {0, 1, 2, 3, 4, 5}   # the mode numbers you have names for; nothing else can be sent


def fmt(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)


def ask(question: str, default_yes: bool = False) -> bool:
    answer = input(f"{question} [{'Y/n' if default_yes else 'y/N'}] ").strip().lower()
    return default_yes if not answer else answer == "y"


def main() -> None:
    backend = Backend(writeable_modes=ALLOWED)
    backend.open()
    try:
        original = backend.read_state()
        print(f"Current state: {fmt(original)}   (mode = {original[0]})")

        print("\nSTEP 1 - no-op write: sends the same 4 bytes back; nothing should change.")
        if not ask("Run step 1?"):
            return
        backend.write_mode(original[0], force=True)
        after = backend.read_state()
        print(f"After step 1:  {fmt(after)}  ->",
              "unchanged, as expected" if after == original else "CHANGED (unexpected!)")

        print("\nSTEP 2 - switch to another mode (only the mode byte changes, then it is verified).")
        raw = input("Mode number to switch to (blank to stop): ").strip()
        if not raw:
            return
        backend.write_mode(int(raw))
        now = backend.read_state()
        print(f"After step 2:  {fmt(now)}   (mode = {now[0]})")
        print("Now look at myHP: does it show the matching mode?")

        if ask(f"Switch back to the original mode ({original[0]})?", default_yes=True):
            backend.write_mode(original[0])
            print(f"Restored: {fmt(backend.read_state())}")
    except Exception as exc:
        print(f"\nStopped: {type(exc).__name__}: {exc}")
        traceback.print_exc()   # shows WHICH line in backend.py failed
    finally:
        backend.close()


if __name__ == "__main__":
    main()