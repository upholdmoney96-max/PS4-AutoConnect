import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Controls.Material
import org.streetpea.chiaking

Pane {
    id: view
    padding: 0
    Material.theme: Material.Dark
    Material.accent: "#2F80FF"

    readonly property int visibleHostCount: {
        var total = 0;
        for (var i = 0; i < Chiaki.hosts.length; ++i)
            if (Chiaki.hosts[i].display) total++;
        return total;
    }

    Component.onCompleted: {
        if (!Chiaki.discoveryEnabled)
            Chiaki.discoveryEnabled = true;
    }

    background: Rectangle { color: "#070B13" }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 26
        spacing: 17

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 62
            spacing: 14

            Rectangle {
                Layout.preferredWidth: 54
                Layout.preferredHeight: 54
                radius: 16
                color: "#1767E8"
                border.color: "#5597FF"
                Text {
                    anchors.centerIn: parent
                    text: "PS"
                    color: "white"
                    font.family: "Segoe UI"
                    font.pixelSize: 25
                    font.bold: true
                }
            }

            ColumnLayout {
                spacing: 1
                Label {
                    text: "PS"
                    color: "#F4F7FC"
                    font.family: "Segoe UI"
                    font.pixelSize: 23
                    font.bold: true
                }
                Label {
                    text: "SAMSUNG BOOK  •  WINDOWS"
                    color: "#8FA4C3"
                    font.family: "Segoe UI"
                    font.pixelSize: 10
                    font.letterSpacing: 2.2
                }
            }

            Item { Layout.fillWidth: true }

            Rectangle {
                Layout.preferredHeight: 36
                Layout.rightMargin: 6
                radius: 18
                color: Chiaki.discoveryEnabled ? "#102B27" : "#34241B"
                border.color: Chiaki.discoveryEnabled ? "#1C725E" : "#8A5A32"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 13
                    anchors.rightMargin: 13
                    spacing: 8
                    Rectangle {
                        Layout.preferredWidth: 8
                        Layout.preferredHeight: 8
                        radius: 4
                        color: Chiaki.discoveryEnabled ? "#36D6A4" : "#F0A35B"
                    }
                    Label {
                        text: Chiaki.discoveryEnabled ? "BUSCA LOCAL ATIVA" : "BUSCA PAUSADA"
                        color: Chiaki.discoveryEnabled ? "#86E8C9" : "#F0BD8D"
                        font.family: "Segoe UI"
                        font.pixelSize: 10
                        font.bold: true
                    }
                }
            }

            Button {
                text: "ATUALIZAR BUSCA"
                onClicked: {
                    Chiaki.discoveryEnabled = false;
                    Qt.callLater(function() { Chiaki.discoveryEnabled = true; });
                }
                Material.roundedScale: Material.SmallScale
                contentItem: Text {
                    text: parent.text
                    color: "#D9E7FF"
                    font.family: "Segoe UI"
                    font.pixelSize: 10
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 9
                    color: parent.down ? "#1B2F4D" : "#14243A"
                    border.color: "#2C4264"
                }
            }

            Button {
                text: "CONFIGURAÇÕES"
                onClicked: root.showSettingsDialog()
                Material.roundedScale: Material.SmallScale
                contentItem: Text {
                    text: parent.text
                    color: "white"
                    font.family: "Segoe UI"
                    font.pixelSize: 10
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 9
                    color: parent.down ? "#2369D7" : "#1767E8"
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 146
            radius: 18
            color: "#101C2D"
            border.color: "#203552"

            Rectangle {
                width: 4
                radius: 2
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.margins: 20
                color: "#3186FF"
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 38
                anchors.rightMargin: 26
                anchors.topMargin: 20
                anchors.bottomMargin: 20
                spacing: 7
                Label {
                    text: "SEU PLAYSTATION. NA SUA REDE."
                    color: "#F5F8FE"
                    font.family: "Segoe UI"
                    font.pixelSize: 21
                    font.bold: true
                }
                Label {
                    Layout.fillWidth: true
                    text: "Perfil Samsung Book (i3-10110U / Intel UHD): 1080p e 60 FPS solicitados, com decodificação automática e uso de aceleração Intel quando disponível. O PS procura o console na rede local."
                    color: "#A9BBD4"
                    wrapMode: Text.WordWrap
                    font.family: "Segoe UI"
                    font.pixelSize: 13
                }
                RowLayout {
                    spacing: 10
                    Rectangle {
                        radius: 6
                        color: "#142C4D"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: psnStatus.implicitWidth + 20
                        Label {
                            id: psnStatus
                            anchors.centerIn: parent
                            text: Chiaki.settings.psnRefreshToken ? "PSN VINCULADA" : "PSN AINDA NÃO VINCULADA"
                            color: Chiaki.settings.psnRefreshToken ? "#8FC1FF" : "#F2C18E"
                            font.family: "Segoe UI"
                            font.pixelSize: 9
                            font.bold: true
                        }
                    }
                    Label {
                        text: "Descoberta por rede local ligada"
                        color: "#7187A5"
                        font.family: "Segoe UI"
                        font.pixelSize: 10
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 2
            Label {
                text: "CONSOLES ENCONTRADOS"
                color: "#E5ECF7"
                font.family: "Segoe UI"
                font.pixelSize: 13
                font.bold: true
                font.letterSpacing: 1.1
            }
            Item { Layout.fillWidth: true }
            Label {
                text: view.visibleHostCount + (view.visibleHostCount === 1 ? " DISPOSITIVO" : " DISPOSITIVOS")
                color: "#8195B2"
                font.family: "Segoe UI"
                font.pixelSize: 10
                font.bold: true
            }
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            ListView {
                id: hostsView
                anchors.fill: parent
                model: Chiaki.hosts
                spacing: 10
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: ItemDelegate {
                    id: hostCard
                    width: ListView.view.width
                    height: modelData.display ? 126 : 0
                    visible: modelData.display
                    hoverEnabled: true
                    padding: 0
                    onClicked: connectToConsole()

                    function connectToConsole() {
                        if (modelData.discovered)
                            Chiaki.connectToHost(index, modelData.name);
                        else
                            Chiaki.connectToHost(index);
                    }

                    background: Rectangle {
                        radius: 15
                        color: hostCard.hovered ? "#172A43" : "#101A29"
                        border.color: hostCard.hovered ? "#3D79C6" : "#243750"
                        border.width: 1
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 17
                        anchors.rightMargin: 17
                        spacing: 17

                        Rectangle {
                            Layout.preferredWidth: 88
                            Layout.preferredHeight: 88
                            radius: 13
                            color: "#0A1220"
                            border.color: "#233B5B"
                            Image {
                                anchors.fill: parent
                                anchors.margins: 8
                                fillMode: Image.PreserveAspectFit
                                source: "image://svg/console-ps" + (modelData.ps5 ? "5" : "4") + (modelData.state === "standby" ? "#light_standby" : "#light_on")
                                sourceSize: Qt.size(width, height)
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Label {
                                Layout.fillWidth: true
                                text: modelData.name ? modelData.name : (modelData.ps5 ? "PlayStation 5" : "PlayStation 4")
                                color: "#F1F5FC"
                                font.family: "Segoe UI"
                                font.pixelSize: 16
                                font.bold: true
                                elide: Text.ElideRight
                            }
                            Label {
                                text: modelData.ps5 ? "PLAYSTATION 5" : "PLAYSTATION 4"
                                color: "#7F9BBC"
                                font.family: "Segoe UI"
                                font.pixelSize: 9
                                font.bold: true
                                font.letterSpacing: 1.4
                            }
                            Label {
                                Layout.fillWidth: true
                                text: {
                                    var stateText = modelData.state === "standby" ? "EM REPOUSO" : (modelData.discovered ? "NA REDE LOCAL" : "DISPONÍVEL");
                                    var linkText = modelData.registered ? "VINCULADO" : (modelData.duid ? "REGISTRO AUTOMÁTICO DISPONÍVEL" : "NOVO DISPOSITIVO");
                                    var addressText = modelData.address && !Chiaki.settings.streamerMode ? "  •  " + modelData.address : "";
                                    return stateText + "  •  " + linkText + addressText;
                                }
                                color: "#93A7C2"
                                font.family: "Segoe UI"
                                font.pixelSize: 10
                                elide: Text.ElideRight
                            }
                        }

                        ColumnLayout {
                            Layout.alignment: Qt.AlignVCenter
                            spacing: 6
                            Button {
                                Layout.preferredWidth: 164
                                Layout.preferredHeight: 42
                                text: modelData.registered ? "JOGAR AGORA" : "VINCULAR SEM PIN"
                                onClicked: hostCard.connectToConsole()
                                Material.roundedScale: Material.SmallScale
                                contentItem: Text {
                                    text: parent.text
                                    color: "white"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 10
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                                background: Rectangle {
                                    radius: 9
                                    color: parent.down ? "#1A5BB8" : "#1767E8"
                                }
                            }
                            Button {
                                Layout.alignment: Qt.AlignRight
                                text: "OCULTAR"
                                visible: modelData.discovered && !modelData.registered
                                flat: true
                                onClicked: Chiaki.hideHost(modelData.mac, modelData.name)
                                contentItem: Text {
                                    text: parent.text
                                    color: "#8EA5C4"
                                    font.family: "Segoe UI"
                                    font.pixelSize: 9
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                                background: Rectangle { color: "transparent" }
                            }
                        }
                    }
                }
            }

            ColumnLayout {
                anchors.centerIn: parent
                width: Math.min(parent.width - 40, 560)
                spacing: 12
                visible: view.visibleHostCount === 0
                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredWidth: 62
                    Layout.preferredHeight: 62
                    radius: 20
                    color: "#14243A"
                    border.color: "#2B4466"
                    Text {
                        anchors.centerIn: parent
                        text: "PS"
                        color: "#6EA9FF"
                        font.family: "Segoe UI"
                        font.pixelSize: 24
                        font.bold: true
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: "PROCURANDO SEU CONSOLE"
                    color: "#E6EDF8"
                    font.family: "Segoe UI"
                    font.pixelSize: 15
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                }
                Label {
                    Layout.fillWidth: true
                    text: "Ligue o PS4 e conecte os dois ao mesmo roteador. Prefira Wi‑Fi de 5 GHz ou adaptador Gigabit; permita o PS nas redes privadas do Firewall do Windows e desative VPN/isolamento de clientes."
                    color: "#91A5C0"
                    font.family: "Segoe UI"
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    horizontalAlignment: Text.AlignHCenter
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 43
            radius: 10
            color: "#0D1725"
            border.color: "#1C2D44"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                spacing: 8
                Label {
                    text: "i"
                    color: "#6EA9FF"
                    font.pixelSize: 14
                    font.bold: true
                }
                Label {
                    Layout.fillWidth: true
                    text: "Primeiro vínculo sem código: precisa de PSN vinculada e PS4 definido como principal. O PIN de segurança do próprio console continua sendo respeitado."
                    color: "#8499B5"
                    font.family: "Segoe UI"
                    font.pixelSize: 9
                    elide: Text.ElideRight
                }
            }
        }
    }
}
