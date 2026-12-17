"""PipeWire filter-chain config generator, live parameter updater, and sink router."""

import json
import os
import subprocess
import threading
import time

from .presets import BAND_FREQS, IEQ_PRESETS, load_state, save_state

PROFILES_DIR = os.path.expanduser("~/.config/pipewire/filter-chain/profiles")
CONF_LINK = os.path.expanduser("~/.config/pipewire/filter-chain.conf.d/10-dolby-atmos-dax3.conf")


def db_to_lin(db: float) -> float:
    return round(10.0 ** (db / 20.0), 4)


def compute_params(cfg: dict) -> dict:
    ieq_curve = IEQ_PRESETS.get(cfg["ieq"], [0.0] * 20)
    weight = cfg.get("ieq_weight", 0.375)
    bass_db = cfg["bass_db"] if cfg["bass"] else 0.0
    dialog_db = cfg["dialog_db"] if cfg["dialog"] else 0.0
    width_pct = cfg["virtualizer_width"] if cfg["virtualizer"] else 0.0
    # 0% width -> side_gain = 1.0 (0 dB); 100% width -> side_gain = 1.995 (+6 dB)
    side_gain = 10.0 ** ((width_pct / 100.0 * 6.0) / 20.0)
    # Acoustic headphone crossfeed (0.3 ms delay + 700 Hz lowpass bleed)
    xfeed_amt = round(0.24 * (width_pct / 100.0), 4)
    xfeed_main = round(1.0 - 0.12 * (width_pct / 100.0), 4)

    leveler_on = cfg.get("leveler", False)
    leveler_amt = cfg.get("leveler_amount", 50.0) if leveler_on else 0.0
    leveler_ratio = round(1.0 + 3.0 * (leveler_amt / 100.0), 2) if leveler_on else 1.0
    leveler_makeup = round(6.0 * (leveler_amt / 100.0), 2) if leveler_on else 0.0

    # Gentle headroom trim; fastLookaheadLimiter smoothly tames bass peaks without hard clipping
    max_boost = max(0.0, bass_db) + max(0.0, dialog_db) * 0.35 + max(
        0.0,
        max(ieq_curve[i] * weight + cfg["geq"][i] for i in range(20)),
    )
    pregain_db = -min(4.5, max(1.0, max_boost * 0.25))
    return {
        "pregain_lin": db_to_lin(pregain_db),
        "bass_db": round(bass_db, 2),
        "dialog_db": round(dialog_db, 2),
        "side_half": round(0.5 * side_gain, 4),
        "xfeed_main": xfeed_main,
        "xfeed_amt": xfeed_amt,
        "leveler_ratio": leveler_ratio,
        "leveler_makeup": leveler_makeup,
        "bands_db": [round(ieq_curve[i] * weight + cfg["geq"][i], 2) for i in range(20)],
    }


