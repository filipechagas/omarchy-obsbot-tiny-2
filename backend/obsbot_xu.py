"""OBSBOT Tiny 2 UVC Extension Unit (XU) wire protocol codec.

Implements the two Tiny 2 vendor channels over UVC Extension Unit 2:
  1. Selector 6 raw 60-byte status snapshot (GET_CUR) & uvcExt writes (SET_CUR):
     AI mode & framing, FOV, HDR, Face AE.
  2. Selector 2 framed V3 commands (60-byte CRC-16/USB frames):
     Sleep/wake, tracking speed, recenter, reset-to-initial-pose, Tiny 2
     exposure control, and hardware preset recall/save/update/delete.
  3. Selectors 12 & 13 flat preset list/cursor reads.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import struct
from typing import Any


XU_FRAME_SIZE = 60
XU_SEL_V3 = 2
XU_SEL_STATUS = 6
XU_SEL_PRESET_LIST = 12
XU_SEL_PRESET_ENTRY = 13

FRAME_MAGIC = 0xAA
FLAGS_SET = 0x25
FLAGS_GET = 0x01
SENDER_HOST = 0x0A

RECV_CAMERA = 0x02
RECV_GIMBAL = 0x03
RECV_AI = 0x04

# V3 wire commands (16-bit LE)
CMD_SET_DEV_STATUS = 0xA0C2       # Camera: wake(0) / sleep(1)
CMD_GET_EXPOSURE_TINY2 = 0x2942   # Camera: GET [mode:u8][value:u32le]
CMD_SET_EXPOSURE_TINY2 = 0x2982   # Camera: SET [mode:u8][value:u32le]
CMD_GET_EXPOSURE_RANGE = 0x29C2   # Camera: GET [mode:u8][min:u32][max:u32][cur:u32]
CMD_GIM_SET_MOTOR = 0x00C3        # Gimbal: mechanical recenter (6 zero bytes)
CMD_AI_SET_TRACK_MODE = 0x0CC4    # AI: tracking speed 0=standard, 2=motion
CMD_AI_TRG_GIM_BOOT_POS = 0x3904  # AI: reset to configured initial pose
CMD_AI_PRESET_ADD = 0x3944        # AI: create preset in empty slot
CMD_AI_PRESET_DELETE = 0x3984     # AI: delete preset slot
CMD_AI_PRESET_RECALL = 0x39C4     # AI: recall preset slot
CMD_AI_PRESET_UPDATE = 0x3E04     # AI: update occupied preset slot

# Selector-6 status byte offsets
STATUS_OFF_SLEEP = 0x02
STATUS_OFF_ZOOM_PCT = 0x04
STATUS_OFF_HDR = 0x06
STATUS_OFF_FACE_AE = 0x07
STATUS_OFF_FOV = 0x11
STATUS_OFF_AI_M = 0x18
STATUS_OFF_AI_N = 0x1C
STATUS_OFF_TRACK_SPEED = 0x24

# AI mode mapping: semantic id -> (work_mode, framing_submode)
AI_MODES: dict[str, tuple[int, int]] = {
    "none": (0, 0),
    "normal": (2, 0),
    "upper-body": (2, 1),
    "close-up": (2, 2),
    "headless": (2, 3),
    "lower-body": (2, 4),
    "group": (1, 0),
    "hand": (3, 0),
    "whiteboard": (4, 0),
    "desk": (5, 0),
}

AI_STATUS_TABLE: dict[tuple[int, int], str] = {v: k for k, v in AI_MODES.items()}

FOV_VALUES: dict[str, int] = {
    "wide": 0,
    "medium": 1,
    "narrow": 2,
}

FOV_STATUS_TABLE: dict[int, str] = {
    0: "wide",
    1: "medium",
    2: "narrow",
    3: "custom",
}

TRACK_SPEED_VALUES: dict[str, int] = {
    "standard": 0,
    "motion": 2,
}

TRACK_SPEED_STATUS_TABLE: dict[int, str] = {
    0: "standard",
    2: "motion",
}


def crc16_usb(data: bytes) -> int:
    """CRC-16/USB: poly 0xA001 (reflected), init 0xFFFF, xorout 0xFFFF."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return (crc ^ 0xFFFF) & 0xFFFF


def build_v3_frame(
    *,
    seq: int,
    cmd: int,
    receiver: int,
    payload: bytes = b"",
    flags: int = FLAGS_SET,
    sender: int = SENDER_HOST,
) -> bytes:
    """Build a 60-byte zero-padded OBSBOT V3 frame."""
    if len(payload) > XU_FRAME_SIZE - 16:
        raise ValueError(f"V3 payload too large: {len(payload)} bytes")

    frame = bytearray(XU_FRAME_SIZE)
    frame[0] = FRAME_MAGIC
    frame[1] = flags & 0xFF
    struct.pack_into("<HH", frame, 2, seq & 0xFFFF, 12)
    frame[8] = sender & 0xFF
    frame[9] = receiver & 0xFF
    struct.pack_into("<H", frame, 10, cmd & 0xFFFF)
    hdr_crc = crc16_usb(bytes(frame[0:12]))
    struct.pack_into("<H", frame, 6, hdr_crc)

    if payload:
        len2 = len(payload)
        struct.pack_into("<H", frame, 12, len2)
        frame[16 : 16 + len2] = payload
        seg_crc = crc16_usb(bytes(frame[12 : 16 + len2]))
        struct.pack_into("<H", frame, 14, seg_crc)

    return bytes(frame)


