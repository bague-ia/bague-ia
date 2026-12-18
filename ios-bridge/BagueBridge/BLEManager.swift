import Combine
import CoreBluetooth
import Foundation

enum BLEConnectionState: String {
    case idle = "Inactif"
    case bluetoothUnavailable = "Bluetooth indisponible"
    case scanning = "Recherche de la bague..."
    case connecting = "Connexion..."
    case connected = "Connectée"
    case recording = "Capture 7s en cours..."
    case receiving = "Réception audio BLE..."
}

final class BLEManager: NSObject, ObservableObject {
    @Published private(set) var state: BLEConnectionState = .idle
    @Published private(set) var progress: Double = 0.0
    @Published private(set) var connectedDeviceName: String?

    var onLog: ((String) -> Void)?
    var onAudioReceived: ((URL) -> Void)?

    private let serviceCBUUID = CBUUID(string: ProtocolConstants.serviceUUID)
    private let audioCBUUID = CBUUID(string: ProtocolConstants.audioCharUUID)
    private let statusCBUUID = CBUUID(string: ProtocolConstants.statusCharUUID)
    private let controlCBUUID = CBUUID(string: ProtocolConstants.controlCharUUID)

    private var centralManager: CBCentralManager!
    private var connectedPeripheral: CBPeripheral?
    private var controlCharacteristic: CBCharacteristic?

    private var audioChunks: [UInt16: Data] = [:]
    private var expectedTotalBytes: Int = 0
    private var shouldScanWhenReady = false

    override init() {
        super.init()
        centralManager = CBCentralManager(
            delegate: self,
            queue: .main,
            options: [
                CBCentralManagerOptionRestoreIdentifierKey: ProtocolConstants.restorationIdentifier,
                CBCentralManagerOptionShowPowerAlertKey: true,
            ]
        )
    }

    func startScanning() {
        shouldScanWhenReady = true
        guard centralManager.state == .poweredOn else {
            log("En attente de l'activation du Bluetooth iPhone...")
            return
        }
        if let existing = connectedPeripheral, existing.state == .connected {
            log("Déjà connecté à \(existing.name ?? ProtocolConstants.deviceName).")
            return
        }
        state = .scanning
        log("Scan BLE pour le service \(ProtocolConstants.serviceUUID)...")
        centralManager.scanForPeripherals(
            withServices: [serviceCBUUID],
            options: [CBCentralManagerScanOptionAllowDuplicatesKey: false]
        )
    }

    func disconnect() {
        shouldScanWhenReady = false
        centralManager.stopScan()
        if let peripheral = connectedPeripheral {
            centralManager.cancelPeripheralConnection(peripheral)
        }
        connectedPeripheral = nil
        controlCharacteristic = nil
        connectedDeviceName = nil
        state = .idle
        progress = 0.0
        log("Déconnecté.")
    }

    func sendRemoteTrigger() {
        guard let peripheral = connectedPeripheral,
              let control = controlCharacteristic,
              peripheral.state == .connected else {
            log("Impossible d'envoyer TRIGGER : bague non connectée.")
            return
        }
        let payload = Data("TRIGGER".utf8)
        let writeType: CBCharacteristicWriteType = control.properties.contains(.write)
            ? .withResponse
            : .withoutResponse
        peripheral.writeValue(payload, for: control, type: writeType)
        log("Commande TRIGGER envoyée à la bague.")
    }

    private func log(_ message: String) {
        onLog?("[BLE] \(message)")
    }

    private func handleStatusMessage(_ message: String) {
        log("Statut reçu : \(message)")
        if message == "RECORDING" {
            state = .recording
            progress = 0.0
        } else if message.hasPrefix("START:") {
            let parts = message.split(separator: ":")
            expectedTotalBytes = parts.count > 1 ? (Int(parts[1]) ?? 0) : 0
            audioChunks.removeAll()
            state = .receiving
            progress = 0.0
        } else if message.hasPrefix("END:") {
            let parts = message.split(separator: ":")
            let expectedChunks = parts.count > 1 ? (Int(parts[1]) ?? audioChunks.count) : audioChunks.count
            let expectedCRC = parts.count > 2 ? String(parts[2]).lowercased() : ""
            finalizeAudioTransfer(expectedChunks: expectedChunks, expectedCRC: expectedCRC)
        } else if message == "IDLE" {
            if connectedPeripheral?.state == .connected {
                state = .connected
            }
        } else if message.hasPrefix("ERROR:") {
            log("Erreur signalée par la bague : \(message)")
            state = .connected
        }
    }

    private func handleAudioPacket(_ data: Data) {
        guard data.count >= 2 else { return }
        let seq = (UInt16(data[data.startIndex]) << 8) | UInt16(data[data.startIndex + 1])
        let payload = data.dropFirst(2)
        audioChunks[seq] = Data(payload)

        if expectedTotalBytes > 0 {
            let receivedBytes = audioChunks.values.reduce(0) { $0 + $1.count }
            progress = min(1.0, Double(receivedBytes) / Double(expectedTotalBytes))
        }
    }

