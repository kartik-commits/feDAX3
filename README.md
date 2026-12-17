# feDAX3

**Dolby Atmos DAX3** DSP pipeline + native GTK4/Libadwaita GUI for **Fedora (PipeWire)**.

Built by reverse-engineering the DAX3 (`3.2.1`) tuning profiles (`dax-default.xml`) and reconstructing the DSP chain natively on PipeWire `filter-chain` with live, zero-dropout parameter updates.

## Features
- **4 Profiles**: `Dynamic`, `Movie`, `Music`, `Custom` (persistent per-profile state in `~/.config/dolby-atmos-dax3/state.json`)
- **Intelligent Equalizer**: `Off`, `Balanced`, `Detailed`, `Warm` (exact 20-band DAX3 curves)
- **20-Band Graphic Equalizer**: `47 Hz` – `19.7 kHz` (`-12 dB` to `+12 dB`), grouped under **Sub-Bass**, **Bass**, **Mids / Vocals**, **Presence**, and **Treble / Air**
- **Sound Processing**:
  - **Surround Virtualizer**: Mid/Side spatial width + `0.3 ms` / `700 Hz` acoustic headphone crossfeed
  - **Dialogue Enhancer**: `0–6 dB` vocal presence at `2.5 kHz`
  - **Bass Enhancer**: `0–9 dB` low-shelf at `160 Hz`
  - **Volume Leveler**: Adaptive RMS loudness leveling (`sc4_1882`)
- **Lookahead Limiter**: Uses `fastLookaheadLimiter` (`fast_lookahead_limiter_1913`) at `-0.5 dBFS` to keep output loud and prevent sub-bass clipping
- **Zero-Dropout Live Updates**: Both the GUI and `dolby-profile` CLI update the running PipeWire filter-chain node in-place via `pw-cli set-param`
- **Output Device & Hotplug Refresh**: Pick your target hardware sink (or `Auto`) in the GUI with live hotplug refresh, plus `Auto-Switch Profile per Device` to remember your preferred profile per speaker/DAC
- **Clean Bypass Routing**: Saves your active hardware sink before enabling Dolby and restores it + active streams when turned off

## Project Layout
- `fedax3/` — Python package (`presets.py`, `backend.py`, `gui.py`)
- `dolby-atmos-gui` — GUI & CLI entrypoint
- `dolby-profile` — CLI wrapper (`dynamic|movie|music|custom|next|toggle|off|status`)
- `assets/fedax3.svg` — Application icon
- `install.sh` / `uninstall.sh` — Fedora installer & uninstaller

## Requirements
- Fedora with **PipeWire** (`filter-chain.service`)
- `python3-gobject`, `gtk4`, `libadwaita`
- `ladspa-swh-plugins` (`install.sh` checks and installs missing packages via `dnf`)

## Install
```bash
git clone git@github.com:kartik-commits/feDAX3.git
cd feDAX3
chmod +x install.sh uninstall.sh
./install.sh
```

## Usage
- Open **Dolby Atmos DAX3** from your application launcher, or run:
  ```bash
  dolby-atmos-gui
  ```
- CLI switcher:
  ```bash
  dolby-profile <dynamic|movie|music|custom|next|toggle|off|status>
  ```

## Uninstall
```bash
./uninstall.sh
```

## License
MIT License — see [LICENSE](LICENSE).
