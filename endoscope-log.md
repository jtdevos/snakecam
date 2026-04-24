# Endoscope Investigation Log

Cheap USB-C endoscope purchased from Amazon. Goal: identify the device and capture images/video from it on macOS without official drivers.

---

## Step 1: Identify the Device

### List all connected USB devices

```sh
system_profiler SPUSBDataType
```

**Result:** No output — the device may not have been recognized as a standard USB device, or it appeared but returned nothing meaningful.

---

### Check for video/camera devices

```sh
ls /dev/video* /dev/av*
system_profiler SPCameraDataType
```

**Result:**
- No `/dev/video*` or `/dev/av*` devices found.
- Only the built-in MacBook Neo Camera was listed under `SPCameraDataType`.

**Interpretation:** macOS did not automatically enumerate the endoscope as a UVC (USB Video Class) camera. It may still be connected as a different device class (e.g., USB audio, HID, or a vendor-specific class).

---

---

## Step 2: Deep USB Device Tree Scan

### Dump full USB registry with vendor/product IDs

```sh
ioreg -p IOUSB -l -w 0
```

**Result:** Found the endoscope!

| Field | Value |
|---|---|
| USB Vendor Name | `Geek szitman` |
| USB Product Name | `supercamera` |
| idVendor | `11491` (0x2CE3) |
| idProduct | `14376` (0x3828) |

**Interpretation:** The device is recognized at the USB level but not as a UVC camera — that's why it didn't show up in `SPCameraDataType`. We now have its vendor/product ID to look up the device class.

---

## Step 3: Check AVFoundation (macOS camera framework)

```sh
ffmpeg -f avfoundation -list_devices true -i ""
```

**Result:** Only the built-in MacBook Neo Camera appeared. The endoscope is **not** exposed as an AVFoundation video device.

**Interpretation:** macOS is not loading a UVC driver for this device. It may be using a vendor-specific USB class rather than the standard UVC class, or it may need a different approach to access the video stream.

---

---

## Step 4: USB Interface Class Deep Dive

```sh
ioreg -r -c IOUSBHostInterface -l -w 0
```

**Key findings for the supercamera device:**

| Interface | bInterfaceClass | kUSBString | Notes |
|---|---|---|---|
| 0 | 255 (vendor-specific) | `iAP Interface` | Apple iAP (iPod Accessory Protocol) |
| 1 | 255 (vendor-specific) | `com.useeplus.protocol` | Custom vendor protocol |

- `bDeviceClass = 239` (0xEF): "Miscellaneous" — uses Interface Association Descriptor
- `bInterfaceClass = 255` on both interfaces means **no standard UVC driver** — that's why macOS won't show it as a camera
- `SupportsIAP = Yes` — device claims Apple MFi accessory support
- **`com.useeplus.protocol`** is the smoking gun: this device uses a proprietary app called "eSeeplus" / "useeplus"

**Interpretation:** This is not a UVC camera. It communicates via a custom binary protocol over USB. To capture video, we either need to:
1. Find and reverse-engineer the `useeplus` protocol
2. Find an existing open-source implementation
3. Use the official companion app (likely iOS/Android "eSeeplus")

---

## Step 5: Check for Companion App on This Machine

```sh
find /Applications -iname "*usee*" -o -iname "*esee*"
mdfind "com.useeplus"
```

**Result:** Not installed on this Mac.

---

---

## Step 5: Enumerate Endpoints with pyusb

Set up a virtualenv and installed pyusb + libusb:

```sh
python3 -m venv .venv
.venv/bin/pip install pyusb
# libusb already installed via homebrew at /opt/homebrew/lib/libusb-1.0.dylib
```

```python
import usb.backend.libusb1
backend = usb.backend.libusb1.get_backend(find_library=lambda x: '/opt/homebrew/lib/libusb-1.0.dylib')
dev = usb.core.find(idVendor=0x2CE3, idProduct=0x3828, backend=backend)
```

**Full endpoint map:**

| Interface | Alt | Class | SubClass | Protocol | Endpoint | Direction | Type | MaxPkt |
|---|---|---|---|---|---|---|---|---|
| 0 (iAP) | 0 | 0xFF | 0xF0 | 0x00 | 0x82 | IN | Bulk | 512 |
| 0 (iAP) | 0 | 0xFF | 0xF0 | 0x00 | 0x02 | OUT | Bulk | 512 |
| 1 (useeplus) | 0 | 0xFF | 0xF0 | 0x01 | *(none)* | — | — | — |
| 1 (useeplus) | 1 | 0xFF | 0xF0 | 0x01 | 0x81 | IN | Bulk | 512 |
| 1 (useeplus) | 1 | 0xFF | 0xF0 | 0x01 | 0x01 | OUT | Bulk | 512 |

