"""DAX3 frequency bands, Intelligent EQ curves, and default profile state."""

import json
import os

STATE_DIR = os.path.expanduser("~/.config/dolby-atmos-dax3")
STATE_FILE = os.path.join(STATE_DIR, "state.json")

BAND_FREQS = [
    47, 141, 234, 328, 469, 656, 844, 1031, 1313, 1688,
    2250, 3000, 3750, 4688, 5813, 7125, 9000, 11250, 13875, 19688,
]

BAND_GROUPS = [
    ("Sub-Bass", 0, 2),
    ("Bass", 2, 5),
    ("Mids / Vocals", 5, 12),
    ("Presence", 12, 16),
    ("Treble / Air", 16, 20),
]


def freq_label(hz: int) -> str:
    return f"{hz / 1000:.1f}k" if hz >= 1000 else str(hz)


# DAX3 Intelligent EQ curves (from dax-default.xml, scaled from Q4 1/16 dB)
IEQ_PRESETS = {
    "off": [0.0] * 20,
    "detailed": [-26.1875, -6.375, 4.9375, 7.125, 7.0625, 10.0, 10.25, 6.375, 4.1875, 4.5625, 5.9375, 7.125, 4.0, 4.1875, 2.4375, -4.125, -2.125, -6.5, -14.75, -25.6875],
    "balanced": [9.8125, 10.4375, 13.625, 13.625, 12.6875, 11.75, 12.0, 12.0, 12.8125, 13.3125, 13.625, 13.0625, 12.0625, 9.9375, 8.375, 6.0625, 4.4375, 1.375, -5.625, -17.6875],
    "warm": [4.1875, 6.1875, 10.6875, 10.1875, 10.5, 12.4375, 11.8125, 14.25, 13.125, 13.3125, 12.1875, 11.4375, 10.3125, 8.5, 6.25, 3.6875, 2.125, 0.4375, -3.375, -14.6875],
}

DEFAULT_STATE = {
    "enabled": True,
    "active_profile": "dynamic",
    "profiles": {
        "dynamic": {
            "label": "Dynamic",
            "ieq": "balanced",
            "ieq_weight": 0.375,
            "virtualizer": True,
            "virtualizer_width": 50.0,
            "dialog": True,
            "dialog_db": 1.5,
            "bass": True,
            "bass_db": 6.0,
            "leveler": False,
            "leveler_amount": 50.0,
            "geq": [0.0] * 20,
        },
        "movie": {
            "label": "Movie",
            "ieq": "balanced",
            "ieq_weight": 0.20,
            "virtualizer": True,
            "virtualizer_width": 75.0,
            "dialog": True,
            "dialog_db": 2.5,
            "bass": True,
            "bass_db": 6.0,
            "leveler": False,
            "leveler_amount": 50.0,
            "geq": [0.0] * 20,
        },
        "music": {
            "label": "Music",
            "ieq": "balanced",
            "ieq_weight": 0.25,
            "virtualizer": False,
            "virtualizer_width": 25.0,
            "dialog": False,
            "dialog_db": 0.0,
            "bass": True,
            "bass_db": 4.5,
            "leveler": False,
            "leveler_amount": 50.0,
            "geq": [0.0] * 20,
        },
        "custom": {
            "label": "Custom",
            "ieq": "warm",
            "ieq_weight": 0.375,
            "virtualizer": True,
            "virtualizer_width": 50.0,
            "dialog": True,
            "dialog_db": 1.5,
            "bass": False,
            "bass_db": 0.0,
            "leveler": False,
            "leveler_amount": 50.0,
            "geq": [0.0] * 20,
        },
    },
}


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                data = json.load(f)
            if "profiles" in data and "active_profile" in data:
                return data
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_STATE))


def save_state(state: dict) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)
