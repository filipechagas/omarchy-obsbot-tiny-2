import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.filipechagas.obsbot-tiny2"

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  readonly property var cameraService: bar && bar.shell
    ? bar.shell.serviceFor("io.github.filipechagas.obsbot-tiny2") : null
  readonly property bool connected: cameraService ? cameraService.connected : false
  readonly property bool awake: cameraService ? cameraService.awake : false
  readonly property string status: cameraService ? cameraService.status : "disconnected"
  readonly property string aiMode: cameraService ? cameraService.aiMode : "none"
  readonly property bool trackingActive: awake && aiMode !== "none" && aiMode !== "transitioning"

  property bool popupOpen: false

  function close() { popupOpen = false }

  readonly property string iconGlyph: {
    if (!connected) return "󰗟"
    if (!awake) return "󰖑"
    return trackingActive ? "󰋾" : "󰄀"
  }

  readonly property string tooltipLabel: {
    var statusText = strings.t("status." + status)
    if (awake && trackingActive)
      return "OBSBOT Tiny 2 · " + statusText + " (" + strings.t("ai." + aiMode) + ")"
    return "OBSBOT Tiny 2 · " + statusText
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.iconGlyph
    slotSize: Style.bar.iconSlot
    tooltipText: root.tooltipLabel
    active: root.awake
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton) {
        root.popupOpen = !root.popupOpen
      } else if (mouseButton === Qt.MiddleButton && root.cameraService) {
        root.cameraService.refresh(true)
      }
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: fittedContentWidth(Style.space(380))
    contentHeight: fittedContentHeight(panelLoader.item ? panelLoader.item.implicitHeight : Style.space(220))

    onOpenChanged: {
      if (root.cameraService) {
        root.cameraService.panelOpen = open
        if (open) root.cameraService.refresh(true)
      }
    }

    Loader {
      id: panelLoader
      anchors.fill: parent
      source: Qt.resolvedUrl("Panel.qml")
      onLoaded: {
        item.service = root.cameraService
        item.bar = root.bar
        item.maxBodyHeight = Qt.binding(function() {
          var cap = popup.availableCardHeight > 0 ? popup.availableCardHeight : 760
          return Math.max(Style.space(260), cap - popup.verticalContentInset - Style.space(96))
        })
      }
    }
  }

  onCameraServiceChanged: {
    if (panelLoader.item) panelLoader.item.service = cameraService
  }
  onBarChanged: {
    if (panelLoader.item) panelLoader.item.bar = bar
  }
}