**Key observations:**
- All endpoints are **bulk** (attr=0x02), not isochronous — video is sent over bulk transfers using a custom framing protocol
- Interface 1 alt=0 has no endpoints; alt=1 activates the IN/OUT pair — device must be switched to alt=1 to stream
- `accessoryd` (macOS) has claimed Interface 0 (iAP), but Interface 1 is free

---

## Step 6: Attempt Raw Read

```python
dev.set_configuration()
dev.set_interface_altsetting(interface=1, alternate_setting=1)
data = dev.read(0x81, 512, timeout=3000)
```

**Result:** Timed out — no data came back.

**Interpretation:** The device almost certainly needs an initialization/handshake command sent to endpoint 0x01 (OUT) before it starts streaming on 0x81 (IN). We need to figure out what that command looks like.

---

---

## Decision Point: Research Before Probing

Rather than blind-probing the device, we searched for existing reverse engineering work first.

---

## Step 7: Web Research — Prior Art Found

**Search terms:** `com.useeplus.protocol USB camera Linux driver`, `useeplus protocol reverse engineering USB endoscope`

### Findings

- **[MAkcanca/useeplus-linux-driver](https://github.com/MAkcanca/useeplus-linux-driver)** — A Linux kernel driver and detailed writeup reverse-engineering the exact device (2ce3:3828). Key protocol details:
  - **Init command:** Send `0xBB 0xAA 0x05 0x00 0x00` to endpoint 0x01 (OUT) to trigger streaming
  - **Packet header:** Each bulk packet starts with `0xAA 0xBB 0x07` (12-byte header total)
  - **Payload:** JPEG image data, potentially spanning multiple packets
  - **Frame boundaries:** Detected via standard JPEG markers — SOI `FF D8` and EOI `FF D9`

- **[supercamera on PyPI](https://libraries.io/pypi/supercamera)** — A Python package wrapping the above protocol. API mimics OpenCV's `VideoCapture`:
  - `supercamera.list_devices()` — enumerate connected cameras
  - `Camera()` — open a camera context
  - `cam.read_jpeg()` — returns raw JPEG bytes
  - `cam.read()` — returns numpy/BGR array (requires opencv extra)
  - Supports devices 2ce3:3828 and 0329:2022

---

## Step 8: Install and Test supercamera

```sh
.venv/bin/pip install supercamera
```

### List devices
```python
import supercamera
supercamera.list_devices()
# → [CameraInfo(2ce3:3828 serial='<redacted>' bus=0 addr=2)]
```

Device detected immediately.

### Capture a frame
```python
cam = supercamera.Camera()
jpeg = cam.read_jpeg()
with open('frame.jpg', 'wb') as f:
    f.write(jpeg)
```

**Result:** `frame.jpg` — valid JPEG, 640x480, 7268 bytes. **It works.**

The process segfaulted on exit (exit code 139) but the frame was captured successfully first. This is a known rough edge of the package — the crash happens during cleanup, not during capture.

---

---

## Step 9: Live Preview with OpenCV

### Setup
```sh
.venv/bin/pip install opencv-python  # also installs numpy
```

### Key issues encountered and fixes

**Segfault on exit:** The supercamera library segfaults in libusb cleanup. Fixed with `os._exit(0)` to bypass Python's shutdown sequence entirely.

**Device in bad state on restart:** After a crash, macOS's `accessoryd` reclaims the iAP interface. Fixed by resetting the USB device before calling `Camera()`:
```python
raw = usb.core.find(idVendor=0x2CE3, idProduct=0x3828, backend=backend)
raw.reset()
time.sleep(1.0)
```

**Flickering:** Corrupt/partial frames were being dropped, leaving the window blank momentarily. Fixed by holding the last good frame:
```python
last_good_frame = None
while True:
    jpeg = cam.read_jpeg()
    if jpeg and supercamera.is_valid_jpeg(jpeg):
        decoded = cv2.imdecode(...)
        if decoded is not None:
            last_good_frame = decoded
    if last_good_frame is not None:
        cv2.imshow("Endoscope", last_good_frame)
```

**Corrupt JPEG warnings in terminal:** libjpeg writes directly to stderr — bypasses Python logging and `OPENCV_LOG_LEVEL`. Cosmetic only; does not affect the video.

### Result
`preview.py` — live 640×480 preview, flicker-free, press Q to quit. Run with:
```sh
DYLD_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python3 preview.py
```

---

## Current State

Working live preview. Potential next improvements:
- Silence libjpeg stderr warnings with a low-level fd redirect
- Add frame capture hotkey (e.g. press S to save a snapshot)
- Explore higher resolutions or frame rate tuning
- Package as a proper macOS app