    private func finalizeAudioTransfer(expectedChunks: Int, expectedCRC: String) {
        var assembled = Data()
        var missingCount = 0
        for idx in 0..<expectedChunks {
            if let chunk = audioChunks[UInt16(idx)] {
                assembled.append(chunk)
            } else {
                missingCount += 1
            }
        }

        if missingCount > 0 {
            log("Transfert incomplet : \(missingCount) paquet(s) manquant(s) sur \(expectedChunks).")
            state = .connected
            return
        }

        let actualCRC = CRC32.hexString(assembled)
        if !expectedCRC.isEmpty && actualCRC != expectedCRC {
            log("CRC32 invalide (reçu \(actualCRC), attendu \(expectedCRC)).")
            state = .connected
            return
        }

        let tempURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("ring_audio_\(Int(Date().timeIntervalSince1970)).wav")

        do {
            try assembled.write(to: tempURL, options: .atomic)
            progress = 1.0
            state = .connected
            log("WAV reconstruit (\(assembled.count) octets, CRC32=\(actualCRC)).")
            onAudioReceived?(tempURL)
        } catch {
            log("Erreur écriture fichier WAV : \(error.localizedDescription)")
            state = .connected
        }
    }
}

extension BLEManager: CBCentralManagerDelegate {
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        switch central.state {
        case .poweredOn:
            log("Bluetooth iPhone prêt.")
            if shouldScanWhenReady {
                startScanning()
            } else {
                state = .idle
            }
        case .poweredOff:
            state = .bluetoothUnavailable
            log("Bluetooth désactivé sur l'iPhone.")
        case .unauthorized:
            state = .bluetoothUnavailable
            log("Permission Bluetooth refusée dans Réglages.")
        case .unsupported:
            state = .bluetoothUnavailable
            log("BLE non supporté sur cet appareil.")
        default:
            state = .bluetoothUnavailable
        }
    }

    func centralManager(_ central: CBCentralManager, willRestoreState dict: [String: Any]) {
        if let peripherals = dict[CBCentralManagerRestoredStatePeripheralsKey] as? [CBPeripheral],
           let peripheral = peripherals.first {
            connectedPeripheral = peripheral
            peripheral.delegate = self
            connectedDeviceName = peripheral.name ?? ProtocolConstants.deviceName
            state = peripheral.state == .connected ? .connected : .connecting
            log("État BLE restauré en arrière-plan.")
        }
    }

    func centralManager(
        _ central: CBCentralManager,
        didDiscover peripheral: CBPeripheral,
        advertisementData: [String: Any],
        rssi RSSI: NSNumber
    ) {
        let name = peripheral.name
            ?? (advertisementData[CBAdvertisementDataLocalNameKey] as? String)
            ?? ProtocolConstants.deviceName
        log("Bague détectée : \(name) (RSSI \(RSSI))")
        centralManager.stopScan()
        connectedPeripheral = peripheral
        connectedDeviceName = name
        peripheral.delegate = self
        state = .connecting
        centralManager.connect(peripheral, options: nil)
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        log("Connecté à \(peripheral.name ?? ProtocolConstants.deviceName). Découverte des services...")
        state = .connected
        peripheral.discoverServices([serviceCBUUID])
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        log("Échec connexion : \(error?.localizedDescription ?? "inconnu")")
        connectedPeripheral = nil
        state = .idle
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        log("Bague déconnectée (\(error?.localizedDescription ?? "normal")).")
        controlCharacteristic = nil
        connectedDeviceName = nil
        state = .idle
        if shouldScanWhenReady {
            startScanning()
        }
    }
}

extension BLEManager: CBPeripheralDelegate {
    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        if let error {
            log("Erreur découverte services : \(error.localizedDescription)")
            return
        }
        guard let services = peripheral.services else { return }
        for service in services where service.uuid == serviceCBUUID {
            peripheral.discoverCharacteristics([audioCBUUID, statusCBUUID, controlCBUUID], for: service)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        if let error {
            log("Erreur découverte caractéristiques : \(error.localizedDescription)")
            return
        }
        guard let characteristics = service.characteristics else { return }
        for char in characteristics {
            switch char.uuid {
            case audioCBUUID:
                peripheral.setNotifyValue(true, for: char)
                log("Abonné aux notifications AUDIO.")
            case statusCBUUID:
                peripheral.setNotifyValue(true, for: char)
                log("Abonné aux notifications STATUS.")
            case controlCBUUID:
                controlCharacteristic = char
                log("Caractéristique CONTROL prête.")
            default:
                break
            }
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        if let error {
            log("Erreur lecture/notification : \(error.localizedDescription)")
            return
        }
        guard let data = characteristic.value else { return }
        if characteristic.uuid == statusCBUUID {
            if let text = String(data: data, encoding: .utf8) {
                handleStatusMessage(text)
            }
        } else if characteristic.uuid == audioCBUUID {
            handleAudioPacket(data)
        }
    }
}
