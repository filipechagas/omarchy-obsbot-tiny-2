import QtQuick
import Quickshell
import Quickshell.Io

Item {
  id: root

  property var shell: null
  property var manifest: null
  property bool panelOpen: false

  property bool busy: false
  property string commandError: ""
  property int requestSerial: 0
  property int restartAttempts: 0
  property bool shuttingDown: false

  property var cameraState: ({
    revision: 0,
    connected: false,
    status: "connecting",
    device: null,
    awake: false,
    ai_mode: "none",
    track_speed: "standard",
    fov: "wide",
    hdr: false,
    face_ae: false,
    ptz: null,
    presets: [
      { slot: 1, occupied: false, name: "Preset 1", pan_deg: 0, tilt_deg: 0, zoom: 1.0 },
      { slot: 2, occupied: false, name: "Preset 2", pan_deg: 0, tilt_deg: 0, zoom: 1.0 },
      { slot: 3, occupied: false, name: "Preset 3", pan_deg: 0, tilt_deg: 0, zoom: 1.0 }
    ],
    image: ({}),
    error: null
  })

  readonly property string helperPath: {
    if (manifest && manifest.__sourceDir)
      return String(manifest.__sourceDir) + "/backend/obsbot_bridge.py"
    var resolved = String(Qt.resolvedUrl("backend/obsbot_bridge.py"))
    return resolved.indexOf("file://") === 0 ? resolved.slice(7) : resolved
  }

  readonly property bool connected: cameraState.connected === true
  readonly property bool awake: cameraState.awake === true
  readonly property string status: cameraState.status || "disconnected"
  readonly property string aiMode: cameraState.ai_mode || "none"
  readonly property string trackSpeed: cameraState.track_speed || "standard"
  readonly property string fov: cameraState.fov || "wide"
  readonly property bool hdr: cameraState.hdr === true
  readonly property bool faceAe: cameraState.face_ae === true
  readonly property var ptz: cameraState.ptz || null
  readonly property var presets: cameraState.presets || []
  readonly property var image: cameraState.image || ({})
  readonly property string activeError: commandError || (cameraState.error ? String(cameraState.error) : "")

  function send(payload) {
    if (!helperProcess.running) {
      if (helperPath !== "") helperProcess.running = true
      return false
    }
    requestSerial += 1
    payload.id = "req-" + requestSerial
    if (payload.op !== "refresh" && payload.op !== "get_state")
      busy = true
    commandError = ""
    helperProcess.write(JSON.stringify(payload) + "\n")
    return true
  }

  function refresh(includeImage) {
    return send({ op: "refresh", include_image: includeImage !== false })
  }

  function setPower(nextAwake) {
    return send({ op: "set_power", awake: !!nextAwake })
  }

  function setAiMode(mode) {
    return send({ op: "set_ai_mode", mode: String(mode) })
  }

  function setTrackSpeed(speed) {
    return send({ op: "set_track_speed", speed: String(speed) })
  }

  function setFov(nextFov) {
    return send({ op: "set_fov", fov: String(nextFov) })
  }

  function setHdr(enabled) {
    return send({ op: "set_hdr", enabled: !!enabled })
  }

  function setFaceAe(enabled) {
    return send({ op: "set_face_ae", enabled: !!enabled })
  }

  function setZoom(value) {
    return send({ op: "set_zoom", value: Math.round(Number(value) || 0), include_image: false })
  }

  function nudgePanTilt(dpanDeg, dtiltDeg) {
    return send({
      op: "nudge_pan_tilt",
      dpan_deg: Number(dpanDeg) || 0,
      dtilt_deg: Number(dtiltDeg) || 0,
      include_image: false
    })
  }

  function centerGimbal() {
    return send({ op: "center", include_image: false })
  }

  function resetInitialPose() {
    return send({ op: "reset_initial", include_image: false })
  }

  function recallPreset(slot) {
    return send({ op: "preset_recall", slot: Number(slot), include_image: false })
  }

  function savePreset(slot) {
    return send({ op: "preset_save", slot: Number(slot), include_image: false })
  }

  function deletePreset(slot) {
    return send({ op: "preset_delete", slot: Number(slot), include_image: false })
  }

  function setImage(name, value) {
    return send({ op: "set_image", name: String(name), value: value, include_image: true })
  }

  function resetImageDefaults() {
    return send({ op: "reset_image", include_image: true })
  }

  function handleLine(line) {
    var msg
    try {
      msg = JSON.parse(String(line))
    } catch (e) {
      return
    }
    if (msg.type === "state" && msg.state) {
      cameraState = msg.state
      restartAttempts = 0
    } else if (msg.type === "result") {
      busy = false
      commandError = msg.ok === false && msg.error ? String(msg.error) : ""
    }
  }

  Process {
    id: helperProcess
    command: ["python3", "-u", root.helperPath]
    stdinEnabled: true
    running: root.helperPath !== ""

    stdout: SplitParser {
      onRead: function(line) {
        root.handleLine(line)
      }
    }

    stderr: SplitParser {
      onRead: function(line) {
        var text = String(line || "").trim()
        if (text !== "") console.warn("io.github.filipechagas.obsbot-tiny2 helper:", text)
      }
    }

    onExited: function(code, status) {
      root.busy = false
      if (root.shuttingDown) return
      root.cameraState = Object.assign({}, root.cameraState, {
        connected: false,
        status: "error",
        error: "Camera helper exited (" + code + ")"
      })
      if (root.restartAttempts < 5) {
        root.restartAttempts += 1
        restartTimer.start()
      }
    }
  }

  Timer {
    id: restartTimer
    interval: 2500
    repeat: false
    onTriggered: {
      if (!root.shuttingDown && root.helperPath !== "")
        helperProcess.running = true
    }
  }

  // Light polling: every 4s while popup is open, every 15s when idle/disconnected.
  Timer {
    id: pollTimer
    interval: root.panelOpen ? 4000 : 15000
    running: helperProcess.running
    repeat: true
    onTriggered: {
      if (!root.busy) root.refresh(root.panelOpen)
    }
  }

  Component.onDestruction: {
    shuttingDown = true
    pollTimer.stop()
    restartTimer.stop()
    helperProcess.running = false
  }
}
