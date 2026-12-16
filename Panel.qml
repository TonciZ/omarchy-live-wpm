import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Panel {
  id: root
  moduleName: "io.github.tonciz.live-wpm"
  ipcTarget: "io.github.tonciz.live-wpm.panel"

  readonly property var svc: bar && bar.shell && typeof bar.shell.serviceFor === "function"
    ? bar.shell.serviceFor("io.github.tonciz.live-wpm") : null
  readonly property var st: svc ? svc.stats : null
  readonly property var cfg: st ? st.settings : null
  readonly property var ranges: st ? st.ranges : null
  readonly property bool paused: st ? st.paused === true : false
  readonly property bool pauseUnsaved: st ? st.pause_saved === false : false
  readonly property bool ignored: st ? st.ignored === true : false
  readonly property bool idle: st ? st.idle === true : true
  readonly property var liveWpm: st ? st.live : null
  readonly property color fg: root.bar ? root.bar.foreground : "white"
  readonly property bool typing: !root.idle && !root.paused && !root.ignored
  property color green: "#2d9a48"
  FileView {
    id: themeFile
    path: Commons.Color.currentThemePath + "/colors.toml"
    printErrors: false
    onLoaded: {
      var match = text().match(/^\s*(?:green|color2)\s*=\s*["']?(#[0-9A-Fa-f]{6})/m)
      root.green = match ? match[1] : "#2d9a48"
    }
  }
  FileView {
    path: Commons.Color.stateHome + "/omarchy/current/theme.generation"
    watchChanges: true
    printErrors: false
    onFileChanged: { reload(); themeFile.reload() }
  }
  readonly property color dim: Qt.darker(fg, 1.4)
  readonly property string fontFamily: root.bar ? root.bar.fontFamily : Style.font.family

  function n(v) { return v === null || v === undefined ? "–" : String(Math.round(v)) }
  function fmt(key, v) {
    if (key === "pause_cutoff_ms" || key === "end_hesitation_ms") return (v / 1000).toFixed(2) + " s"
    if (key === "end_trim_keys") return v === 0 ? "off" : v + (v === 1 ? " key" : " keys")
    if (key === "min_burst_keys") return v + " keys"
    if (key === "peak_min_chars") return v + " chars"
    return v + " s"
  }
  function prettyPattern(p) {
    return String(p).replace(/\.\*/g, "…").replace(/\\(.)/g, "$1")
  }
  function dur(s) {
    if (!s) return "0m"
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60)
    return h > 0 ? h + "h " + m + "m" : (m > 0 ? m + "m" : s + "s")
  }

  readonly property string stateText: {
    if (!st) return svc && svc.status === "error" ? "Reader stopped" : "Starting"
    if (st.status === "permission-denied") return "No keyboard access (input group)"
    if (st.status !== "ready") return "No keyboard found"
    if (paused) return pauseUnsaved ? "Paused, but not saved" : "Paused"
    if (ignored) return st.ignored_by === "title" ? "Ignored window title" : "Ignored app"
    if (idle) return "Idle"
    return "Typing"
  }
  readonly property string stateSuffix: root.st && root.st.status === "ready" && !root.paused && root.ignored
    && root.st.ignored_by !== "title" ? " · " + root.st.app : ""

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "  " + (root.paused ? "󰏤 wpm" : root.n(root.liveWpm) + " wpm")
    fontSize: Style.font.caption
    horizontalMargin: 6
    dimmed: root.liveWpm === null && !root.paused
    active: root.pauseUnsaved
    tooltipText: "Typing speed: " + root.stateText + root.stateSuffix
      + (root.st && root.st.today && root.st.today.wpm !== null && root.st.today.wpm !== undefined
        ? "  ·  today " + root.n(root.st.today.wpm) + " wpm, " + root.dur(root.st.today.active_s) : "")
      + (root.st === null && root.svc && root.svc.detail
        ? " · " + (root.svc.detail.length > 80 ? root.svc.detail.slice(0, 80) + "…" : root.svc.detail) : "")
      + (root.st ? (root.paused ? "  ·  right-click resumes" : "  ·  right-click pauses, middle-click opens history") : "")
    onPressed: function(b) {
      if (root.svc && root.st && b === Qt.RightButton) root.svc.togglePause()
      else if (root.svc && root.st && b === Qt.MiddleButton) root.svc.openReport()
      else root.toggle()
    }

    Rectangle {
      width: Math.max(5, Math.round(Style.font.caption * 0.45))
      height: width
      radius: width / 2
      color: root.green
      visible: root.typing
      anchors.verticalCenter: parent.verticalCenter
      anchors.left: parent.left
      anchors.leftMargin: button.horizontalMargin + Math.round(Style.font.caption * 0.3)
    }
  }

  property string cursorKey: ""
  property string armed: ""
  property bool pressHeld: false
  property var sliderRows: ({})
  readonly property var cursorKeys: {
    var k = ["s0", "s1", "s2", "pause", "reset", "defaults", "history"]
    var apps = root.cfg ? root.cfg.ignore_apps : []
    for (var i = 0; i < apps.length; i++) k.push("ig:" + apps[i])
    k.push("ignore")
    return k
  }
  readonly property string cur: cursorKeys.indexOf(cursorKey) >= 0 ? cursorKey : ""
  onOpenedChanged: {
    flushSliders()
    cursorKey = ""
    armed = ""
    pressHeld = false
  }

  function flushSliders() {
    for (var k in sliderRows) if (sliderRows[k]) sliderRows[k].flush()
  }
  function isSlider(k) { return /^s[0-9]$/.test(k) }
  function needsTwo(k) { return k === "reset" || k === "defaults" || k.indexOf("ig:") === 0 }
  function stopEnabled(k) {
    if (isSlider(k)) return root.st !== null
    if (k === "pause") return pauseButton.enabled
    if (k === "reset") return resetButton.enabled
    if (k === "defaults") return defaultsButton.enabled
    if (k === "history") return historyButton.enabled
    if (k === "ignore") return ignoreButton.enabled
    return k.indexOf("ig:") === 0 && !!root.svc
  }
  function setCursor(k) {
    if (k === cursorKey) return
    if (isSlider(cursorKey) && sliderRows[cursorKey]) sliderRows[cursorKey].flush()
    armed = ""
    cursorKey = k
  }
  function moveCursor(d) {
    var keys = cursorKeys, n = keys.length
    var i = keys.indexOf(cursorKey)
    if (i < 0) i = d > 0 ? -1 : n
    for (var step = 0; step < n; step++) {
      i = ((i + d) % n + n) % n
      if (stopEnabled(keys[i])) { setCursor(keys[i]); return }
    }
  }
  function press(k) {
    if (k === "" || !stopEnabled(k)) return
    if (needsTwo(k) && armed !== k) { armed = k; return }
    armed = ""
    if (isSlider(k)) { if (sliderRows[k]) sliderRows[k].flush(); return }
    if (!root.svc) return
    if (k === "pause") root.svc.togglePause()
    else if (k === "reset") root.svc.resetSession()
    else if (k === "defaults") root.svc.resetDefaults()
    else if (k === "history") { root.svc.openReport(); root.close() }
    else if (k === "ignore") root.svc.ignoreCurrent()
    else if (k.indexOf("ig:") === 0) { root.svc.ignoreRemove(k.slice(3)); cursorKey = "" }
  }

  component CursorRing: Rectangle {
    anchors.fill: parent
    z: 10
    color: "transparent"
    border.width: 2
    border.color: root.fg
    radius: Style.cornerRadius
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(390))
    contentHeight: panel.fittedContentHeight(column.implicitHeight)

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(d) { root.moveCursor(d) }
      onMoveRequested: function(dx, dy) {
        if (dy !== 0) root.moveCursor(dy)
        else if (root.isSlider(root.cur) && root.sliderRows[root.cur]) root.sliderRows[root.cur].nudge(dx)
      }
      onActivateRequested: {
        if (root.pressHeld) return
        root.pressHeld = true
        root.press(root.cur)
      }
      Keys.onReleased: function(event) {
        if (!event.isAutoRepeat && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space))
          root.pressHeld = false
      }

      Column {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        spacing: Style.space(12)

        Column {
          width: parent.width
          spacing: Style.space(2)
          Text {
            textFormat: Text.PlainText
            text: "Live WPM"
            color: root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.title
            font.bold: true
          }
          Text {
            textFormat: Text.PlainText
            text: root.stateText.toUpperCase() + root.stateSuffix
            color: (root.st ? root.st.status !== "ready" : (!!root.svc && root.svc.status === "error"))
              ? (root.bar ? root.bar.urgent : root.fg) : root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            font.bold: true
            font.letterSpacing: 1.2
            elide: Text.ElideRight
            width: parent.width
          }
          Text {
            visible: root.st === null && root.svc && root.svc.status === "error" && root.svc.detail !== ""
            text: root.svc ? root.svc.detail : ""
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            elide: Text.ElideRight
            width: parent.width
            textFormat: Text.PlainText
          }
          Text {
            visible: root.pauseUnsaved
            text: root.paused
              ? "The pause could not be saved, so counting may be on again after a restart. Is the disk full or read-only? It keeps trying."
              : "Counting is on, but that could not be saved. It starts paused after a restart."
            color: root.bar ? root.bar.urgent : root.fg
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
            width: parent.width
            textFormat: Text.PlainText
          }
          Text {
            visible: root.st !== null && root.st.status === "permission-denied"
            text: "Add yourself to the input group, then log in again:\nsudo gpasswd -a \"$USER\" input"
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            wrapMode: Text.WordWrap
            width: parent.width
            textFormat: Text.PlainText
          }
        }

        Row {
          width: parent.width
          Repeater {
            model: [
              { label: "LIVE", value: root.liveWpm },
              { label: "SESSION", value: root.st ? root.st.session.wpm : null },
              { label: "SESSION PEAK", value: root.st ? root.st.session.peak : null }
            ]
            Column {
              required property var modelData
              width: column.width / 3
              Text {
                textFormat: Text.PlainText
                text: root.n(modelData.value)
                color: root.fg
                font.family: root.fontFamily
                font.pixelSize: Style.font.display
                font.bold: true
              }
              Text {
                textFormat: Text.PlainText
                text: modelData.label
                color: root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
                font.bold: true
              }
            }
          }
        }

        PanelSeparator { foreground: root.fg }

        PanelSectionHeader { text: "HISTORY  ·  WPM / PEAK / TYPING TIME"; foreground: root.fg; fontFamily: root.fontFamily }

        Column {
          width: parent.width
          spacing: Style.space(4)
          Repeater {
            model: [
              { label: "Today", key: "today" },
              { label: "This week", key: "week" },
              { label: "This month", key: "month" },
              { label: "This year", key: "year" },
              { label: "All time", key: "all" }
            ]
            Row {
              required property var modelData
              readonly property var d: root.st ? root.st[modelData.key] : null
              width: column.width
              Text {
                textFormat: Text.PlainText
                width: parent.width * 0.4
                text: modelData.label
                color: root.fg
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width * 0.2
                text: root.n(d ? d.wpm : null)
                color: root.fg
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
                font.bold: true
                horizontalAlignment: Text.AlignRight
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width * 0.2
                text: root.n(d ? d.peak : null)
                color: root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
                horizontalAlignment: Text.AlignRight
              }
              Text {
                textFormat: Text.PlainText
                width: parent.width * 0.2
                text: root.dur(d ? d.active_s : 0)
                color: root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
                horizontalAlignment: Text.AlignRight
              }
            }
          }
        }

        PanelSeparator { foreground: root.fg }

        PanelSectionHeader { text: "SETTINGS  ·  HISTORY IS RECALCULATED"; foreground: root.fg; fontFamily: root.fontFamily }

        Repeater {
          model: [
            { key: "pause_cutoff_ms", label: "Pause cutoff", hint: "longer gaps are not typing", step: 50 },
            { key: "end_trim_keys", label: "End trim", hint: "hesitation before the last keys", step: 1 },
            { key: "live_window_s", label: "Live window", hint: "recent typing in the live number", step: 5 }
          ]
          Item {
            id: settingRow
            required property var modelData
            required property int index
            readonly property string stopKey: "s" + index
            readonly property var range: root.ranges ? root.ranges[modelData.key] : [0, 1, 0]
            readonly property real current: root.cfg ? root.cfg[modelData.key] : range[2]
            function snap(v) {
              var s = modelData.step
              return Math.max(range[0], Math.min(range[1], Math.round(v / s) * s))
            }
            property var pending: null
            function save() {
              if (pending === null) return
              var v = pending
              pending = null
              if (v !== current && root.svc) root.svc.setSetting(modelData.key, v)
            }
            function nudge(dx) {
              if (root.st === null) return
              root.armed = ""
              pending = snap((pending === null ? slider.liveValue : pending) + dx * modelData.step)
              slider.liveValue = pending
              saveTimer.restart()
            }
            onCurrentChanged: if (pending !== null) Qt.callLater(function() { if (pending !== null) slider.liveValue = pending })
            function flush() {
              if (!saveTimer.running) return
              saveTimer.stop()
              save()
            }
            Component.onCompleted: root.sliderRows[stopKey] = settingRow
            Component.onDestruction: if (root.sliderRows[stopKey] === settingRow) delete root.sliderRows[stopKey]
            width: column.width
            implicitHeight: rowColumn.implicitHeight
            Timer {
              id: saveTimer
              interval: 700
              onTriggered: settingRow.save()
            }
            CursorSurface {
              anchors.fill: parent
              anchors.margins: -Style.space(5)
              hasCursor: root.cur === settingRow.stopKey
              foreground: root.fg
            }
            CursorRing {
              anchors.margins: -Style.space(5)
              visible: root.cur === settingRow.stopKey
            }
            Column {
              id: rowColumn
              width: parent.width
              spacing: Style.space(2)
              Item {
                width: parent.width
                implicitHeight: labelText.implicitHeight
                Text {
                  textFormat: Text.PlainText
                  id: labelText
                  text: settingRow.modelData.label + "  "
                  color: root.fg
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.bodySmall
                }
                Text {
                  textFormat: Text.PlainText
                  anchors.left: labelText.right
                  anchors.right: valueText.left
                  anchors.rightMargin: Style.space(6)
                  anchors.baseline: labelText.baseline
                  elide: Text.ElideRight
                  text: settingRow.modelData.hint
                  color: root.dim
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.caption
                }
                Text {
                  textFormat: Text.PlainText
                  id: valueText
                  anchors.right: parent.right
                  text: root.st === null ? "–" : root.fmt(settingRow.modelData.key, settingRow.snap(slider.liveValue))
                    + (settingRow.current === settingRow.range[2] ? "" : "  ·  def " + root.fmt(settingRow.modelData.key, settingRow.range[2]))
                  color: root.fg
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.bodySmall
                  font.bold: true
                }
              }
              PanelSlider {
                id: slider
                width: parent.width
                bar: root.bar
                minimum: settingRow.range[0]
                maximum: settingRow.range[1]
                step: settingRow.modelData.step
                integer: true
                value: settingRow.current
                enabled: root.st !== null
                onReleased: function(v) {
                  root.armed = ""
                  saveTimer.stop()
                  settingRow.pending = null
                  var snapped = settingRow.snap(v)
                  if (snapped !== settingRow.current && root.svc) root.svc.setSetting(settingRow.modelData.key, snapped)
                }
              }
            }
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(6)
          Button {
            id: pauseButton
            width: (parent.width - 2 * parent.spacing) / 3
            text: root.paused ? "▶ Resume" : "Pause"
            fontSize: Style.font.bodySmall
            foreground: root.fg
            fontFamily: root.fontFamily
            bordered: true
            active: root.paused
            enabled: root.st !== null || (!!root.svc && root.svc.status !== "error")
            opacity: enabled ? 1 : 0.4
            hasCursor: root.cur === "pause"
            onClicked: root.press("pause")
            CursorRing { visible: root.cur === "pause" }
          }
          Button {
            id: resetButton
            width: (parent.width - 2 * parent.spacing) / 3
            text: root.armed === "reset" ? "Press again" : "Reset session"
            fontSize: Style.font.bodySmall
            foreground: root.fg
            fontFamily: root.fontFamily
            bordered: true
            enabled: root.st !== null || (!!root.svc && root.svc.status !== "error")
            opacity: enabled ? 1 : 0.4
            hasCursor: root.cur === "reset"
            onClicked: root.press("reset")
            CursorRing { visible: root.cur === "reset" }
          }
          Button {
            id: defaultsButton
            width: (parent.width - 2 * parent.spacing) / 3
            text: root.armed === "defaults" ? "Press again" : "Reset defaults"
            fontSize: Style.font.bodySmall
            foreground: root.fg
            fontFamily: root.fontFamily
            bordered: true
            enabled: root.st !== null || (!!root.svc && root.svc.status !== "error")
            opacity: enabled ? 1 : 0.4
            hasCursor: root.cur === "defaults"
            onClicked: root.press("defaults")
            CursorRing { visible: root.cur === "defaults" }
          }
        }

        Button {
          id: historyButton
          width: parent.width
          text: "Open history in browser"
          iconText: "󰄨"
          fontSize: Style.font.bodySmall
          foreground: root.fg
          fontFamily: root.fontFamily
          bordered: true
          enabled: root.st !== null
          opacity: enabled ? 1 : 0.4
          hasCursor: root.cur === "history"
          onClicked: root.press("history")
          CursorRing { visible: root.cur === "history" }
        }

        PanelSeparator { foreground: root.fg }

        PanelSectionHeader { text: "IGNORED APPS  ·  APP OR WINDOW TITLE"; foreground: root.fg; fontFamily: root.fontFamily }

        Column {
          width: parent.width
          spacing: Style.space(2)
          Repeater {
            model: root.cfg ? root.cfg.ignore_apps : []
            Item {
              id: ignoreRow
              required property var modelData
              readonly property string stopKey: "ig:" + modelData
              readonly property bool isArmed: root.armed === stopKey
              width: column.width
              implicitHeight: removeButton.height
              Text {
                textFormat: Text.PlainText
                anchors.left: parent.left
                anchors.right: removeButton.left
                anchors.verticalCenter: parent.verticalCenter
                text: ignoreRow.isArmed ? "Press again to stop ignoring" : root.prettyPattern(modelData)
                elide: Text.ElideRight
                color: root.fg
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
              }
              PanelActionButton {
                id: removeButton
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                iconText: "󰅖"
                tooltipText: "Stop ignoring"
                foreground: ignoreRow.isArmed && root.bar ? root.bar.urgent : root.fg
                hoverColor: root.bar ? root.bar.urgent : root.fg
                fontFamily: root.fontFamily
                hasCursor: root.cur === ignoreRow.stopKey
                onClicked: root.press(ignoreRow.stopKey)
              }
              CursorRing {
                anchors.leftMargin: -Style.space(5)
                anchors.rightMargin: -Style.space(5)
                visible: root.cur === ignoreRow.stopKey
              }
            }
          }
          Text {
            textFormat: Text.PlainText
            visible: root.cfg && root.cfg.ignore_apps.length === 0
            text: "Nothing ignored"
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.bodySmall
          }
        }

        Button {
          id: ignoreButton
          width: parent.width
          readonly property string app: root.st ? String(root.st.app || "") : ""
          readonly property bool appIgnored: root.ignored && root.st && root.st.ignored_by !== "title"
          text: app === "" ? "Ignore current app" : (appIgnored ? "Already ignored: " : "Ignore current app: ") + app
          fontSize: Style.font.bodySmall
          foreground: root.fg
          fontFamily: root.fontFamily
          bordered: true
          enabled: app !== "" && !appIgnored
          opacity: enabled ? 1 : 0.4
          hasCursor: root.cur === "ignore"
          onClicked: root.press("ignore")
          CursorRing { visible: root.cur === "ignore" }
        }
      }
    }
  }
}
