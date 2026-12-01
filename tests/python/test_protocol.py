"""Unit tests for the OBSBOT Tiny 2 V4L2 and UVC Extension Unit codec."""

from __future__ import annotations

import base64
import ctypes
import struct
import unittest

from backend import obsbot_xu as xu
from backend import v4l2


class TestProtocolCodec(unittest.TestCase):
    def test_crc16_usb_known_vector(self) -> None:
        self.assertEqual(xu.crc16_usb(b"123456789"), 0xB4C8)

    def test_v3_frame_roundtrip_with_payload(self) -> None:
        frame = xu.encode_power(seq=42, awake=False)
        self.assertEqual(len(frame), xu.XU_FRAME_SIZE)
        parsed = xu.parse_v3_frame(frame)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.flags, xu.FLAGS_SET)
        self.assertEqual(parsed.seq, 42)
        self.assertEqual(parsed.sender, xu.SENDER_HOST)
        self.assertEqual(parsed.receiver, xu.RECV_CAMERA)
        self.assertEqual(parsed.cmd, xu.CMD_SET_DEV_STATUS)
        self.assertEqual(parsed.payload, bytes([1, 0, 0, 0]))

    def test_v3_frame_roundtrip_header_only_get(self) -> None:
        frame = xu.encode_get_exposure(seq=7)
        parsed = xu.parse_v3_frame(frame)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.flags, xu.FLAGS_GET)
        self.assertEqual(parsed.seq, 7)
        self.assertEqual(parsed.cmd, xu.CMD_GET_EXPOSURE_TINY2)
        self.assertEqual(parsed.payload, b"")

    def test_v3_frame_rejects_corrupted_crc(self) -> None:
        frame = bytearray(xu.encode_track_speed(seq=9, speed="motion"))
        frame[16] ^= 0xFF
        self.assertIsNone(xu.parse_v3_frame(bytes(frame)))

    def test_selector6_encoders(self) -> None:
        hdr_on = xu.encode_hdr(True)
        self.assertEqual(len(hdr_on), 60)
        self.assertEqual(hdr_on[:3], bytes([0x01, 0x01, 0x01]))

        fov_narrow = xu.encode_fov("narrow")
        self.assertEqual(fov_narrow[:3], bytes([0x04, 0x01, 0x02]))

        ai_upper = xu.encode_ai_mode("upper-body")
        self.assertEqual(ai_upper[:4], bytes([0x16, 0x02, 0x02, 0x01]))

        ai_desk = xu.encode_ai_mode("desk")
        self.assertEqual(ai_desk[:4], bytes([0x16, 0x02, 0x05, 0x00]))

    def test_decode_status(self) -> None:
        block = bytearray(60)
        block[xu.STATUS_OFF_SLEEP] = 0
        block[xu.STATUS_OFF_HDR] = 1
        block[xu.STATUS_OFF_FACE_AE] = 1
        block[xu.STATUS_OFF_FOV] = 1
        block[xu.STATUS_OFF_ZOOM_PCT] = 45
        block[xu.STATUS_OFF_AI_M] = 2
        block[xu.STATUS_OFF_AI_N] = 2
        block[xu.STATUS_OFF_TRACK_SPEED] = 2

        status = xu.decode_status(bytes(block))
        self.assertTrue(status["awake"])
        self.assertTrue(status["hdr"])
        self.assertTrue(status["face_ae"])
        self.assertEqual(status["fov"], "medium")
        self.assertEqual(status["zoom_pct"], 45)
        self.assertEqual(status["ai_mode"], "close-up")
        self.assertEqual(status["track_speed"], "motion")

    def test_decode_status_transient_mode_maps_to_transitioning(self) -> None:
        block = bytearray(60)
        block[xu.STATUS_OFF_AI_M] = 6
        block[xu.STATUS_OFF_AI_N] = 0
        status = xu.decode_status(bytes(block))
        self.assertEqual(status["ai_mode"], "transitioning")

    def test_preset_list_and_entry_decode(self) -> None:
        self.assertEqual(xu.preset_list_plausible(bytes(60)), (False, []))

        sel12 = bytearray(60)
        sel12[0] = 2
        sel12[1] = 0
        sel12[2] = 2
        self.assertEqual(xu.preset_list_plausible(bytes(sel12)), (True, [1, 3]))

        entry = bytearray(60)
        entry[0] = 0x00
        entry[1] = 2  # slot 3
        struct.pack_into("<h", entry, 4, -1500)  # pitch -15.0 deg -> tilt +15.0 deg
        struct.pack_into("<h", entry, 6, 2500)   # yaw +25.0 deg
        entry[8] = 150                           # 1.5x zoom
        b64 = base64.b64encode(b"Desk Close").decode("ascii").encode("ascii")
        entry[10 : 10 + len(b64)] = b64

        decoded = xu.decode_preset_entry(bytes(entry))
        self.assertIsNotNone(decoded)
        assert decoded is not None
        self.assertEqual(decoded["slot"], 3)
        self.assertEqual(decoded["name"], "Desk Close")
        self.assertEqual(decoded["pan_deg"], 25.0)
        self.assertEqual(decoded["tilt_deg"], 15.0)
        self.assertEqual(decoded["zoom"], 1.5)

    def test_preset_encoders(self) -> None:
        recall = xu.parse_v3_frame(xu.encode_preset_recall(seq=11, slot=2))
        assert recall is not None
        self.assertEqual(recall.cmd, xu.CMD_AI_PRESET_RECALL)
        slot_idx, f1, f2, f3, f4 = struct.unpack("<Iffff", recall.payload)
        self.assertEqual(slot_idx, 1)
        self.assertEqual((f1, f2, f3, f4), (1.0, 1.0, 1.0, 1.0))

        add = xu.parse_v3_frame(xu.encode_preset_add(seq=12, slot=1, pan_deg=10.0, pitch_deg=-5.0, zoom_ratio=2.0))
        assert add is not None
        self.assertEqual(add.cmd, xu.CMD_AI_PRESET_ADD)
        idx, pan, pitch, roll, zoom, sentinel = struct.unpack("<Ifffff", add.payload)
        self.assertEqual((idx, pan, pitch, roll, zoom, sentinel), (0, 10.0, -5.0, 0.0, 2.0, -1000.0))

    def test_v4l2_struct_sizes_x86_64(self) -> None:
        self.assertEqual(ctypes.sizeof(v4l2.V4l2Capability), 104)
        self.assertEqual(ctypes.sizeof(v4l2.V4l2ExtControl), 20)
        self.assertEqual(ctypes.sizeof(v4l2.V4l2ExtControls), 32)
        self.assertEqual(ctypes.sizeof(v4l2.V4l2QueryExtCtrl), 232)
        self.assertEqual(ctypes.sizeof(v4l2.V4l2QueryMenu), 44)
        self.assertEqual(ctypes.sizeof(v4l2.UvcXuControlQuery), 16)


if __name__ == "__main__":
    unittest.main()
