import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    property string activeProfile: "balanced"
    property string activeCurve: "Normal"
    property string uiLanguage: "pt"
    property string cpuTemp: "--"
    property string gpuTemp: "--"
    property string cpuRpm: "0"
    property string gpuRpm: "0"
    property bool switching: false

    function tr(portuguese, english) {
        return uiLanguage === "en" ? english : portuguese;
    }

    function curveLabel(curve) {
        if (uiLanguage !== "en") return curve;
        switch (curve) {
            case "Silenciosa": return "Quiet";
            case "Normal": return "Balanced";
            case "Desempenho": return "Performance";
            case "Personalizado": return "Custom";
            default: return curve;
        }
    }

    function shortMode(prof) {
        if (uiLanguage === "en") {
            switch (prof) {
                case "low-power": return "ECO";
                case "quiet": return "QUI";
                case "balanced": return "BAL";
                case "balanced-performance": return "PER";
                case "performance":
                case "turbo": return "TUR";
                default: return prof.toUpperCase().slice(0, 3);
            }
        }
        switch (prof) {
            case "low-power": return "ECO";
            case "quiet": return "SIL";
            case "balanced": return "NOR";
            case "balanced-performance": return "DES";
            case "performance":
            case "turbo": return "TUR";
            default: return prof.toUpperCase().slice(0, 3);
        }
    }

    function modeColor(prof) {
        switch (prof) {
            case "low-power": return "#00e676";
            case "quiet": return "#00c8ff";
            case "balanced": return "#d8dde6";
            case "balanced-performance": return "#ff8c00";
            case "performance":
            case "turbo": return "#e60023";
            default: return "#e60023";
        }
    }

    function refreshStatus() {
        if (switching) return;
        statusSource.connectSource("python3 -c \"import json,os; p=os.path.expanduser('~/.config/damx/live_status.json'); l=os.path.expanduser('~/.config/damx/ui.json'); d=json.load(open(p)) if os.path.exists(p) else {}; c=json.load(open(l)) if os.path.exists(l) else {}; d['language']=c.get('language','pt'); print(json.dumps(d))\"");
    }

    function setMode(prof) {
        switching = true;
        activeProfile = prof;
        execSource.connectSource("QT_QPA_PLATFORM='wayland;xcb' damx-manager --set-mode '" + prof + "'");
        refreshTimer.restart();
    }

    function openMainApp() {
        execSource.connectSource("damx-manager");
    }

    Plasma5Support.DataSource {
        id: statusSource
        engine: "executable"
        onNewData: function(sourceName, data) {
            var stdout = (data["stdout"] || "").trim();
            disconnectSource(sourceName);
            if (!stdout || root.switching) return;
            try {
                var obj = JSON.parse(stdout);
                if (obj.language === "en" || obj.language === "pt") root.uiLanguage = obj.language;
                if (obj.profile) root.activeProfile = obj.profile;
                if (obj.curve) root.activeCurve = obj.curve;
                if (obj.cpu_temp !== undefined) root.cpuTemp = Math.round(obj.cpu_temp).toString();
                if (obj.gpu_temp !== undefined) root.gpuTemp = Math.round(obj.gpu_temp).toString();
                if (obj.cpu_rpm !== undefined) root.cpuRpm = obj.cpu_rpm.toString();
                if (obj.gpu_rpm !== undefined) root.gpuRpm = obj.gpu_rpm.toString();
            } catch (e) {}
        }
    }

    Plasma5Support.DataSource {
        id: execSource
        engine: "executable"
        onNewData: function(sourceName, data) {
            disconnectSource(sourceName);
            root.switching = false;
            root.refreshStatus();
        }
    }

    Timer {
        id: refreshTimer
        interval: 2500
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.refreshStatus()
    }

    compactRepresentation: MouseArea {
        id: compactRoot
        Layout.minimumWidth: compactRow.implicitWidth + 12
        Layout.preferredWidth: compactRow.implicitWidth + 14
        Layout.minimumHeight: Kirigami.Units.iconSizes.small
        onClicked: root.expanded = !root.expanded

        RowLayout {
            id: compactRow
            anchors.centerIn: parent
            spacing: 6

            Rectangle {
                width: 8
                height: 8
                radius: 4
                color: root.modeColor(root.activeProfile)
            }

            PlasmaComponents.Label {
                text: root.shortMode(root.activeProfile) + "  " + root.cpuTemp + "°/" + root.gpuTemp + "°"
                font.bold: false
                font.weight: Font.Light
                font.pointSize: 9
            }
        }
    }

    fullRepresentation: Item {
        Layout.minimumWidth: 270
        Layout.minimumHeight: 295
        Layout.preferredWidth: 280
        Layout.preferredHeight: 305

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                PlasmaComponents.Label {
                    text: "DAMX NITROSENSE"
                    font.bold: false
                    font.weight: Font.Normal
                    font.pointSize: 10
                    color: "#ff2e4c"
                    Layout.fillWidth: true
                }
                PlasmaComponents.Label {
                    text: root.curveLabel(root.activeCurve)
                    font.pointSize: 8
                    opacity: 0.75
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                PlasmaComponents.Label {
                    text: "CPU: " + root.cpuTemp + "°C (" + root.cpuRpm + " RPM)"
                    font.bold: false
                    font.weight: Font.Normal
                    font.pointSize: 9
                    color: "#00c8ff"
                    Layout.fillWidth: true
                }
                PlasmaComponents.Label {
                    text: "GPU: " + root.gpuTemp + "°C (" + root.gpuRpm + " RPM)"
                    font.bold: false
                    font.weight: Font.Normal
                    font.pointSize: 9
                    color: "#ff455e"
                }
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }

            Repeater {
                model: [
                    { id: "low-power", pt: "Eco (Economia)", en: "Eco (Power Saving)" },
                    { id: "quiet", pt: "Silenciosa (Quiet)", en: "Quiet" },
                    { id: "balanced", pt: "Normal (Equilibrado)", en: "Balanced" },
                    { id: "balanced-performance", pt: "Desempenho (Gamer)", en: "Performance (Gaming)" }
                ]
                delegate: PlasmaComponents.Button {
                    Layout.fillWidth: true
                    text: (root.activeProfile === modelData.id ? "●  " : "") + root.tr(modelData.pt, modelData.en)
                    highlighted: root.activeProfile === modelData.id
                    onClicked: root.setMode(modelData.id)
                }
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }

            PlasmaComponents.Button {
                Layout.fillWidth: true
                text: root.tr("Abrir Painel Completo", "Open Full Dashboard")
                icon.name: "configure"
                onClicked: {
                    root.expanded = false;
                    root.openMainApp();
                }
            }
        }
    }
}
