# feDAX3

**Dolby Atmos DAX3** DSP pipeline + native GTK4/Libadwaita GUI for **Fedora (PipeWire)**.

Built by reverse-engineering the DAX3 (`3.2.1`) tuning profiles (`dax-default.xml`) and reconstructing the signal chain natively on PipeWire `filter-chain` with live, zero-dropout parameter updates.

## Features
- **4 Profiles**: `Dynamic`, `Movie`, `Music`, `Custom` (persistent per-profile state in `~/.config/dolby-atmos-dax3/state.json`)
- **Intelligent Equalizer**: `Off`, `Balanced`, `Detailed`, `Warm` (exact 20-band DAX3 curves)
- **20-Band Graphic Equalizer**: `47 Hz` – `19.7 kHz` (`-12 dB` to `+12 dB`), grouped under **Sub-Bass**, **Bass**, **Mids / Vocals**, **Presence**, and **Treble / Air**
- **Sound Processing**:
  - **Surround Virtualizer** (`0–100%` Mid/Side spatial width)
  - **Dialogue Enhancer** (`0–6 dB` vocal presence at `2.5 kHz`)
  - **Bass Enhancer** (`0–9 dB` low-shelf at `160 Hz`)
- **Lookahead Limiter**: Uses `fastLookaheadLimiter` (`ladspa-swh-plugins`) at `-0.5 dBFS` to keep output loud and prevent sub-bass clipping

## Requirements
- Fedora with **PipeWire** (`filter-chain.service`)
- `python3-gobject`, `gtk4`, `libadwaita` (preinstalled on Fedora Workstation)
- `ladspa-swh-plugins` (`sudo dnf install -y ladspa-swh-plugins`)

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
  dolby-profile <dynamic|movie|music|custom|off|status>
  ```

## Uninstall
```bash
./uninstall.sh
```
