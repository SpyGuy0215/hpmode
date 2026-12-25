from dataclasses import dataclass

@dataclass(frozen=True)
class Mode:    
    name: str
    short: str
    color: str

MODES = {
    0: Mode(name="Performance", short="P", color="#FF0000"),
    1: Mode(name="Balanced", short="B", color="#00FF00"),
    2: Mode(name="Cool", short="C", color="#0000FF"),
    3: Mode(name="Quiet", short="Q", color="#FFFF00"),
    4: Mode(name="Power Saver", short="PS", color="#00FFFF"),
    5: Mode(name="Smart Sense", short="S", color="#FF00FF"),
}
UNKNOWN = Mode(name="Unknown", short="?", color="#808080")
UNAVAILABLE = Mode(name="Unavailable", short="X", color="#808080")

def describe(value) -> Mode:
    if value is None:
        return UNAVAILABLE
    return MODES.get(value, UNKNOWN)