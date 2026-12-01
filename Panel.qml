import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
  id: root

  property var service: null
  property var bar: null
  property real maxBodyHeight: Style.space(560)
  property string activeTab: "camera"
  property real gimbalStep: 15

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  readonly property bool connected: service ? service.connected : false
  readonly property bool awake: service ? service.awake : false
  readonly property bool busy: service ? service.busy : false
  readonly property string status: service ? service.status : "disconnected"
  readonly property string aiMode: service ? service.aiMode : "none"
  readonly property string trackSpeed: service ? service.trackSpeed : "standard"
  readonly property string fov: service ? service.fov : "wide"
  readonly property bool hdr: service ? service.hdr : false
  readonly property bool faceAe: service ? service.faceAe : false
  readonly property var ptz: service ? service.ptz : null
  readonly property var presets: service ? service.presets : []
  readonly property var image: service ? service.image : ({})
  readonly property string activeError: service ? service.activeError : ""

  readonly property color fg: bar && bar.foreground ? bar.foreground : Commons.Color.foreground
  readonly property color mutedFg: Qt.darker(fg, 1.45)
  readonly property color accent: Commons.Color.accent
  readonly property color urgent: bar && bar.urgent ? bar.urgent : Commons.Color.urgent
  readonly property string fontFamily: bar && bar.fontFamily ? bar.fontFamily : Style.font.family

  readonly property int currentZoom: ptz && typeof ptz.zoom === "number" ? ptz.zoom : 0
  readonly property int zoomMin: ptz && typeof ptz.zoom_min === "number" ? ptz.zoom_min : 0
  readonly property int zoomMax: ptz && typeof ptz.zoom_max === "number" ? ptz.zoom_max : 100

  function zoomRatioText(val) {
    var span = Math.max(1, zoomMax - zoomMin)
    var ratio = 1.0 + ((Number(val) - zoomMin) / span) * 3.0
    return Commons.I18n.formatNumber(ratio, 1) + "x"
  }

  function imgCtrl(name) {
    return image && image[name] ? image[name] : null
  }

  function imgVal(name, fallback) {
    var c = imgCtrl(name)
    return c && c.value !== null && c.value !== undefined ? c.value : fallback
  }

  function imgInactive(name) {
    var c = imgCtrl(name)
    return !c || c.inactive === true || c.readonly === true
  }

  implicitWidth: Style.space(356)
  implicitHeight: mainColumn.implicitHeight

  // Debounce continuous zoom slider dragging so USB control transfers stay smooth.
  property int pendingZoom: -1
  Timer {
    id: zoomDebounce
    interval: 90
    repeat: false
    onTriggered: {
      if (root.pendingZoom >= 0 && root.service) {
        var target = root.pendingZoom
        root.pendingZoom = -1
        root.service.setZoom(target)
      }
    }
  }

  Column {
    id: mainColumn
    width: parent.width
    spacing: Style.space(10)

    // --- Header: title, status badge, refresh, sleep/wake switch ---
    Row {
      id: headerRow
      width: parent.width
      spacing: Style.space(8)

      Column {
        width: parent.width - controlsRow.width - parent.spacing
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(2)

        Text {
          textFormat: Text.PlainText
          text: "OBSBOT Tiny 2"
          color: root.fg
          font.family: root.fontFamily
          font.pixelSize: Style.font.subtitle
          font.bold: true
          elide: Text.ElideRight
          width: parent.width
        }

        Row {
          spacing: Style.space(6)

          Rectangle {
            width: Style.space(7)
            height: Style.space(7)
            radius: width / 2
            anchors.verticalCenter: parent.verticalCenter
            color: !root.connected
              ? root.mutedFg
              : (root.awake ? root.accent : Qt.darker(root.fg, 1.8))
          }

          Text {
            textFormat: Text.PlainText
            text: strings.t("status." + root.status) + (root.busy ? " · …" : "")
            color: root.mutedFg
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }
        }
      }

      Row {
        id: controlsRow
        anchors.verticalCenter: parent.verticalCenter
        spacing: Style.space(6)

        PanelActionButton {
          anchors.verticalCenter: parent.verticalCenter
          iconText: "󰑐"
          tooltipText: strings.t("header.refresh")
          foreground: root.fg
          fontFamily: root.fontFamily
          enabled: !root.busy
          onClicked: if (root.service) root.service.refresh(true)
        }

        ToggleSwitch {
          anchors.verticalCenter: parent.verticalCenter
          visible: root.connected
          checked: root.awake
          busy: root.busy
          foreground: root.fg
          accent: root.accent
          onToggled: if (root.service) root.service.setPower(!root.awake)
        }
      }
    }

    // --- Error banner ---
    BorderSurface {
      visible: root.activeError !== ""
      width: parent.width
      implicitHeight: errText.implicitHeight + Style.space(12)
      radius: Style.cornerRadius
      color: Qt.rgba(root.urgent.r, root.urgent.g, root.urgent.b, 0.14)
      borderSpec: Border.flat(root.urgent, 1)

      Text {
        id: errText
        textFormat: Text.PlainText
        anchors.fill: parent
        anchors.margins: Style.space(6)
        text: root.activeError
        color: root.fg
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }

    // --- Disconnected empty state ---
    Column {
      visible: !root.connected
      width: parent.width
      spacing: Style.space(6)
      topPadding: Style.space(12)
      bottomPadding: Style.space(12)

      Text {
        textFormat: Text.PlainText
        text: strings.t("disconnected.title")
        color: root.fg
        font.family: root.fontFamily
        font.pixelSize: Style.font.body
        font.bold: true
        anchors.horizontalCenter: parent.horizontalCenter
      }

      Text {
        textFormat: Text.PlainText
        text: strings.t("disconnected.body")
        color: root.mutedFg
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
        horizontalAlignment: Text.AlignHCenter
        width: parent.width
      }
    }

    // --- Sleeping hint ---
    Text {
      visible: root.connected && !root.awake
      textFormat: Text.PlainText
      text: strings.t("sleeping.banner")
      color: root.mutedFg
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      wrapMode: Text.WordWrap
      width: parent.width
    }

    // --- Tabs (Camera | Image) ---
    Row {
      visible: root.connected
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: [
          { value: "camera", label: strings.t("tab.camera"), icon: "󰄀" },
          { value: "image", label: strings.t("tab.image"), icon: "󰏘" }
        ]

        Button {
          required property var modelData
          width: Math.floor((mainColumn.width - Style.space(6)) / 2)
          text: modelData.label
          iconText: modelData.icon
          bordered: true
          selected: root.activeTab === modelData.value
          foreground: root.fg
          accent: root.accent
          fontFamily: root.fontFamily
          verticalPadding: Style.space(5)
          onClicked: {
            root.activeTab = modelData.value
            if (modelData.value === "image" && root.service) root.service.refresh(true)
          }
        }
      }
    }

    PanelSeparator {
      visible: root.connected
      foreground: root.fg
    }

    // --- Scrollable body so neither tab ever overflows small screens ---
    Flickable {
      id: bodyFlick
      visible: root.connected
      width: parent.width
      height: Math.min(contentHeight, root.maxBodyHeight)
      contentWidth: width
      contentHeight: root.activeTab === "camera" ? cameraTab.implicitHeight : imageTab.implicitHeight
      clip: true
      boundsBehavior: Flickable.StopAtBounds

      // ================================================================
      // CAMERA TAB
      // ================================================================
      Column {
        id: cameraTab
        visible: root.activeTab === "camera"
        width: bodyFlick.width
        spacing: Style.space(10)

        // --- AI Tracking & Modes ---
        PanelSectionHeader {
          text: strings.t("section.ai")
          foreground: root.fg
          fontFamily: root.fontFamily
        }

        Column {
          width: parent.width
          spacing: Style.space(6)

          Grid {
            width: parent.width
            columns: 3
            columnSpacing: Style.space(6)
            rowSpacing: Style.space(6)

            Repeater {
              model: [
                { id: "none", label: strings.t("ai.none") },
                { id: "normal", label: strings.t("ai.normal") },
                { id: "upper-body", label: strings.t("ai.upper-body") },
                { id: "close-up", label: strings.t("ai.close-up") },
                { id: "headless", label: strings.t("ai.headless") },
                { id: "lower-body", label: strings.t("ai.lower-body") }
              ]

              Button {
                required property var modelData
                width: Math.floor((cameraTab.width - Style.space(12)) / 3)
                text: modelData.label
                bordered: true
                selected: root.awake && root.aiMode === modelData.id
                foreground: root.fg
                accent: root.accent
                fontFamily: root.fontFamily
                fontSize: Style.font.caption
                horizontalPadding: Style.space(6)
                verticalPadding: Style.space(5)
                onClicked: if (root.service) root.service.setAiMode(modelData.id)
              }
            }
          }

          Row {
            width: parent.width
            spacing: Style.space(6)

            Repeater {
              model: [
                { id: "group", label: strings.t("ai.group") },
                { id: "hand", label: strings.t("ai.hand") },
                { id: "whiteboard", label: strings.t("ai.whiteboard") },
                { id: "desk", label: strings.t("ai.desk") }
              ]

              Button {
                required property var modelData
                width: Math.floor((cameraTab.width - Style.space(18)) / 4)
                text: modelData.label
                bordered: true
                selected: root.awake && root.aiMode === modelData.id
                foreground: root.fg
                accent: root.accent
                fontFamily: root.fontFamily
                fontSize: Style.font.caption
                horizontalPadding: Style.space(4)
                verticalPadding: Style.space(5)
                onClicked: if (root.service) root.service.setAiMode(modelData.id)
              }
            }
          }
        }

        // --- Tracking Speed ---
        Row {
          width: parent.width
          spacing: Style.space(8)

          Text {
            textFormat: Text.PlainText
            text: strings.t("section.speed")
            color: root.mutedFg
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - speedGroup.implicitWidth - parent.spacing
          }

          ButtonGroup {
            id: speedGroup
            value: root.trackSpeed
            foreground: root.fg
            accent: root.accent
            fontFamily: root.fontFamily
            fontSize: Style.font.caption
            options: [
              { value: "standard", label: strings.t("speed.standard") },
              { value: "motion", label: strings.t("speed.motion") }
            ]
            onChanged: function(val) {
              if (root.service) root.service.setTrackSpeed(val)
            }
          }
        }

        PanelSeparator { foreground: root.fg }

        // --- Zoom & FOV ---
        Row {
          width: parent.width
          spacing: Style.space(8)

          PanelSectionHeader {
            text: strings.t("section.zoom")
            foreground: root.fg
            fontFamily: root.fontFamily
            width: parent.width - zoomReadout.implicitWidth - parent.spacing
          }

          Text {
            id: zoomReadout
            textFormat: Text.PlainText
            text: root.zoomRatioText(zoomSlider.liveValue)
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(6)

          PanelActionButton {
            anchors.verticalCenter: parent.verticalCenter
            iconText: "−"
            tooltipText: strings.t("zoom.out")
            bordered: true
            foreground: root.fg
            fontFamily: root.fontFamily
            onClicked: if (root.service) root.service.setZoom(Math.max(root.zoomMin, root.currentZoom - 10))
          }

          PanelSlider {
            id: zoomSlider
            width: parent.width - Style.space(60)
            anchors.verticalCenter: parent.verticalCenter
            bar: root.bar
            minimum: root.zoomMin
            maximum: root.zoomMax
            step: 1
            integer: true
            value: root.currentZoom
            onMoved: function(v) {
              root.pendingZoom = Math.round(v)
              zoomDebounce.restart()
            }
            onReleased: function(v) {
              zoomDebounce.stop()
              root.pendingZoom = -1
              if (root.service) root.service.setZoom(Math.round(v))
            }
          }

          PanelActionButton {
            anchors.verticalCenter: parent.verticalCenter
            iconText: "+"
            tooltipText: strings.t("zoom.in")
            bordered: true
            foreground: root.fg
            fontFamily: root.fontFamily
            onClicked: if (root.service) root.service.setZoom(Math.min(root.zoomMax, root.currentZoom + 10))
          }
        }

        // FOV presets
        Row {
          width: parent.width
          spacing: Style.space(6)

          Repeater {
            model: [
              { id: "wide", label: strings.t("fov.wide") },
              { id: "medium", label: strings.t("fov.medium") },
              { id: "narrow", label: strings.t("fov.narrow") }
            ]

            Button {
              required property var modelData
              width: Math.floor((cameraTab.width - Style.space(12)) / 3)
              text: modelData.label
              bordered: true
              selected: root.fov === modelData.id
              foreground: root.fg
              accent: root.accent
              fontFamily: root.fontFamily
              fontSize: Style.font.caption
              horizontalPadding: Style.space(6)
              verticalPadding: Style.space(5)
              onClicked: if (root.service) root.service.setFov(modelData.id)
            }
          }
        }

        PanelSeparator { foreground: root.fg }

        // --- Hardware Presets 1-3 ---
        PanelSectionHeader {
          text: strings.t("section.presets")
          foreground: root.fg
          fontFamily: root.fontFamily
        }

        Column {
          width: parent.width
          spacing: Style.space(6)

          Repeater {
            model: root.presets

            Row {
              required property var modelData
              width: cameraTab.width
              spacing: Style.space(6)

              Button {
                width: parent.width - saveBtn.width - delBtn.width - Style.space(12)
                leftAlign: true
                bordered: true
                selected: modelData.occupied === true
                text: modelData.slot + " · " + (modelData.occupied
                  ? (modelData.name || ("Preset " + modelData.slot))
                  : strings.t("preset.empty"))
                tooltipText: modelData.occupied
                  ? strings.t("preset.recallTooltip").arg(modelData.slot)
                  : strings.t("preset.saveTooltip").arg(modelData.slot)
                foreground: root.fg
                accent: root.accent
                fontFamily: root.fontFamily
                fontSize: Style.font.caption
                verticalPadding: Style.space(5)
                onClicked: {
                  if (!root.service) return
                  if (modelData.occupied) root.service.recallPreset(modelData.slot)
                  else root.service.savePreset(modelData.slot)
                }
              }

              PanelActionButton {
                id: saveBtn
                anchors.verticalCenter: parent.verticalCenter
                iconText: "󰆓"
                tooltipText: strings.t("preset.saveTooltip").arg(modelData.slot)
                bordered: true
                foreground: root.fg
                fontFamily: root.fontFamily
                onClicked: if (root.service) root.service.savePreset(modelData.slot)
              }

              PanelActionButton {
                id: delBtn
                anchors.verticalCenter: parent.verticalCenter
                iconText: "󰆴"
                tooltipText: strings.t("preset.deleteTooltip").arg(modelData.slot)
                bordered: true
                enabled: modelData.occupied === true
                foreground: root.fg
                hoverColor: root.urgent
                fontFamily: root.fontFamily
                onClicked: if (root.service) root.service.deletePreset(modelData.slot)
              }
            }
          }
        }

        PanelSeparator { foreground: root.fg }

        // --- Gimbal D-pad + Center / Reset ---
        Row {
          width: parent.width
          spacing: Style.space(8)

          PanelSectionHeader {
            text: strings.t("section.gimbal")
            foreground: root.fg
            fontFamily: root.fontFamily
            width: parent.width - poseText.implicitWidth - parent.spacing
          }

          Text {
            id: poseText
            textFormat: Text.PlainText
            visible: root.ptz !== null
            text: root.ptz
              ? strings.t("gimbal.position")
                  .arg(Commons.I18n.formatNumber(root.ptz.pan_deg, 0))
                  .arg(Commons.I18n.formatNumber(root.ptz.tilt_deg, 0))
              : ""
            color: root.mutedFg
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            anchors.verticalCenter: parent.verticalCenter
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(12)

          // 3x3 D-pad
          Grid {
            id: dpad
            columns: 3
            columnSpacing: Style.space(4)
            rowSpacing: Style.space(4)

            Item { width: Style.space(34); height: Style.space(30) }
            Button {
              width: Style.space(34); height: Style.space(30)
              text: "↑"; bordered: true
              foreground: root.fg; accent: root.accent; fontFamily: root.fontFamily
              horizontalPadding: 0; verticalPadding: 0
              onClicked: if (root.service) root.service.nudgePanTilt(0, root.gimbalStep)
            }
            Item { width: Style.space(34); height: Style.space(30) }

            Button {
              width: Style.space(34); height: Style.space(30)
              text: "←"; bordered: true
              foreground: root.fg; accent: root.accent; fontFamily: root.fontFamily
              horizontalPadding: 0; verticalPadding: 0
              onClicked: if (root.service) root.service.nudgePanTilt(root.gimbalStep, 0)
            }
            Button {
              width: Style.space(34); height: Style.space(30)
              text: "◎"; bordered: true
              tooltipText: strings.t("gimbal.center")
              foreground: root.fg; accent: root.accent; fontFamily: root.fontFamily
              horizontalPadding: 0; verticalPadding: 0
              onClicked: if (root.service) root.service.centerGimbal()
            }
            Button {
              width: Style.space(34); height: Style.space(30)
              text: "→"; bordered: true
              foreground: root.fg; accent: root.accent; fontFamily: root.fontFamily
              horizontalPadding: 0; verticalPadding: 0
              onClicked: if (root.service) root.service.nudgePanTilt(-root.gimbalStep, 0)
            }

            Item { width: Style.space(34); height: Style.space(30) }
            Button {
              width: Style.space(34); height: Style.space(30)
              text: "↓"; bordered: true
              foreground: root.fg; accent: root.accent; fontFamily: root.fontFamily
              horizontalPadding: 0; verticalPadding: 0
              onClicked: if (root.service) root.service.nudgePanTilt(0, -root.gimbalStep)
            }
            Item { width: Style.space(34); height: Style.space(30) }
          }

          Column {
            width: parent.width - dpad.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(8)

            Row {
              width: parent.width
              spacing: Style.space(6)

              Button {
                width: Math.floor((parent.width - Style.space(6)) / 2)
                text: strings.t("gimbal.center")
                bordered: true
                foreground: root.fg; accent: root.accent
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                verticalPadding: Style.space(5)
                onClicked: if (root.service) root.service.centerGimbal()
              }

              Button {
                width: Math.floor((parent.width - Style.space(6)) / 2)
                text: strings.t("gimbal.reset")
                bordered: true
                foreground: root.fg; accent: root.accent
                fontFamily: root.fontFamily; fontSize: Style.font.caption
                verticalPadding: Style.space(5)
                onClicked: if (root.service) root.service.resetInitialPose()
              }
            }

            Row {
              width: parent.width
              spacing: Style.space(6)

              Text {
                textFormat: Text.PlainText
                text: strings.t("gimbal.step")
                color: root.mutedFg
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
                anchors.verticalCenter: parent.verticalCenter
              }

              Repeater {
                model: [5, 15, 30]
                Button {
                  required property int modelData
                  text: modelData + "°"
                  bordered: true
                  selected: root.gimbalStep === modelData
                  foreground: root.fg; accent: root.accent
                  fontFamily: root.fontFamily; fontSize: Style.font.caption
                  horizontalPadding: Style.space(7); verticalPadding: Style.space(3)
                  onClicked: root.gimbalStep = modelData
                }
              }
            }

            Text {
              visible: root.awake && root.aiMode !== "none"
              textFormat: Text.PlainText
              text: strings.t("gimbal.aiHint")
              color: root.mutedFg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
              width: parent.width
            }
          }
        }
      }

      // ================================================================
      // IMAGE TAB
      // ================================================================
      Column {
        id: imageTab
        visible: root.activeTab === "image"
        width: bodyFlick.width
        spacing: Style.space(10)

        // --- Optics & HDR ---
        PanelSectionHeader {
          text: strings.t("section.optics")
          foreground: root.fg
          fontFamily: root.fontFamily
        }

        Row {
          width: parent.width
          Text {
            textFormat: Text.PlainText
            text: strings.t("image.hdr")
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - hdrSw.width
          }
          ToggleSwitch {
            id: hdrSw
            checked: root.hdr
            foreground: root.fg; accent: root.accent
            onToggled: if (root.service) root.service.setHdr(!root.hdr)
          }
        }

        Row {
          width: parent.width
          Text {
            textFormat: Text.PlainText
            text: strings.t("image.faceAe")
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - faceAeSw.width
          }
          ToggleSwitch {
            id: faceAeSw
            checked: root.faceAe
            foreground: root.fg; accent: root.accent
            onToggled: if (root.service) root.service.setFaceAe(!root.faceAe)
          }
        }

        Row {
          width: parent.width
          visible: root.imgCtrl("focus_auto") !== null
          Text {
            textFormat: Text.PlainText
            text: strings.t("image.focusAuto")
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - focusAutoSw.width
          }
          ToggleSwitch {
            id: focusAutoSw
            checked: root.imgVal("focus_auto", 1) !== 0
            foreground: root.fg; accent: root.accent
            onToggled: if (root.service) root.service.setImage("focus_auto", !checked)
          }
        }

        Column {
          width: parent.width
          visible: root.imgCtrl("focus_absolute") !== null
          opacity: root.imgInactive("focus_absolute") ? 0.45 : 1.0
          spacing: Style.space(2)

          Row {
            width: parent.width
            Text {
              textFormat: Text.PlainText
              text: strings.t("image.focusAbsolute")
              color: root.mutedFg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
              width: parent.width - focusValTxt.implicitWidth
            }
            Text {
              id: focusValTxt
              textFormat: Text.PlainText
              text: String(Math.round(focusSlider.liveValue))
              color: root.fg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }
          }
          PanelSlider {
            id: focusSlider
            width: parent.width
            enabled: !root.imgInactive("focus_absolute")
            bar: root.bar
            minimum: root.imgCtrl("focus_absolute") ? root.imgCtrl("focus_absolute").min : 0
            maximum: root.imgCtrl("focus_absolute") ? root.imgCtrl("focus_absolute").max : 100
            step: 1
            integer: true
            value: root.imgVal("focus_absolute", 0)
            onReleased: function(v) { if (root.service) root.service.setImage("focus_absolute", Math.round(v)) }
          }
        }

        PanelSeparator { foreground: root.fg }

        // --- Exposure ---
        PanelSectionHeader {
          text: strings.t("section.exposure")
          foreground: root.fg
          fontFamily: root.fontFamily
        }

        Row {
          width: parent.width
          visible: root.imgCtrl("auto_exposure") !== null
          Text {
            textFormat: Text.PlainText
            text: strings.t("image.exposureAuto")
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - expAutoSw.width
          }
          ToggleSwitch {
            id: expAutoSw
            checked: root.imgVal("auto_exposure", 0) !== 1
            foreground: root.fg; accent: root.accent
            onToggled: if (root.service) root.service.setImage("auto_exposure", checked ? 1 : 0)
          }
        }

        Column {
          width: parent.width
          visible: root.imgCtrl("exposure_time") !== null
          opacity: root.imgInactive("exposure_time") ? 0.45 : 1.0
          spacing: Style.space(2)

          Row {
            width: parent.width
            Text {
              textFormat: Text.PlainText
              text: strings.t("image.exposureTime")
              color: root.mutedFg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
              width: parent.width - expValTxt.implicitWidth
            }
            Text {
              id: expValTxt
              textFormat: Text.PlainText
              text: Commons.I18n.formatNumber(expSlider.liveValue / 10.0, 1) + " ms"
              color: root.fg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }
          }
          PanelSlider {
            id: expSlider
            width: parent.width
            enabled: !root.imgInactive("exposure_time")
            bar: root.bar
            minimum: root.imgCtrl("exposure_time") ? root.imgCtrl("exposure_time").min : 1
            maximum: root.imgCtrl("exposure_time") ? root.imgCtrl("exposure_time").max : 2500
            step: 10
            integer: true
            value: root.imgVal("exposure_time", 330)
            onReleased: function(v) { if (root.service) root.service.setImage("exposure_time", Math.round(v)) }
          }
        }

        Row {
          width: parent.width
          visible: root.imgCtrl("power_line_frequency") !== null
          spacing: Style.space(8)

          Text {
            textFormat: Text.PlainText
            text: strings.t("image.antiFlicker")
            color: root.mutedFg
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - flickerGroup.implicitWidth - parent.spacing
          }

          ButtonGroup {
            id: flickerGroup
            value: String(root.imgVal("power_line_frequency", 2))
            foreground: root.fg; accent: root.accent
            fontFamily: root.fontFamily; fontSize: Style.font.caption
            options: [
              { value: "0", label: strings.t("image.flickerOff") },
              { value: "1", label: "50 Hz" },
              { value: "2", label: "60 Hz" }
            ]
            onChanged: function(v) { if (root.service) root.service.setImage("power_line_frequency", Number(v)) }
          }
        }

        PanelSeparator { foreground: root.fg }

        // --- White Balance ---
        PanelSectionHeader {
          text: strings.t("section.whiteBalance")
          foreground: root.fg
          fontFamily: root.fontFamily
        }

        Row {
          width: parent.width
          visible: root.imgCtrl("white_balance_auto") !== null
          Text {
            textFormat: Text.PlainText
            text: strings.t("image.wbAuto")
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - wbAutoSw.width
          }
          ToggleSwitch {
            id: wbAutoSw
            checked: root.imgVal("white_balance_auto", 1) !== 0
            foreground: root.fg; accent: root.accent
            onToggled: if (root.service) root.service.setImage("white_balance_auto", !checked)
          }
        }

        Column {
          width: parent.width
          visible: root.imgCtrl("white_balance_temperature") !== null
          opacity: root.imgInactive("white_balance_temperature") ? 0.45 : 1.0
          spacing: Style.space(2)

          Row {
            width: parent.width
            Text {
              textFormat: Text.PlainText
              text: strings.t("image.wbTemp")
              color: root.mutedFg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
              width: parent.width - wbValTxt.implicitWidth
            }
            Text {
              id: wbValTxt
              textFormat: Text.PlainText
              text: Math.round(wbSlider.liveValue) + " K"
              color: root.fg
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }
          }
          PanelSlider {
            id: wbSlider
            width: parent.width
            enabled: !root.imgInactive("white_balance_temperature")
            bar: root.bar
            minimum: root.imgCtrl("white_balance_temperature") ? root.imgCtrl("white_balance_temperature").min : 2000
            maximum: root.imgCtrl("white_balance_temperature") ? root.imgCtrl("white_balance_temperature").max : 10000
            step: 100
            integer: true
            value: root.imgVal("white_balance_temperature", 5000)
            onReleased: function(v) { if (root.service) root.service.setImage("white_balance_temperature", Math.round(v)) }
          }
        }

        PanelSeparator { foreground: root.fg }

        // --- Picture sliders ---
        PanelSectionHeader {
          text: strings.t("section.picture")
          foreground: root.fg
          fontFamily: root.fontFamily
        }

        Repeater {
          model: [
            { key: "brightness", label: strings.t("image.brightness") },
            { key: "contrast", label: strings.t("image.contrast") },
            { key: "saturation", label: strings.t("image.saturation") },
            { key: "hue", label: strings.t("image.hue") },
            { key: "sharpness", label: strings.t("image.sharpness") },
            { key: "gain", label: strings.t("image.gain") },
            { key: "backlight_compensation", label: strings.t("image.backlight") }
          ]

          Column {
            required property var modelData
            readonly property var ctrl: root.imgCtrl(modelData.key)
            visible: ctrl !== null
            width: imageTab.width
            opacity: root.imgInactive(modelData.key) ? 0.45 : 1.0
            spacing: Style.space(2)

            Row {
              width: parent.width
              Text {
                textFormat: Text.PlainText
                text: modelData.label
                color: root.mutedFg
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
                width: parent.width - picValTxt.implicitWidth
              }
              Text {
                id: picValTxt
                textFormat: Text.PlainText
                text: String(Math.round(picSlider.liveValue))
                color: root.fg
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
              }
            }

            PanelSlider {
              id: picSlider
              width: parent.width
              enabled: !root.imgInactive(modelData.key)
              bar: root.bar
              minimum: ctrl ? ctrl.min : 0
              maximum: ctrl ? ctrl.max : 100
              step: ctrl ? ctrl.step : 1
              integer: true
              value: ctrl && ctrl.value !== null ? ctrl.value : 0
              onReleased: function(v) { if (root.service) root.service.setImage(modelData.key, Math.round(v)) }
            }
          }
        }

        Button {
          width: parent.width
          text: strings.t("image.resetDefaults")
          bordered: true
          foreground: root.fg
          accent: root.accent
          fontFamily: root.fontFamily
          fontSize: Style.font.caption
          verticalPadding: Style.space(6)
          onClicked: if (root.service) root.service.resetImageDefaults()
        }
      }
    }
  }
}
