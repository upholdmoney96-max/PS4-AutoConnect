import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Controls.Material
import org.streetpea.chiaking

DialogView {
    id: dialog
    title: "CONFIGURAÇÕES PS"
    header: "STREAM • IMAGEM • REDE"
    buttonVisible: true
    buttonText: "SALVAR CONFIGURAÇÕES"

    Material.theme: Material.Dark
    Material.accent: "#2F80FF"

    property bool remoteMode: false
    property int activeResolution: remoteMode ? Chiaki.settings.resolutionRemotePS4 : Chiaki.settings.resolutionLocalPS4
    property int activeFps: remoteMode ? Chiaki.settings.fpsRemotePS4 : Chiaki.settings.fpsLocalPS4
    property int activeBitrate: remoteMode ? Chiaki.settings.bitrateRemotePS4 : Chiaki.settings.bitrateLocalPS4

    function defaultBitrateMbps() {
        // Keep WAN use conservative; on the home LAN the Samsung Book can
        // request a higher 1080p profile when the network allows it.
        if (remoteMode) {
            switch (activeResolution) {
            case 1: return 2;
            case 2: return 4;
            case 3: return 8;
            default: return 12;
            }
        }
        switch (activeResolution) {
        case 1: return 2;
        case 2: return 6;
        case 3: return 10;
        default: return 20;
        }
    }

    function setResolution(value) {
        if (remoteMode) {
            Chiaki.settings.resolutionRemotePS4 = value;
            Chiaki.settings.bitrateRemotePS4 = 0;
        } else {
            Chiaki.settings.resolutionLocalPS4 = value;
            Chiaki.settings.bitrateLocalPS4 = 0;
        }
    }

    function setFps(value) {
        if (remoteMode)
            Chiaki.settings.fpsRemotePS4 = value;
        else
            Chiaki.settings.fpsLocalPS4 = value;
    }

    function setBitrate(value) {
        if (remoteMode)
            Chiaki.settings.bitrateRemotePS4 = Math.round(value * 1000);
        else
            Chiaki.settings.bitrateLocalPS4 = Math.round(value * 1000);
    }

    function decoderValues() {
        var values = ["", "auto"];
        var available = Chiaki.settings.availableDecoders;
        for (var i = 0; i < available.length; ++i) {
            var value = available[i];
            if (value !== "none" && value !== "auto" && values.indexOf(value) < 0)
                values.push(value);
        }
        return values;
    }

    function decoderLabels() {
        var labels = ["Software • compatibilidade", "Automático • GPU"];
        var values = decoderValues();
        for (var i = 2; i < values.length; ++i) {
            var value = values[i];
            if (value === "d3d11va")
                labels.push("D3D11VA • Intel UHD • Windows");
            else
                labels.push(value.toUpperCase());
        }
        return labels;
    }

    function decoderIndex() {
        var selected = Chiaki.settings.decoder;
        if (selected === "none" || selected === "")
            selected = "";
        var index = decoderValues().indexOf(selected);
        return index < 0 ? 0 : index;
    }

    function setVideoPreset(index) {
        Chiaki.settings.videoPreset = index;
        switch (index) {
        case 0: Chiaki.window.videoPreset = ChiakiWindow.VideoPreset.Fast; break;
        case 1: Chiaki.window.videoPreset = ChiakiWindow.VideoPreset.Default; break;
        case 2: Chiaki.window.videoPreset = ChiakiWindow.VideoPreset.HighQuality; break;
        case 3: Chiaki.window.videoPreset = ChiakiWindow.VideoPreset.HighQualitySpatial; break;
        case 4: Chiaki.window.videoPreset = ChiakiWindow.VideoPreset.HighQualityAdvancedSpatial; break;
        case 5: Chiaki.window.videoPreset = ChiakiWindow.VideoPreset.Custom; break;
        }
    }

    onAccepted: {
        if (Chiaki.settings.saveSettings()) {
            dialog.header = "CONFIGURAÇÕES SALVAS"
            dialog.buttonText = "SALVO"
        } else {
            dialog.header = "NÃO FOI POSSÍVEL SALVAR"
            dialog.buttonText = "TENTAR NOVAMENTE"
        }
    }

    ColumnLayout {
        id: settingsPage
        anchors.fill: parent
        anchors.margins: 24
        spacing: 14

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Label {
                    text: "AJUSTE SUA EXPERIÊNCIA"
                    color: "#F3F7FF"
                    font.family: "Segoe UI"
                    font.pixelSize: 17
                    font.bold: true
                }
                Label {
                    text: "Perfil ajustado para Samsung Book • i3-10110U • Intel UHD • 1080p/60"
                    color: "#8EA4C3"
                    font.family: "Segoe UI"
                    font.pixelSize: 11
                }
            }

            ComboBox {
                id: connectionMode
                Layout.preferredWidth: 210
                model: ["REDE LOCAL", "ACESSO REMOTO"]
                currentIndex: dialog.remoteMode ? 1 : 0
                onActivated: dialog.remoteMode = currentIndex === 1
            }
        }

        TabBar {
            id: sections
            Layout.fillWidth: true
            TabButton { text: "IMAGEM E FPS" }
            TabButton { text: "REDE E DESEMPENHO" }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: sections.currentIndex

            Flickable {
                clip: true
                contentWidth: width
                contentHeight: videoColumn.implicitHeight
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: videoColumn
                    width: parent.width
                    spacing: 13

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 214
                        radius: 15
                        color: "#101C2D"
                        border.color: "#263B59"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 13

                            Label {
                                text: "QUALIDADE DO STREAM"
                                color: "#78AEFF"
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                                font.bold: true
                                font.letterSpacing: 1.5
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2
                                columnSpacing: 16
                                rowSpacing: 10

                                Label {
                                    text: "Resolução"
                                    color: "#E5EDF9"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 12
                                }
                                ComboBox {
                                    Layout.fillWidth: true
                                    model: ["360p", "540p", "720p", "1080p • PS4 Pro"]
                                    currentIndex: dialog.activeResolution - 1
                                    onActivated: dialog.setResolution(index + 1)
                                }

                                Label {
                                    text: "Taxa de quadros"
                                    color: "#E5EDF9"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 12
                                }
                                ComboBox {
                                    Layout.fillWidth: true
                                    model: ["30 FPS", "60 FPS"]
                                    currentIndex: Math.max(0, (dialog.activeFps / 30) - 1)
                                    onActivated: dialog.setFps((index + 1) * 30)
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                text: "O perfil de 60 FPS depende do jogo e do sinal enviado pelo console. O PS não inventa quadros para simular 60 FPS."
                                color: "#8FA5C3"
                                wrapMode: Text.WordWrap
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 145
                        radius: 15
                        color: "#101C2D"
                        border.color: "#263B59"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 11

                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.fillWidth: true
                                    text: "BITRATE DE VÍDEO"
                                    color: "#78AEFF"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 10
                                    font.bold: true
                                    font.letterSpacing: 1.4
                                }
                                Label {
                                    text: (bitrateSlider.value).toFixed(0) + " Mbps"
                                    color: "#F3F7FF"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 14
                                    font.bold: true
                                }
                            }

                            Slider {
                                id: bitrateSlider
                                Layout.fillWidth: true
                                from: 2
                                to: 50
                                stepSize: 1
                                value: dialog.activeBitrate > 0 ? dialog.activeBitrate / 1000 : dialog.defaultBitrateMbps()
                                onMoved: dialog.setBitrate(value)
                            }

                            Label {
                                Layout.fillWidth: true
                                text: dialog.remoteMode
                                      ? "No acesso remoto, o padrão de 1080p é 12 Mbps para reduzir oscilações. Aumente somente se a conexão estiver estável."
                                      : "Na rede local, o padrão de 1080p é 20 Mbps. Use cabo Gigabit ou Wi‑Fi de 5 GHz; reduza o valor se houver perda de pacotes."
                                color: "#8FA5C3"
                                wrapMode: Text.WordWrap
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                            }
                        }
                    }
                }
            }

            Flickable {
                clip: true
                contentWidth: width
                contentHeight: performanceColumn.implicitHeight
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: performanceColumn
                    width: parent.width
                    spacing: 13

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 188
                        radius: 15
                        color: "#101C2D"
                        border.color: "#263B59"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 12

                            Label {
                                text: "DECODIFICAÇÃO E RENDERIZAÇÃO"
                                color: "#78AEFF"
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                                font.bold: true
                                font.letterSpacing: 1.2
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.preferredWidth: 170
                                    text: "Decodificador de vídeo"
                                    color: "#E5EDF9"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 11
                                }
                                ComboBox {
                                    Layout.fillWidth: true
                                    model: dialog.decoderLabels()
                                    currentIndex: dialog.decoderIndex()
                                    onActivated: Chiaki.settings.decoder = dialog.decoderValues()[index]
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                text: Chiaki.settings.decoder === "none" || Chiaki.settings.decoder === ""
                                      ? "Modo software: prioriza compatibilidade, mas usa mais CPU. Use-o se o driver apresentar quadros verdes ou corrompidos."
                                      : Chiaki.settings.decoder === "auto"
                                        ? "Modo automático: usa um decoder de GPU compatível quando o driver disponibiliza. Se ele não iniciar, o PS tenta software automaticamente."
                                        : "Modo acelerado: reduz a carga da CPU. Se surgirem artefatos, selecione Software • compatibilidade."
                                color: "#8FA5C3"
                                wrapMode: Text.WordWrap
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 250
                        radius: 15
                        color: "#101C2D"
                        border.color: "#263B59"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 8

                            Label {
                                text: "AJUSTES DE FLUIDEZ"
                                color: "#78AEFF"
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                                font.bold: true
                                font.letterSpacing: 1.2
                            }

                            ComboBox {
                                Layout.fillWidth: true
                                model: [
                                    "PS Fluido • menor carga",
                                    "Balanceado",
                                    "Qualidade alta",
                                    "Qualidade alta • escala espacial",
                                    "Qualidade máxima • maior carga",
                                    "Personalizado"
                                ]
                                currentIndex: Math.max(0, Math.min(5, Chiaki.settings.videoPreset))
                                onActivated: dialog.setVideoPreset(index)
                            }

                            CheckBox {
                                text: "Recuperar imagem após perda de pacotes"
                                checked: Chiaki.settings.iDROnFECFailureEnabled
                                onToggled: Chiaki.settings.iDROnFECFailureEnabled = checked
                            }

                            CheckBox {
                                text: "Mapeamento direto de quadros"
                                checked: Chiaki.settings.directFrameMapping
                                onToggled: Chiaki.settings.directFrameMapping = checked
                            }

                            CheckBox {
                                text: "Sincronização vertical (V-Sync)"
                                checked: Chiaki.settings.vSyncEnabled
                                onToggled: Chiaki.settings.vSyncEnabled = checked
                            }
                        }
                    }
                }
            }
        }
    }
}