def write_profile_conf(key: str, cfg: dict) -> str:
    os.makedirs(PROFILES_DIR, exist_ok=True)
    p = compute_params(cfg)

    def build_channel(ch: str):
        nodes = []
        links = []
        pg = f"pregain_{ch}"
        nodes.append(
            f'''                    {{
                        type = builtin
                        name = {pg}
                        label = mixer
                        control = {{ "Gain 1" = {p["pregain_lin"]} }}
                    }}'''
        )
        prev = pg
        prev_port = f"{pg}:In 1"

        b = f"bass_enhancer_{ch}"
        nodes.append(
            f'''                    {{
                        type = builtin
                        name = {b}
                        label = bq_lowshelf
                        control = {{ "Freq" = 160.0 "Q" = 0.707 "Gain" = {p["bass_db"]} }}
                    }}'''
        )
        links.append(f'                    {{ output = "{prev}:Out" input = "{b}:In" }}')
        prev = b

        for idx, freq in enumerate(BAND_FREQS):
            gain = p["bands_db"][idx]
            if idx == 0:
                lbl, q = "bq_lowshelf", 0.707
            elif idx == len(BAND_FREQS) - 1:
                lbl, q = "bq_highshelf", 0.707
            else:
                lbl, q = "bq_peaking", 2.2
            eq = f"ieq_{idx+1}_{ch}"
            nodes.append(
                f'''                    {{
                        type = builtin
                        name = {eq}
                        label = {lbl}
                        control = {{ "Freq" = {float(freq)} "Q" = {q} "Gain" = {gain} }}
                    }}'''
            )
            links.append(f'                    {{ output = "{prev}:Out" input = "{eq}:In" }}')
            prev = eq

        d = f"dialog_{ch}"
        nodes.append(
            f'''                    {{
                        type = builtin
                        name = {d}
                        label = bq_peaking
                        control = {{ "Freq" = 2500.0 "Q" = 1.2 "Gain" = {p["dialog_db"]} }}
                    }}'''
        )
        links.append(f'                    {{ output = "{prev}:Out" input = "{d}:In" }}')
        prev = d

        return nodes, links, prev_port, prev

    nl, ll, in_l, out_l = build_channel("L")
    nr, lr, in_r, out_r = build_channel("R")

    ms_nodes = f'''                    {{
                        type = builtin
                        name = inv_R
                        label = invert
                    }}
                    {{
                        type = builtin
                        name = mid
                        label = mixer
                        control = {{ "Gain 1" = 0.5 "Gain 2" = 0.5 }}
                    }}
                    {{
                        type = builtin
                        name = side
                        label = mixer
                        control = {{ "Gain 1" = {p["side_half"]} "Gain 2" = {p["side_half"]} }}
                    }}
                    {{
                        type = builtin
                        name = inv_side
                        label = invert
                    }}
                    {{
                        type = builtin
                        name = out_L_mix
                        label = mixer
                        control = {{ "Gain 1" = 1.0 "Gain 2" = 1.0 }}
                    }}
                    {{
                        type = builtin
                        name = out_R_mix
                        label = mixer
                        control = {{ "Gain 1" = 1.0 "Gain 2" = 1.0 }}
                    }}
                    {{
                        type = builtin
                        name = xfeed_lp_L
                        label = bq_lowpass
                        control = {{ "Freq" = 700.0 "Q" = 0.707 }}
                    }}
                    {{
                        type = builtin
                        name = xfeed_lp_R
                        label = bq_lowpass
                        control = {{ "Freq" = 700.0 "Q" = 0.707 }}
                    }}
                    {{
                        type = builtin
                        name = xfeed_delay_L
                        label = delay
                        config = {{ "max-delay" = 0.005 }}
                        control = {{ "Delay (s)" = 0.0003 "Feedforward" = 1.0 "Feedback" = 0.0 }}
                    }}
                    {{
                        type = builtin
                        name = xfeed_delay_R
                        label = delay
                        config = {{ "max-delay" = 0.005 }}
                        control = {{ "Delay (s)" = 0.0003 "Feedforward" = 1.0 "Feedback" = 0.0 }}
                    }}
                    {{
                        type = builtin
                        name = xfeed_L
                        label = mixer
                        control = {{ "Gain 1" = {p["xfeed_main"]} "Gain 2" = {p["xfeed_amt"]} }}
                    }}
                    {{
                        type = builtin
                        name = xfeed_R
                        label = mixer
                        control = {{ "Gain 1" = {p["xfeed_main"]} "Gain 2" = {p["xfeed_amt"]} }}
                    }}
                    {{
                        type = ladspa
                        name = leveler
                        plugin = sc4_1882
                        label = sc4
                        control = {{
                            "RMS/peak" = 0.25
                            "Attack time (ms)" = 40.0
                            "Release time (ms)" = 350.0
                            "Threshold level (dB)" = -20.0
                            "Ratio (1:n)" = {p["leveler_ratio"]}
                            "Knee radius (dB)" = 6.0
                            "Makeup gain (dB)" = {p["leveler_makeup"]}
                        }}
                    }}
                    {{
                        type = ladspa
                        name = limiter
                        plugin = fast_lookahead_limiter_1913
                        label = fastLookaheadLimiter
                        control = {{
                            "Input gain (dB)" = 0.0
                            "Limit (dB)" = -0.5
                            "Release time (s)" = 0.08
                        }}
                    }}'''

    ms_links = f'''                    {{ output = "{out_r}:Out" input = "inv_R:In" }}
                    {{ output = "{out_l}:Out" input = "mid:In 1" }}
                    {{ output = "{out_r}:Out" input = "mid:In 2" }}
                    {{ output = "{out_l}:Out" input = "side:In 1" }}
                    {{ output = "inv_R:Out" input = "side:In 2" }}
                    {{ output = "side:Out" input = "inv_side:In" }}
                    {{ output = "mid:Out" input = "out_L_mix:In 1" }}
                    {{ output = "side:Out" input = "out_L_mix:In 2" }}
                    {{ output = "mid:Out" input = "out_R_mix:In 1" }}
                    {{ output = "inv_side:Out" input = "out_R_mix:In 2" }}
                    {{ output = "out_L_mix:Out" input = "xfeed_lp_L:In" }}
                    {{ output = "xfeed_lp_L:Out" input = "xfeed_delay_L:In" }}
                    {{ output = "out_R_mix:Out" input = "xfeed_lp_R:In" }}
                    {{ output = "xfeed_lp_R:Out" input = "xfeed_delay_R:In" }}
                    {{ output = "out_L_mix:Out" input = "xfeed_L:In 1" }}
                    {{ output = "xfeed_delay_R:Out" input = "xfeed_L:In 2" }}
                    {{ output = "out_R_mix:Out" input = "xfeed_R:In 1" }}
                    {{ output = "xfeed_delay_L:Out" input = "xfeed_R:In 2" }}
                    {{ output = "xfeed_L:Out" input = "leveler:Left input" }}
                    {{ output = "xfeed_R:Out" input = "leveler:Right input" }}
                    {{ output = "leveler:Left output" input = "limiter:Input 1" }}
                    {{ output = "leveler:Right output" input = "limiter:Input 2" }}'''

    label = f"Dolby Atmos DAX3 ({cfg['label']})"
    conf = f'''# {label}
context.modules = [
    {{ name = libpipewire-module-filter-chain
        args = {{
            node.description = "{label}"
            media.name       = "{label}"
            filter.graph = {{
                nodes = [
{chr(10).join(nl + nr)}
{ms_nodes}
                ]
                links = [
{chr(10).join(ll + lr)}
{ms_links}
                ]
                inputs  = [ "{in_l}" "{in_r}" ]
                outputs = [ "limiter:Output 1" "limiter:Output 2" ]
            }}
            audio.channels = 2
            audio.position = [ FL FR ]
            capture.props = {{
                node.name   = "effect_input.dolby_dax3"
                media.class = Audio/Sink
            }}
            playback.props = {{
                node.name    = "effect_output.dolby_dax3"
                node.passive = true
            }}
        }}
    }}
]
'''
    out_path = os.path.join(PROFILES_DIR, f"{key}.conf")
    with open(out_path, "w") as f:
        f.write(conf)
    return out_path


