"""GTK4 / Libadwaita GUI and CLI entrypoint for Dolby Atmos DAX3."""

import json
import subprocess
import threading
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

from .backend import (
    _route_all_to_dolby,
    apply_backend,
    list_hw_sinks,
    route_dolby_output,
    sync_device_profile,
    watch_router,
)
from .presets import (
    BAND_FREQS,
    BAND_GROUPS,
    DEFAULT_STATE,
    export_presets_json,
    freq_label,
    import_presets,
    load_state,
    save_state,
)


class DolbyWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Dolby Atmos DAX3", default_width=860, default_height=680)
        self.state = load_state()
        self._loading = False
        self._apply_timer = None
        self._sink_proc = None
        self._sink_refresh_timer = None
        self.connect("close-request", self._on_close_request)

        toolbar = Adw.ToolbarView()
        self.set_content(toolbar)

        header = Adw.HeaderBar()
        toolbar.add_top_bar(header)

        self.status_label = Gtk.Label(label="Active")
        self.status_label.add_css_class("dim-label")
        header.pack_start(self.status_label)

        import_btn = Gtk.Button(label="Import", tooltip_text="Import JSON presets or Android dax-default.xml")
        import_btn.connect("clicked", self.on_import_clicked)
        header.pack_start(import_btn)

        export_btn = Gtk.Button(label="Export", tooltip_text="Export presets to JSON")
        export_btn.connect("clicked", self.on_export_clicked)
        header.pack_start(export_btn)

        self.power_switch = Gtk.Switch(active=self.state["enabled"], valign=Gtk.Align.CENTER)
        self.power_switch.connect("state-set", self.on_power_toggled)
        header.pack_end(self.power_switch)

        power_lbl = Gtk.Label(label="Dolby Atmos", margin_end=6)
        header.pack_end(power_lbl)

        scroll = Gtk.ScrolledWindow()
        toolbar.set_content(scroll)

        main_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=16,
            margin_top=16,
            margin_bottom=20,
            margin_start=20,
            margin_end=20,
        )
        scroll.set_child(main_box)

        # Profile Selector
        prof_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.CENTER)
        prof_box.add_css_class("linked")
        self.prof_buttons = {}
        first_btn = None
        for key in ("dynamic", "movie", "music", "custom"):
            btn = Gtk.ToggleButton(label=self.state["profiles"][key]["label"])
            if first_btn is not None:
                btn.set_group(first_btn)
            else:
                first_btn = btn
            btn.connect("toggled", self.on_profile_selected, key)
            prof_box.append(btn)
            self.prof_buttons[key] = btn
        main_box.append(prof_box)

        # Intelligent EQ & DSP Features
        feat_group = Adw.PreferencesGroup(title="Sound Processing")
        main_box.append(feat_group)

        self.output_names = ["auto"]
        self.output_row = Adw.ComboRow(title="Output Device", subtitle="Hardware sink for Dolby Atmos output")
        self.output_row.connect("notify::selected", self.on_output_changed)
        feat_group.add(self.output_row)

        self.auto_prof_row = Adw.SwitchRow(
            title="Auto-Switch Profile per Device",
            subtitle="Remember last profile for each speaker or DAC",
        )
        self.auto_prof_row.connect("notify::active", self.on_auto_prof_toggled)
        feat_group.add(self.auto_prof_row)

        self.ieq_names = ["off", "balanced", "detailed", "warm"]
        self.ieq_row = Adw.ComboRow(title="Intelligent Equalizer", subtitle="DAX3 adaptive tonal curve from dax-default.xml")
        self.ieq_row.set_model(Gtk.StringList.new(["Off", "Balanced", "Detailed", "Warm"]))
        self.ieq_row.connect("notify::selected", self.on_ieq_changed)
        feat_group.add(self.ieq_row)

        self.virt_row, self.virt_scale = self._make_feature_row(
            "Surround Virtualizer", "Mid/Side spatial width", 0, 100, 5
        )
        feat_group.add(self.virt_row)

        self.dialog_row, self.dialog_scale = self._make_feature_row(
            "Dialogue Enhancer", "Vocal presence around 2.5 kHz", 0, 6, 0.5
        )
        feat_group.add(self.dialog_row)

        self.bass_row, self.bass_scale = self._make_feature_row(
            "Bass Enhancer", "Low-shelf boost at 160 Hz", 0, 9, 0.5
        )
        feat_group.add(self.bass_row)

        self.leveler_row, self.leveler_scale = self._make_feature_row(
            "Volume Leveler", "Adaptive loudness leveling (SC4)", 0, 100, 5
        )
        feat_group.add(self.leveler_row)

        # 20-Band Graphic Equalizer
        geq_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        geq_title = Gtk.Label(label="20-Band Graphic Equalizer", xalign=0, hexpand=True)
        geq_title.add_css_class("title-4")
        reset_prof_btn = Gtk.Button(label="Reset Profile", tooltip_text="Restore all settings in this profile to defaults")
        reset_prof_btn.connect("clicked", self.on_reset_profile)
        reset_btn = Gtk.Button(label="Reset EQ", tooltip_text="Reset 20-band EQ sliders only")
        reset_btn.connect("clicked", self.on_reset_geq)
        geq_header.append(geq_title)
        geq_header.append(reset_prof_btn)
        geq_header.append(reset_btn)
        main_box.append(geq_header)

        geq_frame = Gtk.Frame()
        geq_scroll = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=245)
        geq_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            margin_top=12,
            margin_bottom=10,
            margin_start=12,
            margin_end=12,
        )
        geq_scroll.set_child(geq_box)
        geq_frame.set_child(geq_scroll)
        main_box.append(geq_frame)

        self.geq_scales = [None] * len(BAND_FREQS)
        self.geq_val_labels = [None] * len(BAND_FREQS)
        for g_idx, (group_name, start, end) in enumerate(BAND_GROUPS):
            if g_idx > 0:
                geq_box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
            group_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sliders_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for idx in range(start, end):
                freq = BAND_FREQS[idx]
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=36)
                val_lbl = Gtk.Label(label="0.0")
                val_lbl.add_css_class("caption")
                scale = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, -12.0, 12.0, 0.5)
                scale.set_inverted(True)
                scale.set_vexpand(True)
                scale.set_size_request(-1, 150)
                scale.add_mark(0.0, Gtk.PositionType.RIGHT, None)
                scale.connect("value-changed", self.on_geq_changed, idx)
                f_lbl = Gtk.Label(label=freq_label(freq))
                f_lbl.add_css_class("caption")
                col.append(val_lbl)
                col.append(scale)
                col.append(f_lbl)
                sliders_row.append(col)
                self.geq_scales[idx] = scale
                self.geq_val_labels[idx] = val_lbl
            group_lbl = Gtk.Label(label=group_name)
            group_lbl.add_css_class("caption-heading")
            group_lbl.add_css_class("dim-label")
            group_col.append(sliders_row)
            group_col.append(group_lbl)
            geq_box.append(group_col)

        self._sync_ui_from_state()
        self._start_sink_watcher()

    def _start_sink_watcher(self):
        def worker():
            try:
                self._sink_proc = subprocess.Popen(
                    ["pactl", "subscribe"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    bufsize=1,
                )
                assert self._sink_proc.stdout is not None
                for line in self._sink_proc.stdout:
                    if "'new' on sink " in line or "'remove' on sink " in line:
                        GLib.idle_add(self._schedule_sink_refresh)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _schedule_sink_refresh(self):
        if self._sink_refresh_timer is not None:
            GLib.source_remove(self._sink_refresh_timer)
        self._sink_refresh_timer = GLib.timeout_add(150, self._do_sink_refresh)
        return False

    def _do_sink_refresh(self):
        self._sink_refresh_timer = None
        was_loading = self._loading
        self._loading = True
        self._refresh_output_devices()
        self._loading = was_loading
        return False

    def _on_close_request(self, *_args):
        if self._sink_proc is not None:
            try:
                self._sink_proc.terminate()
            except Exception:
                pass
        return False

    def _make_feature_row(self, title: str, subtitle: str, lo: float, hi: float, step: float):
        row = Adw.SwitchRow(title=title, subtitle=subtitle)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.set_size_request(180, -1)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.set_valign(Gtk.Align.CENTER)
        row.add_suffix(scale)
        row.connect("notify::active", self.on_feature_changed)
        scale.connect("value-changed", self.on_feature_changed)
        return row, scale

    def _sync_ui_from_state(self):
        self._loading = True
        self._refresh_output_devices()
        self.auto_prof_row.set_active(self.state.get("auto_profile_per_device", False))
        key = self.state["active_profile"]
        self.prof_buttons[key].set_active(True)
        cfg = self.state["profiles"][key]
        self.ieq_row.set_selected(self.ieq_names.index(cfg["ieq"]) if cfg["ieq"] in self.ieq_names else 0)
        self.virt_row.set_active(cfg["virtualizer"])
        self.virt_scale.set_value(cfg["virtualizer_width"])
        self.dialog_row.set_active(cfg["dialog"])
        self.dialog_scale.set_value(cfg["dialog_db"])
        self.bass_row.set_active(cfg["bass"])
        self.bass_scale.set_value(cfg["bass_db"])
        self.leveler_row.set_active(cfg.get("leveler", False))
        self.leveler_scale.set_value(cfg.get("leveler_amount", 50.0))
        for i, val in enumerate(cfg["geq"]):
            self.geq_scales[i].set_value(val)
            self.geq_val_labels[i].set_text(f"{val:+.1f}")
        self.status_label.set_text("Active" if self.state["enabled"] else "Bypassed")
        self._loading = False

    def _schedule_apply(self):
        if self._loading:
            return
        save_state(self.state)
        self.status_label.set_text("Applying…")
        if self._apply_timer is not None:
            GLib.source_remove(self._apply_timer)
        self._apply_timer = GLib.timeout_add(80, self._run_apply)

    def _run_apply(self):
        self._apply_timer = None
        state_copy = json.loads(json.dumps(self.state))

        def worker():
            apply_backend(state_copy)
            GLib.idle_add(lambda: self.status_label.set_text("Active" if state_copy["enabled"] else "Bypassed") or False)

        threading.Thread(target=worker, daemon=True).start()
        return False

    def on_power_toggled(self, switch, state):
        self.state["enabled"] = state
        self._schedule_apply()
        return False

    def _refresh_output_devices(self):
        hw = list_hw_sinks()
        self.output_names = ["auto"] + [name for name, _ in hw]
        labels = ["Auto (USB / Bluetooth / Default)"] + [desc for _, desc in hw]
        self.output_row.set_model(Gtk.StringList.new(labels))
        cur = self.state.get("output_sink", "auto")
        idx = self.output_names.index(cur) if cur in self.output_names else 0
        self.output_row.set_selected(idx)

    def on_output_changed(self, row, _param):
        if self._loading:
            return
        idx = row.get_selected()
        if 0 <= idx < len(self.output_names):
            target = self.output_names[idx]
            self.state["output_sink"] = target
            if target != "auto":
                self.state["last_hw_sink"] = target
            save_state(self.state)
            if self.state["enabled"]:
                resolved = route_dolby_output(target)
                if sync_device_profile(self.state, target_sink=resolved, on_switch=True):
                    self._sync_ui_from_state()

    def on_auto_prof_toggled(self, row, _param):
        if self._loading:
            return
        self.state["auto_profile_per_device"] = row.get_active()
        if self.state["auto_profile_per_device"]:
            sync_device_profile(self.state, on_switch=False)
        save_state(self.state)

    def on_profile_selected(self, btn, key):
        if self._loading or not btn.get_active():
            return
        self.state["active_profile"] = key
        sync_device_profile(self.state, on_switch=False)
        self._sync_ui_from_state()
        self._schedule_apply()

    def on_ieq_changed(self, row, _param):
        if self._loading:
            return
        cfg = self.state["profiles"][self.state["active_profile"]]
        cfg["ieq"] = self.ieq_names[row.get_selected()]
        self._schedule_apply()

    def on_feature_changed(self, *_args):
        if self._loading:
            return
        cfg = self.state["profiles"][self.state["active_profile"]]
        cfg["virtualizer"] = self.virt_row.get_active()
        cfg["virtualizer_width"] = round(self.virt_scale.get_value(), 1)
        cfg["dialog"] = self.dialog_row.get_active()
        cfg["dialog_db"] = round(self.dialog_scale.get_value(), 2)
        cfg["bass"] = self.bass_row.get_active()
        cfg["bass_db"] = round(self.bass_scale.get_value(), 2)
        cfg["leveler"] = self.leveler_row.get_active()
        cfg["leveler_amount"] = round(self.leveler_scale.get_value(), 1)
        self._schedule_apply()

    def on_geq_changed(self, scale, idx):
        val = round(scale.get_value(), 1)
        self.geq_val_labels[idx].set_text(f"{val:+.1f}")
        if self._loading:
            return
        cfg = self.state["profiles"][self.state["active_profile"]]
        cfg["geq"][idx] = val
        self._schedule_apply()

    def on_reset_geq(self, _btn):
        key = self.state["active_profile"]
        self.state["profiles"][key]["geq"] = list(DEFAULT_STATE["profiles"][key]["geq"])
        self._sync_ui_from_state()
        self._schedule_apply()

    def on_reset_profile(self, _btn):
        key = self.state["active_profile"]
        self.state["profiles"][key] = json.loads(json.dumps(DEFAULT_STATE["profiles"][key]))
        self._sync_ui_from_state()
        self._schedule_apply()

    def on_import_clicked(self, _btn):
        dialog = Gtk.FileDialog(title="Import Presets (JSON or dax-default.xml)")
        flt = Gtk.FileFilter()
        flt.set_name("Presets (*.json, *.xml)")
        flt.add_pattern("*.json")
        flt.add_pattern("*.xml")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(flt)
        dialog.set_filters(filters)
        dialog.open(self, None, self._on_import_done)

    def _on_import_done(self, dialog, result):
        try:
            gfile = dialog.open_finish(result)
            msg = import_presets(gfile.get_path(), self.state)
            save_state(self.state)
            self._sync_ui_from_state()
            self._schedule_apply()
            self.status_label.set_text(msg)
        except Exception as err:
            if "Dismissed" not in str(err):
                self.status_label.set_text(f"Import failed: {err}")

    def on_export_clicked(self, _btn):
        dialog = Gtk.FileDialog(title="Export Presets to JSON", initial_name="fedax3-presets.json")
        dialog.save(self, None, self._on_export_done)

    def _on_export_done(self, dialog, result):
        try:
            gfile = dialog.save_finish(result)
            export_presets_json(gfile.get_path(), self.state)
            self.status_label.set_text("Exported presets")
        except Exception as err:
            if "Dismissed" not in str(err):
                self.status_label.set_text(f"Export failed: {err}")


class DolbyApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.dolby.dax3.fedora")

    def do_activate(self):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        win = self.props.active_window or DolbyWindow(self)
        win.present()


def _notify(msg: str) -> None:
    try:
        subprocess.run(
            ["notify-send", "-a", "Dolby Atmos DAX3", "-i", "fedax3", "-t", "2000", "Dolby Atmos DAX3", msg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except Exception:
        pass


def run_cli(args: list[str]) -> int:
    cmd = args[0]
    state = load_state()
    if cmd == "--apply" and len(args) == 2 and args[1] in state["profiles"]:
        state["enabled"] = True
        state["active_profile"] = args[1]
        sync_device_profile(state, on_switch=False)
        save_state(state)
        apply_backend(state)
        print(f"Dolby Atmos DAX3 profile active: {args[1]}")
        return 0
    if cmd == "--toggle":
        state["enabled"] = not state.get("enabled", True)
        save_state(state)
        apply_backend(state)
        label = state["profiles"][state["active_profile"]]["label"]
        msg = f"Enabled ({label})" if state["enabled"] else "Bypassed"
        _notify(msg)
        print(f"Dolby Atmos DAX3: {msg}")
        return 0
    if cmd == "--next":
        order = ["dynamic", "movie", "music", "custom"]
        cur = state.get("active_profile", "dynamic")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]
        state["enabled"] = True
        state["active_profile"] = nxt
        sync_device_profile(state, on_switch=False)
        save_state(state)
        apply_backend(state)
        label = state["profiles"][nxt]["label"]
        _notify(f"Profile: {label}")
        print(f"Dolby Atmos DAX3 profile active: {nxt}")
        return 0
    if cmd == "--off":
        state["enabled"] = False
        save_state(state)
        apply_backend(state)
        print("Dolby Atmos DAX3 disabled")
        return 0
    if cmd == "--route":
        if state.get("enabled", True):
            _route_all_to_dolby(state)
        return 0
    if cmd == "--watch":
        return watch_router()
    if cmd == "--status":
        print(f"Active profile: {state['active_profile']} ({'enabled' if state['enabled'] else 'disabled'})")
        svc = subprocess.run(["systemctl", "--user", "is-active", "filter-chain.service"], capture_output=True, text=True)
        print(f"filter-chain.service: {svc.stdout.strip() or 'inactive'}")
        sink = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True)
        print(f"Default sink: {sink.stdout.strip()}")
        return 0
    return 1


def main(argv: list[str]) -> int:
    if len(argv) > 1 and argv[1] in ("--apply", "--off", "--status", "--route", "--watch", "--toggle", "--next"):
        return run_cli(argv[1:])
    DolbyApp().run(None)
    return 0
