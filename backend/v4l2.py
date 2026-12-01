"""Linux V4L2 and UVC Extension Unit (UVCIOC_CTRL_QUERY) transport.

Pure Python standard library (ctypes + fcntl). Opens only the V4L2 control
character device and never requests buffers or opens the video/audio stream, so
concurrent capture in OBS, browsers, or conferencing apps is undisturbed.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import os
from pathlib import Path
from typing import Any


OBSBOT_VID = "3564"
OBSBOT_TINY2_PID = "fef8"
OBSBOT_XU_UNIT_ID = 2

# V4L2 capability bits
V4L2_CAP_VIDEO_CAPTURE = 0x00000001
V4L2_CAP_VIDEO_CAPTURE_MPLANE = 0x00001000
V4L2_CAP_DEVICE_CAPS = 0x80000000
V4L2_CAP_CAPTURE_MASK = V4L2_CAP_VIDEO_CAPTURE | V4L2_CAP_VIDEO_CAPTURE_MPLANE

# V4L2 control classes and IDs
V4L2_CTRL_CLASS_USER = 0x00980000
V4L2_CID_USER_BASE = V4L2_CTRL_CLASS_USER | 0x900

V4L2_CTRL_CLASS_CAMERA = 0x009A0000
V4L2_CID_CAMERA_BASE = V4L2_CTRL_CLASS_CAMERA | 0x900

# Standard V4L2 control IDs exposed by OBSBOT Tiny 2
CID_BRIGHTNESS = V4L2_CID_USER_BASE + 0
CID_CONTRAST = V4L2_CID_USER_BASE + 1
CID_SATURATION = V4L2_CID_USER_BASE + 2
CID_HUE = V4L2_CID_USER_BASE + 3
CID_WHITE_BALANCE_AUTO = V4L2_CID_USER_BASE + 12
CID_RED_BALANCE = V4L2_CID_USER_BASE + 14
CID_BLUE_BALANCE = V4L2_CID_USER_BASE + 15
CID_GAIN = V4L2_CID_USER_BASE + 19
CID_POWER_LINE_FREQ = V4L2_CID_USER_BASE + 24
CID_WHITE_BALANCE_TEMP = V4L2_CID_USER_BASE + 26
CID_SHARPNESS = V4L2_CID_USER_BASE + 27
CID_BACKLIGHT_COMP = V4L2_CID_USER_BASE + 28

CID_AUTO_EXPOSURE = V4L2_CID_CAMERA_BASE + 1
CID_EXPOSURE_TIME_ABS = V4L2_CID_CAMERA_BASE + 2
CID_EXPOSURE_DYNAMIC_FPS = V4L2_CID_CAMERA_BASE + 3
CID_PAN_ABSOLUTE = V4L2_CID_CAMERA_BASE + 8
CID_TILT_ABSOLUTE = V4L2_CID_CAMERA_BASE + 9
CID_FOCUS_ABSOLUTE = V4L2_CID_CAMERA_BASE + 10
CID_FOCUS_AUTO = V4L2_CID_CAMERA_BASE + 12
CID_ZOOM_ABSOLUTE = V4L2_CID_CAMERA_BASE + 13

V4L2_CTRL_TYPE_INTEGER = 1
V4L2_CTRL_TYPE_BOOLEAN = 2
V4L2_CTRL_TYPE_MENU = 3
V4L2_CTRL_TYPE_INTEGER64 = 5
V4L2_CTRL_TYPE_INTEGER_MENU = 9

V4L2_CTRL_FLAG_DISABLED = 0x0001
V4L2_CTRL_FLAG_GRABBED = 0x0002
V4L2_CTRL_FLAG_READ_ONLY = 0x0004
V4L2_CTRL_FLAG_INACTIVE = 0x0010
V4L2_CTRL_FLAG_WRITE_ONLY = 0x0040

# UVC XU query constants (linux/usb/video.h)
UVC_SET_CUR = 0x01
UVC_GET_CUR = 0x81
UVC_GET_LEN = 0x85
UVC_GET_INFO = 0x86

# ioctl encoding (Linux generic/x86_64)
_IOC_NRBITS = 8
_IOC_TYPEBITS = 8
_IOC_SIZEBITS = 14
_IOC_NRSHIFT = 0
_IOC_TYPESHIFT = _IOC_NRSHIFT + _IOC_NRBITS
_IOC_SIZESHIFT = _IOC_TYPESHIFT + _IOC_TYPEBITS
_IOC_DIRSHIFT = _IOC_SIZESHIFT + _IOC_SIZEBITS
_IOC_WRITE = 1
_IOC_READ = 2


def _ioc(direction: int, ioc_type: str, nr: int, size: int) -> int:
    return (
        (direction << _IOC_DIRSHIFT)
        | (ord(ioc_type) << _IOC_TYPESHIFT)
        | (nr << _IOC_NRSHIFT)
        | (size << _IOC_SIZESHIFT)
    )


def _ior(ioc_type: str, nr: int, struct_type: type[ctypes.Structure]) -> int:
    return _ioc(_IOC_READ, ioc_type, nr, ctypes.sizeof(struct_type))


def _iowr(ioc_type: str, nr: int, struct_type: type[ctypes.Structure]) -> int:
    return _ioc(_IOC_READ | _IOC_WRITE, ioc_type, nr, ctypes.sizeof(struct_type))


class V4l2Capability(ctypes.Structure):
    _fields_ = [
        ("driver", ctypes.c_char * 16),
        ("card", ctypes.c_char * 32),
        ("bus_info", ctypes.c_char * 32),
        ("version", ctypes.c_uint32),
        ("capabilities", ctypes.c_uint32),
        ("device_caps", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32 * 3),
    ]


class V4l2ExtControlValue(ctypes.Union):
    _pack_ = 1
    _fields_ = [
        ("value", ctypes.c_int32),
        ("value64", ctypes.c_int64),
        ("pointer", ctypes.c_void_p),
    ]


class V4l2ExtControl(ctypes.Structure):
    _pack_ = 1
    _anonymous_ = ("payload",)
    _fields_ = [
        ("id", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
        ("reserved2", ctypes.c_uint32 * 1),
        ("payload", V4l2ExtControlValue),
    ]


class V4l2ExtControls(ctypes.Structure):
    _fields_ = [
        ("which", ctypes.c_uint32),
        ("count", ctypes.c_uint32),
        ("error_idx", ctypes.c_uint32),
        ("request_fd", ctypes.c_int32),
        ("reserved", ctypes.c_uint32 * 1),
        ("controls", ctypes.POINTER(V4l2ExtControl)),
    ]


class V4l2QueryExtCtrl(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_uint32),
        ("type", ctypes.c_uint32),
        ("name", ctypes.c_char * 32),
        ("minimum", ctypes.c_int64),
        ("maximum", ctypes.c_int64),
        ("step", ctypes.c_uint64),
        ("default_value", ctypes.c_int64),
        ("flags", ctypes.c_uint32),
        ("elem_size", ctypes.c_uint32),
        ("elems", ctypes.c_uint32),
        ("nr_of_dims", ctypes.c_uint32),
        ("dims", ctypes.c_uint32 * 4),
        ("reserved", ctypes.c_uint32 * 32),
    ]


class V4l2QueryMenuValue(ctypes.Union):
    _fields_ = [("name", ctypes.c_char * 32), ("value", ctypes.c_int64)]


class V4l2QueryMenu(ctypes.Structure):
    _pack_ = 1
    _anonymous_ = ("item",)
    _fields_ = [
        ("id", ctypes.c_uint32),
        ("index", ctypes.c_uint32),
        ("item", V4l2QueryMenuValue),
        ("reserved", ctypes.c_uint32),
    ]


class UvcXuControlQuery(ctypes.Structure):
    _fields_ = [
        ("unit", ctypes.c_uint8),
        ("selector", ctypes.c_uint8),
        ("query", ctypes.c_uint8),
        ("size", ctypes.c_uint16),
        ("data", ctypes.POINTER(ctypes.c_uint8)),
    ]


VIDIOC_QUERYCAP = _ior("V", 0, V4l2Capability)
VIDIOC_QUERYMENU = _iowr("V", 37, V4l2QueryMenu)
VIDIOC_G_EXT_CTRLS = _iowr("V", 71, V4l2ExtControls)
VIDIOC_S_EXT_CTRLS = _iowr("V", 72, V4l2ExtControls)
VIDIOC_QUERY_EXT_CTRL = _iowr("V", 103, V4l2QueryExtCtrl)
UVCIOC_CTRL_QUERY = _iowr("u", 0x21, UvcXuControlQuery)


IMAGE_CONTROL_IDS: dict[str, int] = {
    "focus_auto": CID_FOCUS_AUTO,
    "focus_absolute": CID_FOCUS_ABSOLUTE,
    "auto_exposure": CID_AUTO_EXPOSURE,
    "exposure_time": CID_EXPOSURE_TIME_ABS,
    "exposure_dynamic_fps": CID_EXPOSURE_DYNAMIC_FPS,
    "backlight_compensation": CID_BACKLIGHT_COMP,
    "power_line_frequency": CID_POWER_LINE_FREQ,
    "white_balance_auto": CID_WHITE_BALANCE_AUTO,
    "white_balance_temperature": CID_WHITE_BALANCE_TEMP,
    "red_balance": CID_RED_BALANCE,
    "blue_balance": CID_BLUE_BALANCE,
    "brightness": CID_BRIGHTNESS,
    "contrast": CID_CONTRAST,
    "saturation": CID_SATURATION,
    "hue": CID_HUE,
    "sharpness": CID_SHARPNESS,
    "gain": CID_GAIN,
}

TYPE_NAMES = {
    V4L2_CTRL_TYPE_INTEGER: "integer",
    V4L2_CTRL_TYPE_BOOLEAN: "boolean",
    V4L2_CTRL_TYPE_MENU: "menu",
    V4L2_CTRL_TYPE_INTEGER64: "integer",
    V4L2_CTRL_TYPE_INTEGER_MENU: "menu",
}


def _read_sysfs_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _find_usb_device_dir(sysfs_device: Path) -> Path | None:
    current = sysfs_device.resolve()
    for _ in range(6):
        if (current / "idVendor").is_file() and (current / "idProduct").is_file():
            return current
        if current.parent == current:
            break
        current = current.parent
    return None


def discover_tiny2() -> dict[str, Any] | None:
    """Locate the first capture-capable OBSBOT Tiny 2 /dev/video* node."""
    v4l_root = Path("/sys/class/video4linux")
    if not v4l_root.is_dir():
        return None

    candidates = sorted(
        (p for p in v4l_root.iterdir() if p.name.startswith("video")),
        key=lambda p: (int(p.name[5:]) if p.name[5:].isdigit() else 9999, p.name),
    )

    for entry in candidates:
        usb_dir = _find_usb_device_dir(entry / "device")
        if usb_dir is None:
            continue
        vid = _read_sysfs_text(usb_dir / "idVendor").lower()
        pid = _read_sysfs_text(usb_dir / "idProduct").lower()
        if vid != OBSBOT_VID or pid != OBSBOT_TINY2_PID:
            continue

        dev_path = f"/dev/{entry.name}"
        try:
            fd = os.open(dev_path, os.O_RDWR | os.O_NONBLOCK)
        except OSError:
            continue

        try:
            cap = V4l2Capability()
            fcntl.ioctl(fd, VIDIOC_QUERYCAP, cap)
            caps = cap.device_caps if (cap.capabilities & V4L2_CAP_DEVICE_CAPS) else cap.capabilities
            if not (caps & V4L2_CAP_CAPTURE_MASK):
                continue
            return {
                "path": dev_path,
                "vid": vid,
                "pid": pid,
                "product": _read_sysfs_text(usb_dir / "product") or "OBSBOT Tiny 2",
                "manufacturer": _read_sysfs_text(usb_dir / "manufacturer") or "Remo Tech Co., Ltd.",
                "card": cap.card.decode("utf-8", errors="ignore").rstrip("\x00"),
                "bus_info": cap.bus_info.decode("utf-8", errors="ignore").rstrip("\x00"),
            }
        except OSError:
            continue
        finally:
            os.close(fd)

    return None


class V4l2Device:
    """Open handle to a single V4L2 video capture control node."""

    def __init__(self, path: str):
        self.path = path
        self.fd: int | None = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def close(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def _require_fd(self) -> int:
        if self.fd is None:
            raise OSError(errno.EBADF, "Device is closed")
        return self.fd

    def query_ctrl(self, ctrl_id: int) -> dict[str, Any] | None:
        fd = self._require_fd()
        q = V4l2QueryExtCtrl()
        q.id = ctrl_id
        try:
            fcntl.ioctl(fd, VIDIOC_QUERY_EXT_CTRL, q)
        except OSError as exc:
            if exc.errno in (errno.EINVAL, errno.ENOTTY):
                return None
            raise

        flags = int(q.flags)
        if flags & V4L2_CTRL_FLAG_DISABLED:
            return None

        ctrl_type = TYPE_NAMES.get(int(q.type), "integer")
        menu: list[dict[str, Any]] = []
        if q.type in (V4L2_CTRL_TYPE_MENU, V4L2_CTRL_TYPE_INTEGER_MENU):
            for idx in range(int(q.minimum), int(q.maximum) + 1):
                m = V4l2QueryMenu()
                m.id = ctrl_id
                m.index = idx
                try:
                    fcntl.ioctl(fd, VIDIOC_QUERYMENU, m)
                except OSError:
                    continue
                label = (
                    str(m.value)
                    if q.type == V4L2_CTRL_TYPE_INTEGER_MENU
                    else m.name.decode("utf-8", errors="ignore").rstrip("\x00")
                )
                menu.append({"value": idx, "label": label})

        value = None
        if not (flags & V4L2_CTRL_FLAG_WRITE_ONLY):
            try:
                value = self.get_ctrls([ctrl_id])[ctrl_id]
            except OSError:
                value = None

        return {
            "id": ctrl_id,
            "type": ctrl_type,
            "label": q.name.decode("utf-8", errors="ignore").rstrip("\x00"),
            "min": int(q.minimum),
            "max": int(q.maximum),
            "step": max(1, int(q.step)),
            "default": int(q.default_value),
            "value": value,
            "inactive": bool(flags & V4L2_CTRL_FLAG_INACTIVE),
            "readonly": bool(flags & (V4L2_CTRL_FLAG_READ_ONLY | V4L2_CTRL_FLAG_GRABBED)),
            "menu": menu,
        }

    def get_ctrls(self, ctrl_ids: list[int]) -> dict[int, int]:
        fd = self._require_fd()
        if not ctrl_ids:
            return {}
        arr = (V4l2ExtControl * len(ctrl_ids))()
        for i, cid in enumerate(ctrl_ids):
            arr[i].id = cid
        ctrls = V4l2ExtControls()
        ctrls.which = 0
        ctrls.count = len(ctrl_ids)
        ctrls.controls = ctypes.cast(arr, ctypes.POINTER(V4l2ExtControl))
        fcntl.ioctl(fd, VIDIOC_G_EXT_CTRLS, ctrls)
        return {ctrl_ids[i]: int(arr[i].value) for i in range(len(ctrl_ids))}

    def set_ctrls(self, values: dict[int, int]) -> None:
        fd = self._require_fd()
        if not values:
            return
        items = list(values.items())
        arr = (V4l2ExtControl * len(items))()
        for i, (cid, val) in enumerate(items):
            arr[i].id = cid
            arr[i].value = int(val)
        ctrls = V4l2ExtControls()
        ctrls.which = 0
        ctrls.count = len(items)
        ctrls.controls = ctypes.cast(arr, ctypes.POINTER(V4l2ExtControl))
        fcntl.ioctl(fd, VIDIOC_S_EXT_CTRLS, ctrls)

    def xu_get_cur(self, selector: int, size: int = 60, unit: int = OBSBOT_XU_UNIT_ID) -> bytes:
        fd = self._require_fd()
        buf = (ctypes.c_uint8 * size)()
        query = UvcXuControlQuery(
            unit=unit,
            selector=selector,
            query=UVC_GET_CUR,
            size=size,
            data=ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint8)),
        )
        fcntl.ioctl(fd, UVCIOC_CTRL_QUERY, query)
        return bytes(buf)

    def xu_set_cur(self, selector: int, payload: bytes, unit: int = OBSBOT_XU_UNIT_ID) -> None:
        fd = self._require_fd()
        buf = (ctypes.c_uint8 * len(payload)).from_buffer_copy(payload)
        query = UvcXuControlQuery(
            unit=unit,
            selector=selector,
            query=UVC_SET_CUR,
            size=len(payload),
            data=ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint8)),
        )
        fcntl.ioctl(fd, UVCIOC_CTRL_QUERY, query)
