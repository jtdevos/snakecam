import os
import sys
import time
os.environ["OPENCV_LOG_LEVEL"] = "SILENT"
import cv2
import numpy as np
import usb.core
import usb.backend.libusb1
import supercamera

backend = usb.backend.libusb1.get_backend(
    find_library=lambda x: "/opt/homebrew/lib/libusb-1.0.dylib"
)

# Reset the device to clear any stale USB state from a previous run
raw = usb.core.find(idVendor=0x2CE3, idProduct=0x3828, backend=backend)
if raw is None:
    print("No supercamera device found.")
    sys.exit(1)

try:
    raw.reset()
    time.sleep(1.0)
except Exception as e:
    print(f"Reset warning: {e}")

devices = supercamera.list_devices()
print(f"Found: {devices[0]}")
cam = supercamera.Camera()

print("Streaming — press Q in the preview window to quit.")

last_good_frame = None

while True:
    jpeg = cam.read_jpeg()
    if jpeg and supercamera.is_valid_jpeg(jpeg):
        decoded = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if decoded is not None:
            last_good_frame = decoded

    if last_good_frame is not None:
        cv2.imshow("Endoscope", last_good_frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cv2.destroyAllWindows()
os._exit(0)  # skip cleanup to avoid segfault in libusb