def _find_dolby_node_id() -> str | None:
    try:
        out = subprocess.check_output(["pw-dump"], text=True)
        for obj in json.loads(out):
            if obj.get("type") == "PipeWire:Interface:Node":
                props = obj.get("info", {}).get("props", {})
                if props.get("node.name") == "effect_input.dolby_dax3":
                    return str(obj["id"])
    except Exception:
        pass
    return None


def _list_sinks() -> list[tuple[str, str, str]]:
    try:
        out = subprocess.check_output(["pactl", "list", "short", "sinks"], text=True)
        sinks = []
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 5:
                sinks.append((parts[0], parts[1], parts[4]))
        return sinks
    except Exception:
        return []


def _remember_hw_sink(state: dict) -> None:
    sinks = _list_sinks()
    names = {name for _, name, _ in sinks}
    try:
        cur = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
        if cur and cur != "effect_input.dolby_dax3" and cur in names:
            if state.get("last_hw_sink") != cur:
                state["last_hw_sink"] = cur
                save_state(state)
            return
    except Exception:
        pass
    if not state.get("last_hw_sink"):
        for _, name, status in sinks:
            if name != "effect_input.dolby_dax3" and status == "RUNNING":
                state["last_hw_sink"] = name
                save_state(state)
                return


def _restore_hw_sink(state: dict) -> None:
    sinks = _list_sinks()
    non_dolby = [(idx, name, status) for idx, name, status in sinks if name != "effect_input.dolby_dax3"]
    if not non_dolby:
        return
    saved = state.get("last_hw_sink")
    target = next((name for _, name, _ in non_dolby if name == saved), None)
    if not target:
        target = next((name for _, name, status in non_dolby if status == "RUNNING"), non_dolby[0][1])
    subprocess.run(["pactl", "set-default-sink", target], check=False)
    try:
        inputs_out = subprocess.check_output(["pactl", "list", "short", "sink-inputs"], text=True)
        for line in inputs_out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3 and parts[2] != "-":
                subprocess.run(["pactl", "move-sink-input", parts[0], target], check=False)
    except Exception:
        pass


