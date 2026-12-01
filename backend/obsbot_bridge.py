#!/usr/bin/env python3
"""Long-lived JSON-lines camera bridge for the Omarchy OBSBOT Tiny 2 plugin.

Reads one JSON request per line from stdin and emits JSON events to stdout:
  {"type": "state", "state": {...}}
  {"type": "result", "id": "...", "ok": true|false, "error": "..."}

Can also be invoked with `--snapshot` to print the current camera state once.
"""

from __future__ import annotations

import errno
import json
import sys
import time
from typing import Any

try:
    from . import obsbot_xu as xu
    from . import v4l2
except ImportError:
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from backend import obsbot_xu as xu
    from backend import v4l2


ARCSEC_PER_DEG = 3600


class Tiny2Controller:
    """Serialized controller for a single OBSBOT Tiny 2."""

    def __init__(self) -> None:
        self.dev: v4l2.V4l2Device | None = None
        self.device_info: dict[str, Any] | None = None
        self._seq: int = 1
        self._revision: int = 0
        self._last_error: str | None = None
        self._desk_active: bool = False
        self._cached_presets: list[dict[str, Any]] = self._empty_presets()

    def _next_seq(self) -> int:
        seq = self._seq
        self._seq = (self._seq + 1) & 0xFFFF
        if self._seq == 0:
            self._seq = 1
        return seq

    @staticmethod
    def _empty_presets() -> list[dict[str, Any]]:
        return [
            {"slot": s, "occupied": False, "name": f"Preset {s}", "pan_deg": 0.0, "tilt_deg": 0.0, "zoom": 1.0}
            for s in (1, 2, 3)
        ]

    def close(self) -> None:
        if self.dev is not None:
            self.dev.close()
            self.dev = None
        self.device_info = None

    def ensure_connected(self) -> bool:
        if self.dev is not None:
            return True
        info = v4l2.discover_tiny2()
        if info is None:
            self.device_info = None
            return False
        try:
            self.dev = v4l2.V4l2Device(info["path"])
            self.device_info = info
            self._last_error = None
            return True
        except OSError as exc:
            self._last_error = str(exc)
            self.close()
            return False

    def _handle_io_error(self, exc: OSError) -> None:
        if exc.errno in (errno.ENODEV, errno.EBADF, errno.EIO, errno.ENXIO, errno.ESHUTDOWN):
            self.close()
        self._last_error = exc.strerror or str(exc)

    def _read_status(self) -> dict[str, Any]:
        assert self.dev is not None
        block = self.dev.xu_get_cur(xu.XU_SEL_STATUS, xu.XU_FRAME_SIZE)
        return xu.decode_status(block)

    def _v3_query(self, cmd: int, receiver: int, payload: bytes = b"", flags: int = xu.FLAGS_GET) -> xu.ParsedV3Frame | None:
        assert self.dev is not None
        seq = self._next_seq()
        frame = xu.build_v3_frame(seq=seq, cmd=cmd, receiver=receiver, payload=payload, flags=flags)
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        for _ in range(6):
            time.sleep(0.05)
            raw = self.dev.xu_get_cur(xu.XU_SEL_V3, xu.XU_FRAME_SIZE)
            parsed = xu.parse_v3_frame(raw)
            if parsed is not None and parsed.seq == seq and parsed.cmd == cmd:
                return parsed
        return None

    def _ensure_awake(self) -> None:
        assert self.dev is not None
        status = self._read_status()
        if status["awake"]:
            return
        self.set_power(True)

    def _poll_status_until(self, predicate: Any, timeout_s: float = 2.0, interval_s: float = 0.08) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_s
        last = self._read_status()
        while time.monotonic() < deadline:
            if predicate(last):
                return last
            time.sleep(interval_s)
            try:
                last = self._read_status()
            except (OSError, ValueError):
                pass
        return last

    def _read_presets(self, awake: bool) -> list[dict[str, Any]]:
        if not awake or self.dev is None:
            return self._cached_presets

        try:
            raw_list = self.dev.xu_get_cur(xu.XU_SEL_PRESET_LIST, xu.XU_FRAME_SIZE)
        except OSError:
            return self._cached_presets

        ok, occupied_slots = xu.preset_list_plausible(raw_list)
        if not ok:
            return self._cached_presets

        slots_by_id: dict[int, dict[str, Any]] = {
            s: {"slot": s, "occupied": False, "name": f"Preset {s}", "pan_deg": 0.0, "tilt_deg": 0.0, "zoom": 1.0}
            for s in (1, 2, 3)
        }

        if not occupied_slots:
            self._cached_presets = [slots_by_id[1], slots_by_id[2], slots_by_id[3]]
            return self._cached_presets

        # Echo the exact device-returned selector-12 block to reset the selector-13 cursor.
        try:
            self.dev.xu_set_cur(xu.XU_SEL_PRESET_LIST, raw_list)
            for _ in range(len(occupied_slots)):
                entry_raw = self.dev.xu_get_cur(xu.XU_SEL_PRESET_ENTRY, xu.XU_FRAME_SIZE)
                entry = xu.decode_preset_entry(entry_raw)
                if entry is None:
                    break
                slots_by_id[entry["slot"]] = entry
        except OSError:
            return self._cached_presets

        for s in occupied_slots:
            if not slots_by_id[s]["occupied"]:
                slots_by_id[s]["occupied"] = True

        self._cached_presets = [slots_by_id[1], slots_by_id[2], slots_by_id[3]]
        return self._cached_presets

    def _read_ptz(self) -> dict[str, Any]:
        assert self.dev is not None
        pan = self.dev.query_ctrl(v4l2.CID_PAN_ABSOLUTE)
        tilt = self.dev.query_ctrl(v4l2.CID_TILT_ABSOLUTE)
        zoom = self.dev.query_ctrl(v4l2.CID_ZOOM_ABSOLUTE)

        pan_deg = round((pan["value"] or 0) / ARCSEC_PER_DEG, 1) if pan else 0.0
        tilt_deg = round((tilt["value"] or 0) / ARCSEC_PER_DEG, 1) if tilt else 0.0
        zoom_val = int(zoom["value"]) if (zoom and zoom["value"] is not None) else 0
        zoom_min = int(zoom["min"]) if zoom else 0
        zoom_max = int(zoom["max"]) if zoom else 100

        return {
            "pan_deg": pan_deg,
            "pan_min_deg": round(pan["min"] / ARCSEC_PER_DEG, 1) if pan else -130.0,
            "pan_max_deg": round(pan["max"] / ARCSEC_PER_DEG, 1) if pan else 130.0,
            "tilt_deg": tilt_deg,
            "tilt_min_deg": round(tilt["min"] / ARCSEC_PER_DEG, 1) if tilt else -90.0,
            "tilt_max_deg": round(tilt["max"] / ARCSEC_PER_DEG, 1) if tilt else 90.0,
            "zoom": zoom_val,
            "zoom_min": zoom_min,
            "zoom_max": zoom_max,
        }

    def _read_image_controls(self) -> dict[str, dict[str, Any]]:
        assert self.dev is not None
        controls: dict[str, dict[str, Any]] = {}
        for name, cid in v4l2.IMAGE_CONTROL_IDS.items():
            info = self.dev.query_ctrl(cid)
            if info is not None:
                controls[name] = info

        # Read authoritative Tiny 2 exposure via V3 GET (standard V4L2 exposure SET is a stub).
        try:
            reply = self._v3_query(xu.CMD_GET_EXPOSURE_TINY2, xu.RECV_CAMERA)
            if reply is not None:
                exp = xu.decode_exposure_reply(reply.payload)
                if exp is not None:
                    if "auto_exposure" in controls:
                        controls["auto_exposure"]["value"] = 1 if exp["manual"] else 0
                        controls["auto_exposure"]["inactive"] = False
                    if "exposure_time" in controls:
                        controls["exposure_time"]["value"] = exp["value"]
                        controls["exposure_time"]["inactive"] = not exp["manual"]
        except OSError:
            pass

        return controls

    def get_state(self, include_image: bool = True) -> dict[str, Any]:
        self._revision += 1
        if not self.ensure_connected():
            return {
                "revision": self._revision,
                "connected": False,
                "status": "disconnected",
                "device": None,
                "awake": False,
                "ai_mode": "none",
                "track_speed": "standard",
                "fov": "wide",
                "hdr": False,
                "face_ae": False,
                "ptz": None,
                "presets": self._empty_presets(),
                "image": {},
                "error": self._last_error,
            }

        try:
            status = self._read_status()
            if status["ai_raw"] == [6, 0] and self._desk_active:
                status["ai_mode"] = "desk"
            elif status["ai_mode"] not in ("desk", "transitioning"):
                self._desk_active = False
            ptz = self._read_ptz()
            presets = self._read_presets(status["awake"])
            image = self._read_image_controls() if include_image else {}
            state_label = "ready" if status["awake"] else "sleeping"
            return {
                "revision": self._revision,
                "connected": True,
                "status": state_label,
                "device": self.device_info,
                "awake": status["awake"],
                "ai_mode": status["ai_mode"],
                "track_speed": status["track_speed"],
                "fov": status["fov"],
                "hdr": status["hdr"],
                "face_ae": status["face_ae"],
                "ptz": ptz,
                "presets": presets,
                "image": image,
                "error": None,
            }
        except (OSError, ValueError) as exc:
            if isinstance(exc, OSError):
                self._handle_io_error(exc)
            else:
                self._last_error = str(exc)
            return {
                "revision": self._revision,
                "connected": self.dev is not None,
                "status": "error" if self.dev is not None else "disconnected",
                "device": self.device_info,
                "awake": False,
                "ai_mode": "none",
                "track_speed": "standard",
                "fov": "wide",
                "hdr": False,
                "face_ae": False,
                "ptz": None,
                "presets": self._cached_presets,
                "image": {},
                "error": self._last_error,
            }

    # --- Actions ---

    def set_power(self, awake: bool) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        frame = xu.encode_power(self._next_seq(), awake)
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        self._poll_status_until(lambda s: s["awake"] == awake, timeout_s=3.0, interval_s=0.1)
        # Allow the gimbal to finish un-stowing / stowing before follow-up commands.
        time.sleep(0.75 if awake else 0.4)

    def set_ai_mode(self, mode: str) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        self.dev.xu_set_cur(xu.XU_SEL_STATUS, xu.encode_ai_mode(mode))
        if mode == "desk":
            # Tiny 2 v6.0.13.1 settles Desk mode with raw status (5, 0) or (6, 0).
            time.sleep(0.6)
            self._poll_status_until(
                lambda s: s["ai_mode"] == "desk" or s["ai_raw"] == [6, 0],
                timeout_s=2.0,
                interval_s=0.1,
            )
            self._desk_active = True
        else:
            self._desk_active = False
            self._poll_status_until(lambda s: s["ai_mode"] == mode, timeout_s=2.8, interval_s=0.1)

    def set_track_speed(self, speed: str) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        frame = xu.encode_track_speed(self._next_seq(), speed)
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        self._poll_status_until(lambda s: s["track_speed"] == speed, timeout_s=1.0, interval_s=0.06)

    def set_fov(self, fov: str) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        self.dev.xu_set_cur(xu.XU_SEL_STATUS, xu.encode_fov(fov))
        self._poll_status_until(lambda s: s["fov"] == fov, timeout_s=1.0, interval_s=0.06)

    def set_hdr(self, enabled: bool) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        self.dev.xu_set_cur(xu.XU_SEL_STATUS, xu.encode_hdr(enabled))
        self._poll_status_until(lambda s: s["hdr"] == enabled, timeout_s=1.0, interval_s=0.06)

    def set_face_ae(self, enabled: bool) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        self.dev.xu_set_cur(xu.XU_SEL_STATUS, xu.encode_face_ae(enabled))
        self._poll_status_until(lambda s: s["face_ae"] == enabled, timeout_s=1.0, interval_s=0.06)

    def set_zoom(self, value: int) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        info = self.dev.query_ctrl(v4l2.CID_ZOOM_ABSOLUTE)
        if info is None:
            raise RuntimeError("Zoom control unavailable")
        clamped = max(info["min"], min(info["max"], int(round(value))))
        self.dev.set_ctrls({v4l2.CID_ZOOM_ABSOLUTE: clamped})

    def set_pan_tilt(self, pan_deg: float, tilt_deg: float) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        # Disable AI tracking before manual gimbal movement so AI doesn't fight it.
        status = self._read_status()
        if status["ai_mode"] != "none":
            self.set_ai_mode("none")

        pan_info = self.dev.query_ctrl(v4l2.CID_PAN_ABSOLUTE)
        tilt_info = self.dev.query_ctrl(v4l2.CID_TILT_ABSOLUTE)
        if pan_info is None or tilt_info is None:
            raise RuntimeError("Pan/tilt controls unavailable")

        pan_raw = int(round(pan_deg * ARCSEC_PER_DEG))
        tilt_raw = int(round(tilt_deg * ARCSEC_PER_DEG))
        pan_step = max(1, pan_info["step"])
        tilt_step = max(1, tilt_info["step"])
        pan_raw = round(pan_raw / pan_step) * pan_step
        tilt_raw = round(tilt_raw / tilt_step) * tilt_step
        pan_raw = max(pan_info["min"], min(pan_info["max"], pan_raw))
        tilt_raw = max(tilt_info["min"], min(tilt_info["max"], tilt_raw))

        # Submit both axes atomically so one write doesn't cancel the other.
        self.dev.set_ctrls({
            v4l2.CID_PAN_ABSOLUTE: pan_raw,
            v4l2.CID_TILT_ABSOLUTE: tilt_raw,
        })

    def nudge_pan_tilt(self, dpan_deg: float, dtilt_deg: float) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        ptz = self._read_ptz()
        self.set_pan_tilt(ptz["pan_deg"] + dpan_deg, ptz["tilt_deg"] + dtilt_deg)

    def center_gimbal(self) -> None:
        self.set_pan_tilt(0.0, 0.0)

    def reset_initial_pose(self) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        frame = xu.encode_reset_initial_pose(self._next_seq())
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        time.sleep(0.35)

    def preset_recall(self, slot: int) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        frame = xu.encode_preset_recall(self._next_seq(), slot)
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        time.sleep(0.35)

    def preset_save(self, slot: int) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        presets = self._read_presets(True)
        occupied = any(p["slot"] == slot and p["occupied"] for p in presets)
        ptz = self._read_ptz()
        # Convert V4L2 zoom (0..100) to Tiny 2 preset ratio (1.0..4.0)
        z_min = ptz["zoom_min"]
        z_max = max(z_min + 1, ptz["zoom_max"])
        zoom_frac = (ptz["zoom"] - z_min) / (z_max - z_min)
        zoom_ratio = round(1.0 + zoom_frac * 3.0, 2)
        # Vendor pitch is inverted relative to UVC tilt (UVC +tilt = up, vendor +pitch = down).
        pan_deg = ptz["pan_deg"]
        pitch_deg = -ptz["tilt_deg"]
        if occupied:
            frame = xu.encode_preset_update(self._next_seq(), slot, pan_deg, pitch_deg, zoom_ratio)
        else:
            frame = xu.encode_preset_add(self._next_seq(), slot, pan_deg, pitch_deg, zoom_ratio)
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        time.sleep(0.25)

    def preset_delete(self, slot: int) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()
        frame = xu.encode_preset_delete(self._next_seq(), slot)
        self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
        time.sleep(0.25)

    def set_image(self, name: str, value: Any) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()

        if name == "hdr":
            self.set_hdr(bool(value))
            return
        if name == "face_ae":
            self.set_face_ae(bool(value))
            return

        # Tiny 2 exposure writes must go through V3 CAM_SET_EXPOSURE_TINY2.
        if name == "auto_exposure":
            manual = int(value) == 1
            cur_val = 330
            reply = self._v3_query(xu.CMD_GET_EXPOSURE_TINY2, xu.RECV_CAMERA)
            if reply is not None:
                parsed = xu.decode_exposure_reply(reply.payload)
                if parsed is not None:
                    cur_val = parsed["value"]
            frame = xu.encode_set_exposure(self._next_seq(), manual=manual, value=cur_val)
            self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
            time.sleep(0.1)
            return

        if name == "exposure_time":
            frame = xu.encode_set_exposure(self._next_seq(), manual=True, value=int(round(value)))
            self.dev.xu_set_cur(xu.XU_SEL_V3, frame)
            time.sleep(0.1)
            return

        if name not in v4l2.IMAGE_CONTROL_IDS:
            raise ValueError(f"Unknown image control: {name}")

        cid = v4l2.IMAGE_CONTROL_IDS[name]
        info = self.dev.query_ctrl(cid)
        if info is None:
            raise RuntimeError(f"Control {name} is not available")
        if info["type"] == "boolean":
            int_val = 1 if bool(value) else 0
        else:
            step = max(1, info["step"])
            raw = int(round(value))
            raw = info["min"] + round((raw - info["min"]) / step) * step
            int_val = max(info["min"], min(info["max"], raw))
        self.dev.set_ctrls({cid: int_val})

    def reset_image_defaults(self) -> None:
        if not self.ensure_connected():
            raise RuntimeError("OBSBOT Tiny 2 is not connected")
        assert self.dev is not None
        self._ensure_awake()

        # Re-enable auto modes first, then restore picture sliders to defaults.
        for auto_name in ("focus_auto", "white_balance_auto", "exposure_dynamic_fps"):
            cid = v4l2.IMAGE_CONTROL_IDS[auto_name]
            info = self.dev.query_ctrl(cid)
            if info is not None and not info["readonly"]:
                try:
                    self.dev.set_ctrls({cid: info["default"]})
                except OSError:
                    pass

        try:
            self.set_image("auto_exposure", 0)
        except OSError:
            pass

        try:
            self.set_hdr(False)
        except OSError:
            pass

        for slider_name in (
            "brightness",
            "contrast",
            "saturation",
            "hue",
            "sharpness",
            "gain",
            "backlight_compensation",
        ):
            cid = v4l2.IMAGE_CONTROL_IDS[slider_name]
            info = self.dev.query_ctrl(cid)
            if info is not None and not info["readonly"] and not info["inactive"]:
                try:
                    self.dev.set_ctrls({cid: info["default"]})
                except OSError:
                    pass

    def handle_request(self, req: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        req_id = str(req.get("id", ""))
        op = str(req.get("op", ""))
        include_image = bool(req.get("include_image", True))

        try:
            if op in ("get_state", "refresh"):
                pass
            elif op == "set_power":
                self.set_power(bool(req["awake"]))
            elif op == "set_ai_mode":
                self.set_ai_mode(str(req["mode"]))
            elif op == "set_track_speed":
                self.set_track_speed(str(req["speed"]))
            elif op == "set_fov":
                self.set_fov(str(req["fov"]))
            elif op == "set_hdr":
                self.set_hdr(bool(req["enabled"]))
            elif op == "set_face_ae":
                self.set_face_ae(bool(req["enabled"]))
            elif op == "set_zoom":
                self.set_zoom(int(round(float(req["value"]))))
            elif op == "set_pan_tilt":
                self.set_pan_tilt(float(req["pan_deg"]), float(req["tilt_deg"]))
            elif op == "nudge_pan_tilt":
                self.nudge_pan_tilt(float(req.get("dpan_deg", 0.0)), float(req.get("dtilt_deg", 0.0)))
            elif op == "center":
                self.center_gimbal()
            elif op == "reset_initial":
                self.reset_initial_pose()
            elif op == "preset_recall":
                self.preset_recall(int(req["slot"]))
            elif op == "preset_save":
                self.preset_save(int(req["slot"]))
            elif op == "preset_delete":
                self.preset_delete(int(req["slot"]))
            elif op == "set_image":
                self.set_image(str(req["name"]), req["value"])
            elif op == "reset_image":
                self.reset_image_defaults()
            else:
                raise ValueError(f"Unsupported operation: {op}")

            state = self.get_state(include_image=include_image)
            return {"type": "result", "id": req_id, "ok": True, "error": None}, {"type": "state", "state": state}
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            if isinstance(exc, OSError):
                self._handle_io_error(exc)
            state = self.get_state(include_image=include_image)
            return {"type": "result", "id": req_id, "ok": False, "error": str(exc)}, {"type": "state", "state": state}


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> int:
    ctrl = Tiny2Controller()
    try:
        if "--snapshot" in sys.argv:
            _emit(ctrl.get_state(include_image=True))
            return 0

        _emit({"type": "state", "state": ctrl.get_state(include_image=True)})
        for line in sys.stdin:
            text = line.strip()
            if not text:
                continue
            try:
                req = json.loads(text)
                if not isinstance(req, dict):
                    raise ValueError("Request must be a JSON object")
            except (json.JSONDecodeError, ValueError) as exc:
                _emit({"type": "result", "id": "", "ok": False, "error": f"Invalid JSON: {exc}"})
                continue

            result_msg, state_msg = ctrl.handle_request(req)
            _emit(state_msg)
            _emit(result_msg)
    finally:
        ctrl.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
