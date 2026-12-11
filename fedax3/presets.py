"""DAX3 frequency bands, Intelligent EQ curves, and default profile state."""

import json
import os
import xml.etree.ElementTree as ET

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


def export_presets_json(path: str, state: dict) -> None:
    payload = {
        "format": "fedax3-presets-v1",
        "active_profile": state.get("active_profile", "dynamic"),
        "profiles": state["profiles"],
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)


def _import_dax_xml(path: str, state: dict) -> str:
    tree = ET.parse(path)
    root = tree.getroot()

    # Optional headphone bass boost from <tuning name="headphone">
    hp_bass_db = 6.0
    for t in root.findall("tuning"):
        if t.attrib.get("name") == "headphone":
            b_el = t.find(".//bass-enhancer-boost")
            if b_el is not None and "value" in b_el.attrib:
                hp_bass_db = round(max(0.0, min(9.0, int(b_el.attrib["value"]) / 16.0)), 2)
            break

    # Optional GEQ presets (<preset type="geq" id="0..3">)
    geq_by_id = {}
    for preset in root.findall("preset"):
        if preset.attrib.get("type") == "geq":
            vals = [round(max(-12.0, min(12.0, int(b.attrib["gain"]) / 16.0)), 1) for b in preset.iter("band_geq")]
            if len(vals) == 20:
                geq_by_id[preset.attrib.get("id", "")] = vals

    imported = 0
    for prof in root.findall("profile"):
        name = prof.attrib.get("name", "").lower()
        if name not in state["profiles"]:
            continue
        dst = state["profiles"][name]

        ieq_en = prof.find(".//ieq-enable")
        ieq_amt = prof.find(".//ieq-amount")
        inc = prof.find(".//include")
        if ieq_en is not None and ieq_en.attrib.get("value") == "false":
            dst["ieq"] = "off"
        elif inc is not None:
            pid = inc.attrib.get("preset", "").replace("ieq_", "")
            if pid in IEQ_PRESETS:
                dst["ieq"] = pid
        if ieq_amt is not None:
            dst["ieq_weight"] = round(max(0.0, min(1.0, int(ieq_amt.attrib.get("value", "6")) / 16.0)), 3)

        # Prefer headphone endpoint_type block if present
        ep = next((e for e in prof.findall(".//endpoint_type") if e.attrib.get("id") == "headphone"), prof)
        def _flag(tag: str, default: bool) -> bool:
            el = ep.find(f".//{tag}")
            return el.attrib.get("value") == "true" if el is not None else default

        dst["virtualizer"] = _flag("virtualizer-enable", dst["virtualizer"])
        sb = ep.find(".//surround-boost")
        if sb is not None:
            dst["virtualizer_width"] = round(max(0.0, min(100.0, (int(sb.attrib.get("value", "48")) / 96.0) * 75.0)), 1)

        dst["dialog"] = _flag("dialog-enhancer-enable", dst["dialog"])
        da = ep.find(".//dialog-enhancer-amount")
        if da is not None and dst["dialog"]:
            dst["dialog_db"] = round(max(0.5, min(6.0, int(da.attrib.get("value", "1")) * 1.5)), 2)

        dst["bass"] = _flag("bass-enhancer-enable", dst["bass"])
        dst["bass_db"] = hp_bass_db if dst["bass"] else 0.0

        dst["leveler"] = _flag("volume-leveler-enable", dst.get("leveler", False))
        la = ep.find(".//volume-leveler-amount")
        if la is not None:
            dst["leveler_amount"] = round(max(0.0, min(100.0, int(la.attrib.get("value", "5")) * 10.0)), 1)

        pid = prof.attrib.get("id", "")
        if pid in geq_by_id:
            dst["geq"] = geq_by_id[pid]
        imported += 1

    if imported == 0:
        raise ValueError("No compatible DAX3 profiles found in XML")
    return f"Imported {imported} profiles from XML"


def import_presets(path: str, state: dict) -> str:
    if path.lower().endswith(".xml"):
        return _import_dax_xml(path, state)

    with open(path) as f:
        data = json.load(f)
    profiles = data.get("profiles", data)
    if not isinstance(profiles, dict):
        raise ValueError("Invalid JSON preset format")

    imported = 0
    for key, src in profiles.items():
        if key in state["profiles"] and isinstance(src, dict):
            dst = state["profiles"][key]
            for field in ("ieq", "ieq_weight", "virtualizer", "virtualizer_width", "dialog", "dialog_db", "bass", "bass_db", "leveler", "leveler_amount"):
                if field in src:
                    dst[field] = src[field]
            if isinstance(src.get("geq"), list) and len(src["geq"]) == 20:
                dst["geq"] = [float(x) for x in src["geq"]]
            imported += 1
    if imported == 0:
        raise ValueError("No valid profiles found in JSON")
    return f"Imported {imported} profiles from JSON"