def list_hw_sinks() -> list[tuple[str, str]]:
    """Return [(sink_name, description), ...] for all non-Dolby hardware sinks."""
    try:
        out = subprocess.check_output(["pactl", "-f", "json", "list", "sinks"], text=True)
        return [
            (s["name"], s.get("description") or s["name"])
            for s in json.loads(out)
            if s.get("name") and s.get("name") != "effect_input.dolby_dax3"
        ]
    except Exception:
        return [(name, name) for _, name, _ in _list_sinks() if name != "effect_input.dolby_dax3"]


def resolve_output_sink(target_sink: str = "auto") -> str | None:
    sinks = _list_sinks()
    non_dolby = [name for _, name, _ in sinks if name != "effect_input.dolby_dax3"]
    if not non_dolby:
        return None
    if target_sink and target_sink != "auto" and target_sink in non_dolby:
        return target_sink
    return next(
        (n for n in non_dolby if "usb" in n.lower() or "bluez" in n.lower()),
        non_dolby[0],
    )


def route_dolby_output(target_sink: str = "auto") -> str | None:
    """Route effect_output.dolby_dax3 playback stream to target_sink (or auto-pick USB/BT/first)."""
    target = resolve_output_sink(target_sink)
    if not target:
        return None
    try:
        out = subprocess.check_output(["pactl", "-f", "json", "list", "sink-inputs"], text=True)
        for si in json.loads(out):
            props = si.get("properties", {})
            if props.get("node.name") == "effect_output.dolby_dax3":
                subprocess.run(["pactl", "move-sink-input", str(si["index"]), target], check=False)
                break
    except Exception:
        pass
    return target


def sync_device_profile(state: dict, target_sink: str | None = None, on_switch: bool = False) -> bool:
    """Remember or restore active_profile per hardware output sink when enabled."""
    if not state.get("auto_profile_per_device", False):
        return False
    dev = target_sink or resolve_output_sink(state.get("output_sink", "auto"))
    if not dev:
        return False
    dev_map = state.setdefault("device_profiles", {})
    if on_switch:
        saved = dev_map.get(dev)
        if saved and saved in state["profiles"] and saved != state["active_profile"]:
            state["active_profile"] = saved
            save_state(state)
            node_id = _find_dolby_node_id()
            if node_id:
                _live_update_params(node_id, state["profiles"][saved])
            return True
        return False
    if dev_map.get(dev) != state["active_profile"]:
        dev_map[dev] = state["active_profile"]
        save_state(state)
    return False


def _route_all_to_dolby(state: dict, check_device_profile: bool = False) -> None:
    _remember_hw_sink(state)
    target = route_dolby_output(state.get("output_sink", "auto"))
    if check_device_profile:
        sync_device_profile(state, target_sink=target, on_switch=True)
    try:
        cur = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
        if cur != "effect_input.dolby_dax3":
            subprocess.run(["pactl", "set-default-sink", "effect_input.dolby_dax3"], check=False)
    except Exception:
        subprocess.run(["pactl", "set-default-sink", "effect_input.dolby_dax3"], check=False)
    try:
        sinks = _list_sinks()
        dolby_idx = next((idx for idx, name, _ in sinks if name == "effect_input.dolby_dax3"), None)
        if not dolby_idx:
            return
        inputs_out = subprocess.check_output(["pactl", "list", "short", "sink-inputs"], text=True)
        for line in inputs_out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3 and parts[1] != dolby_idx and parts[2] != "-":
                subprocess.run(["pactl", "move-sink-input", parts[0], "effect_input.dolby_dax3"], check=False)
    except Exception:
        pass


