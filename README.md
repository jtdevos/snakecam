# snakecam

Live preview and frame capture for cheap USB endoscopes that use the proprietary **useeplus / supercamera protocol** — the kind sold under names like Oasis, Depstech, and others that only work with the "UseeePlus" mobile app out of the box.

These devices don't implement standard UVC, so macOS won't recognize them as webcams. This project talks to them directly over USB bulk transfers and gives you a live OpenCV preview window.

---

## Supported devices

| USB ID | Notes |
|---|---|
| `2ce3:3828` | "Geek szitman supercamera" — tested and working |
| `0329:2022` | Same chipset, should work |

If you're not sure whether your endoscope is supported, plug it in and run:

```sh
ioreg -p IOUSB -l -w 0 | grep -A5 "USB Product Name"
```

Look for `com.useeplus.protocol` in the output.

---

## Prerequisites

- **macOS** (tested on macOS 15 / Apple Silicon)
- **Python 3.8+**
- **Homebrew** with `libusb`:
  ```sh
  brew install libusb
  ```

---

## Installation

```sh
git clone https://github.com/jimdevos/snakecam.git
cd snakecam
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

---

## Usage

Plug in your endoscope, then:

```sh
DYLD_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python3 preview.py
```

- A live 640×480 preview window will appear.
- Press **Q** in the preview window to quit.

> **Note:** `DYLD_LIBRARY_PATH` is needed so pyusb can find Homebrew's libusb. If you installed libusb somewhere else, adjust the path accordingly.

---

## How it works

These devices enumerate as two vendor-specific USB interfaces rather than a standard UVC device:

- **Interface 0** — iAP (Apple Accessory Protocol) handshake
- **Interface 1** — `com.useeplus.protocol`, the actual video stream over bulk transfers

The camera streams JPEG frames over USB bulk transfers, each prefixed with a 12-byte proprietary header (`0xAA 0xBB 0x07 ...`). Frame boundaries are found using standard JPEG SOI/EOI markers (`FF D8` / `FF D9`).

The heavy lifting is done by the [`supercamera`](https://github.com/Revise-Robotics/supercamera-endoscope) Python package, which reverse-engineered this protocol. This repo adds a macOS-compatible live preview on top of it.

See [`endoscope-log.md`](endoscope-log.md) for a full investigation log of how the device was identified and the protocol was discovered.

---

## Known issues

- **`Corrupt JPEG data` warnings** in the terminal — these come from libjpeg and are cosmetic. The preview skips corrupt frames and holds the last good one, so the window stays stable.
- **Segfault on exit** — a cleanup issue in libusb. The script works around it with `os._exit(0)`.
- **Device needs a reset between runs** — if the script crashes hard, the USB interface may be left in a bad state. The script handles this automatically by resetting the device on startup.

---

## License

MIT. See [LICENSE](LICENSE).

The `supercamera` package (MIT) does the USB protocol work.
The `useeplus-linux-driver` repo (GPL-3.0) was used as a reference during reverse engineering — no code from it appears here.