@dataclass(frozen=True)
class ParsedV3Frame:
    flags: int
    seq: int
    sender: int
    receiver: int
    cmd: int
    payload: bytes


def parse_v3_frame(buf: bytes) -> ParsedV3Frame | None:
    """Parse and validate a 60-byte OBSBOT V3 frame; returns None if invalid."""
    if len(buf) < 12 or buf[0] != FRAME_MAGIC:
        return None

    hdr = bytearray(buf[0:12])
    hdr[6] = 0
    hdr[7] = 0
    got_hdr_crc = struct.unpack_from("<H", buf, 6)[0]
    if got_hdr_crc != crc16_usb(bytes(hdr)):
        return None

    flags = buf[1]
    seq = struct.unpack_from("<H", buf, 2)[0]
    sender = buf[8]
    receiver = buf[9]
    cmd = struct.unpack_from("<H", buf, 10)[0]

    payload = b""
    if len(buf) >= 16:
        len2 = struct.unpack_from("<H", buf, 12)[0]
        if len2 > 0:
            end = 16 + len2
            if end > len(buf):
                return None
            seg = bytearray(buf[12:end])
            seg[2] = 0
            seg[3] = 0
            got_seg_crc = struct.unpack_from("<H", buf, 14)[0]
            if got_seg_crc != crc16_usb(bytes(seg)):
                return None
            payload = bytes(buf[16:end])

    return ParsedV3Frame(
        flags=flags,
        seq=seq,
        sender=sender,
        receiver=receiver,
        cmd=cmd,
        payload=payload,
    )


# --- Selector 6 raw writes (uvcExt) ---

def _uvc_ext(tag: int, values: bytes) -> bytes:
    buf = bytearray(XU_FRAME_SIZE)
    buf[0] = tag & 0xFF
    buf[1] = len(values) & 0xFF
    buf[2 : 2 + len(values)] = values
    return bytes(buf)


def encode_hdr(enabled: bool) -> bytes:
    return _uvc_ext(0x01, bytes([1 if enabled else 0]))


def encode_face_ae(enabled: bool) -> bytes:
    return _uvc_ext(0x03, bytes([1 if enabled else 0]))


def encode_fov(fov: str) -> bytes:
    if fov not in FOV_VALUES:
        raise ValueError(f"Unsupported FOV: {fov}")
    return _uvc_ext(0x04, bytes([FOV_VALUES[fov]]))


def encode_ai_mode(mode: str) -> bytes:
    if mode not in AI_MODES:
        raise ValueError(f"Unsupported AI mode: {mode}")
    work, framing = AI_MODES[mode]
    return _uvc_ext(0x16, bytes([work, framing]))


# --- Selector 6 status decoder ---

def decode_status(block: bytes) -> dict[str, Any]:
    if len(block) <= STATUS_OFF_TRACK_SPEED:
        raise ValueError(f"Status block too short: {len(block)}")
    if not any(block):
        raise ValueError("Status block is all zeros")

    m = block[STATUS_OFF_AI_M]
    n = block[STATUS_OFF_AI_N]
    return {
        "awake": block[STATUS_OFF_SLEEP] == 0,
        "hdr": block[STATUS_OFF_HDR] != 0,
        "face_ae": block[STATUS_OFF_FACE_AE] == 1,
        "fov": FOV_STATUS_TABLE.get(block[STATUS_OFF_FOV], "unknown"),
        "zoom_pct": int(block[STATUS_OFF_ZOOM_PCT]),
        "ai_mode": AI_STATUS_TABLE.get((m, n), "transitioning"),
        "ai_raw": [int(m), int(n)],
        "track_speed": TRACK_SPEED_STATUS_TABLE.get(block[STATUS_OFF_TRACK_SPEED], "unknown"),
    }


# --- Selector 2 V3 command encoders ---

def encode_power(seq: int, awake: bool) -> bytes:
    return build_v3_frame(
        seq=seq,
        cmd=CMD_SET_DEV_STATUS,
        receiver=RECV_CAMERA,
        payload=bytes([0 if awake else 1, 0, 0, 0]),
    )


def encode_track_speed(seq: int, speed: str) -> bytes:
    if speed not in TRACK_SPEED_VALUES:
        raise ValueError(f"Unsupported tracking speed: {speed}")
    return build_v3_frame(
        seq=seq,
        cmd=CMD_AI_SET_TRACK_MODE,
        receiver=RECV_AI,
        payload=bytes([TRACK_SPEED_VALUES[speed]]),
    )


