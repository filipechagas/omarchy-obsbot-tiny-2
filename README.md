# OBSBOT Tiny 2 for Omarchy

An Omarchy shell plugin to control **OBSBOT Tiny 2** (`3564:fef8`) webcams natively on Linux — no OBSBOT Center, no proprietary SDK, no external Python packages, and without opening or interrupting your active video stream.

![OBSBOT Tiny 2 Omarchy panel preview](preview.png)

> The preview above is rendered from `Panel.qml` using deterministic fixture values against the active Omarchy shell theme.

## Features

- **Live Status & Sleep/Wake**: Bar icon reflects live camera state (Awake, Tracking, Sleeping, or Disconnected). Toggle Sleep/Wake directly from the popup header to stow the lens face-down for privacy or wake it back up.
- **AI Tracking & Scene Modes**:
  - **Off** (manual gimbal)
  - **Human Tracking**: `Normal`, `Upper`, `Close-up`, `Headless`, `Lower`
  - **Scene Modes**: `Group`, `Hand`, `Whiteboard`, `Desk`
  - **Tracking Speed**: `Standard` or `Motion`
- **Zoom & Field of View**: Continuous `1.0x–4.0x` zoom slider with `-`/`+` buttons plus discrete FOV presets (`Wide 86°`, `Medium 78°`, `Narrow 65°`).
- **Hardware Presets (`1`–`3`)**: One-click recall of the Tiny 2's three onboard preset slots, plus inline Save/Update and Clear buttons.
- **Gimbal Controls**: Directional pan/tilt D-pad with selectable step size (`5°`, `15°`, `30°`), mechanical **Center** (`0°, 0°`), and **Reset** to your camera's saved initial pose.
- **Image & Optics Tab**:
  - **HDR** and **Face Auto-Exposure** toggles
  - **Auto/Manual Focus**
  - **Auto/Manual Exposure** and **Anti-Flicker** (`Off`, `50 Hz`, `60 Hz`)
  - **Auto/Manual White Balance** (`2000K–10000K`)
  - **Brightness**, **Contrast**, **Saturation**, **Hue**, **Sharpness**, **Gain**, and **Backlight Compensation** sliders, plus **Reset Image Defaults**

## Dependencies & Permissions

- **Omarchy `4.5+`** with Quickshell
- **Host `python3`** (standard library only — no `pip` packages or native build step)
- **Active-seat V4L2 device access**: Linux grants logged-in desktop sessions read/write access to `/dev/video*` automatically via `systemd-logind` `uaccess` ACLs — no elevated privileges or custom udev rules required.
- **Camera-control only**: Opens only the V4L2 control interface (never requests video buffers or audio streams), so it coexists cleanly with OBS, browsers, and conferencing apps.

## Install

Omarchy plugins run unsandboxed inside the long-lived `omarchy-shell` process. Review the code before enabling it.

```bash
omarchy plugin add https://github.com/filipechagas/omarchy-obsbot-tiny-2.git --enable
```

## Update

```bash
omarchy plugin update io.github.filipechagas.obsbot-tiny2
omarchy restart shell
```

## Remove

Disable the plugin without removing the checkout:

```bash
omarchy plugin disable io.github.filipechagas.obsbot-tiny2
```

Remove the plugin completely (also disables it):

```bash
omarchy plugin remove io.github.filipechagas.obsbot-tiny2
```

## Testing

```bash
tests/check.sh
tests/ci.sh
```

## License

Copyright (c) 2026 Filipe Chagas. Licensed under the [MIT License](LICENSE).