def _live_update_params(node_id: str, cfg: dict) -> bool:
    p = compute_params(cfg)
    kv = [
        f'"pregain_L:Gain 1" {p["pregain_lin"]}',
        f'"pregain_R:Gain 1" {p["pregain_lin"]}',
        f'"bass_enhancer_L:Gain" {p["bass_db"]}',
        f'"bass_enhancer_R:Gain" {p["bass_db"]}',
        f'"dialog_L:Gain" {p["dialog_db"]}',
        f'"dialog_R:Gain" {p["dialog_db"]}',
        f'"side:Gain 1" {p["side_half"]}',
        f'"side:Gain 2" {p["side_half"]}',
        f'"xfeed_L:Gain 1" {p["xfeed_main"]}',
        f'"xfeed_L:Gain 2" {p["xfeed_amt"]}',
        f'"xfeed_R:Gain 1" {p["xfeed_main"]}',
        f'"xfeed_R:Gain 2" {p["xfeed_amt"]}',
        f'"leveler:Ratio (1:n)" {p["leveler_ratio"]}',
        f'"leveler:Makeup gain (dB)" {p["leveler_makeup"]}',
    ]
    for idx, gain in enumerate(p["bands_db"]):
        kv.append(f'"ieq_{idx+1}_L:Gain" {gain}')
        kv.append(f'"ieq_{idx+1}_R:Gain" {gain}')
    pod = "{ params = [ " + " ".join(kv) + " ] }"
    res = subprocess.run(["pw-cli", "set-param", node_id, "Props", pod], capture_output=True)
    return res.returncode == 0


def apply_backend(state: dict) -> None:
    if not state["enabled"]:
        _restore_hw_sink(state)
        if os.path.lexists(CONF_LINK):
            os.remove(CONF_LINK)
        subprocess.run(["systemctl", "--user", "stop", "filter-chain.service"], check=False)
        return

    key = state["active_profile"]
    cfg = state["profiles"][key]
    conf_path = write_profile_conf(key, cfg)
    os.makedirs(os.path.dirname(CONF_LINK), exist_ok=True)
    if os.path.lexists(CONF_LINK):
        os.remove(CONF_LINK)
    os.symlink(conf_path, CONF_LINK)

    # Prefer live zero-dropout parameter update if filter-chain is already running
    node_id = _find_dolby_node_id()
    if node_id and _live_update_params(node_id, cfg):
        _route_all_to_dolby(state)
        return

    _remember_hw_sink(state)
    subprocess.run(["systemctl", "--user", "reset-failed", "filter-chain.service"], check=False)
    subprocess.run(["systemctl", "--user", "enable", "filter-chain.service"], check=False)
    subprocess.run(["systemctl", "--user", "enable", "--now", "fedax3-router.service"], check=False)
    subprocess.run(["systemctl", "--user", "restart", "filter-chain.service"], check=False)
    for _ in range(30):
        if _find_dolby_node_id():
            break
        time.sleep(0.1)
    _route_all_to_dolby(state)


def watch_router() -> int:
    """Persistent event-driven router with 150 ms debounce (zero per-event Python spawn)."""
    for _ in range(16):
        if os.path.exists(CONF_LINK) and any(n == "effect_input.dolby_dax3" for _, n, _ in _list_sinks()):
            st = load_state()
            if st.get("enabled", True):
                _route_all_to_dolby(st)
            break
        time.sleep(0.5)

    lock = threading.Lock()
    timer: threading.Timer | None = None

    def _run_route() -> None:
        if not os.path.exists(CONF_LINK):
            return
        st = load_state()
        if st.get("enabled", True):
            _route_all_to_dolby(st, check_device_profile=True)

    def _schedule() -> None:
        nonlocal timer
        with lock:
            if timer is not None:
                timer.cancel()
            timer = threading.Timer(0.15, _run_route)
            timer.daemon = True
            timer.start()

    while True:
        proc = subprocess.Popen(
            ["pactl", "subscribe"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            if (
                "'new' on sink " in line
                or "'change' on sink " in line
                or "'new' on sink-input " in line
                or "'change' on server " in line
            ):
                _schedule()
        proc.wait()
        time.sleep(1.0)