def encode_recenter(seq: int) -> bytes:
    return build_v3_frame(
        seq=seq,
        cmd=CMD_GIM_SET_MOTOR,
        receiver=RECV_GIMBAL,
        payload=bytes(6),
    )


def encode_reset_initial_pose(seq: int) -> bytes:
    return build_v3_frame(
        seq=seq,
        cmd=CMD_AI_TRG_GIM_BOOT_POS,
        receiver=RECV_AI,
        payload=b"",
    )


def encode_get_exposure(seq: int) -> bytes:
    return build_v3_frame(
        seq=seq,
        cmd=CMD_GET_EXPOSURE_TINY2,
        receiver=RECV_CAMERA,
        payload=b"",
        flags=FLAGS_GET,
    )


def encode_set_exposure(seq: int, manual: bool, value: int) -> bytes:
    clamped = max(1, min(2500, int(value)))
    payload = struct.pack("<BI", 1 if manual else 0, clamped)
    return build_v3_frame(
        seq=seq,
        cmd=CMD_SET_EXPOSURE_TINY2,
        receiver=RECV_CAMERA,
        payload=payload,
    )


def decode_exposure_reply(payload: bytes) -> dict[str, Any] | None:
    if len(payload) < 5:
        return None
    mode_byte, val = struct.unpack_from("<BI", payload, 0)
    # Device reports 1 = manual, 2 = auto (0 is written for auto).
    return {
        "manual": mode_byte == 1,
        "mode_raw": int(mode_byte),
        "value": int(val),
    }


# --- Hardware presets (slots 1..3) ---

def _validate_slot(slot: int) -> int:
    if slot not in (1, 2, 3):
        raise ValueError(f"Preset slot must be 1, 2, or 3 (got {slot})")
    return slot - 1


def encode_preset_add(seq: int, slot: int, pan_deg: float, pitch_deg: float, zoom_ratio: float) -> bytes:
    idx = _validate_slot(slot)
    payload = struct.pack("<Ifffff", idx, float(pan_deg), float(pitch_deg), 0.0, float(zoom_ratio), -1000.0)
    return build_v3_frame(seq=seq, cmd=CMD_AI_PRESET_ADD, receiver=RECV_AI, payload=payload)


def encode_preset_update(seq: int, slot: int, pan_deg: float, pitch_deg: float, zoom_ratio: float) -> bytes:
    idx = _validate_slot(slot)
    payload = struct.pack("<Ifffff", idx, float(pan_deg), float(pitch_deg), 0.0, float(zoom_ratio), -1000.0)
    return build_v3_frame(seq=seq, cmd=CMD_AI_PRESET_UPDATE, receiver=RECV_AI, payload=payload)


def encode_preset_recall(seq: int, slot: int) -> bytes:
    idx = _validate_slot(slot)
    payload = struct.pack("<Iffff", idx, 1.0, 1.0, 1.0, 1.0)
    return build_v3_frame(seq=seq, cmd=CMD_AI_PRESET_RECALL, receiver=RECV_AI, payload=payload)


def encode_preset_delete(seq: int, slot: int) -> bytes:
    idx = _validate_slot(slot)
    payload = struct.pack("<I", idx)
    return build_v3_frame(seq=seq, cmd=CMD_AI_PRESET_DELETE, receiver=RECV_AI, payload=payload)


def preset_list_plausible(block: bytes) -> tuple[bool, list[int]]:
    """Validate raw selector-12 block before echoing it back to reset cursor."""
    if not block or not any(block):
        return False, []
    count = block[0]
    if count > 3 or len(block) < 1 + count:
        return False, []
    slots = [int(block[1 + i]) for i in range(count)]
    if any(s not in (0, 1, 2) for s in slots):
        return False, []
    return True, [s + 1 for s in slots]


def decode_preset_entry(block: bytes) -> dict[str, Any] | None:
    """Decode a selector-13 preset entry; returns None on cursor-end or invalid."""
    if len(block) < 10:
        return None
    if block[0] == 0x02:
        return None
    if not any(block[:10]):
        return None
    slot_idx = block[1]
    if slot_idx > 2:
        return None

    pitch_deg = struct.unpack_from("<h", block, 4)[0] / 100.0
    yaw_deg = struct.unpack_from("<h", block, 6)[0] / 100.0
    zoom_ratio = block[8] / 100.0

    raw_name = block[10:]
    nul = raw_name.find(0)
    if nul != -1:
        raw_name = raw_name[:nul]
    name = ""
    if raw_name:
        try:
            decoded = base64.b64decode(raw_name.decode("ascii"), validate=False)
            name = decoded.decode("utf-8", errors="ignore").strip("\x00 ").strip()
        except Exception:
            name = ""

    return {
        "slot": int(slot_idx) + 1,
        "occupied": True,
        "name": name or f"Preset {int(slot_idx) + 1}",
        "pan_deg": round(yaw_deg, 1),
        "tilt_deg": round(-pitch_deg, 1),
        "zoom": round(zoom_ratio, 2),
    }
