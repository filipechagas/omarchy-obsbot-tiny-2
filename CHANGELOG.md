# Changelog

All notable changes to this plugin are documented in this file.

## 0.1.0

- Initial release of **OBSBOT Tiny 2** (`io.github.filipechagas.obsbot-tiny2`) for Omarchy.
- Pure-stdlib Python 3 V4L2 + UVC Extension Unit (`UVCIOC_CTRL_QUERY`) bridge with zero external dependencies and no video/audio stream capture, keeping concurrent apps (OBS, browsers, conferencing) undisturbed.
- Bar status icon with live camera state (Awake, Tracking, Sleeping, Disconnected) and one-click Sleep/Wake toggle in the popup header.
- Full AI Tracking & scene mode controls (`Off`, `Normal`, `Upper`, `Close-up`, `Headless`, `Lower`, `Group`, `Hand`, `Whiteboard`, `Desk`) plus `Standard` / `Motion` tracking speed.
- Smooth `1.0x–4.0x` zoom slider with `-`/`+` nudges and discrete FOV presets (`Wide 86°`, `Medium 78°`, `Narrow 65°`).
- Hardware preset slot management (`1`–`3`) to recall, save/update, and clear onboard camera poses.
- Directional Pan/Tilt D-pad (`5°`/`15°`/`30°` step), mechanical Center, and Reset to configured initial pose.
- Image & Optics tab with HDR, Face Auto-Exposure, Auto/Manual Focus, Auto/Manual Exposure, Anti-Flicker (`Off`/`50 Hz`/`60 Hz`), Auto/Manual White Balance, Brightness, Contrast, Saturation, Hue, Sharpness, Gain, Backlight Compensation, and Reset Image Defaults.
