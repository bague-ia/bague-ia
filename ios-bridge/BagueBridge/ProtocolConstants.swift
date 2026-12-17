import Foundation

enum ProtocolConstants {
    static let deviceName = "BagueIA-Ring"

    // UUIDs partagés avec /ring-simulator et /firmware
    static let serviceUUID = "19B10000-E8F2-537E-4F6C-D104768A1214"
    static let audioCharUUID = "19B10001-E8F2-537E-4F6C-D104768A1214"
    static let statusCharUUID = "19B10002-E8F2-537E-4F6C-D104768A1214"
    static let controlCharUUID = "19B10003-E8F2-537E-4F6C-D104768A1214"

    static let restorationIdentifier = "com.bagueia.bridge.central"
}

enum CRC32 {
    private static let table: [UInt32] = (0..<256).map { index in
        var c = UInt32(index)
        for _ in 0..<8 {
            c = (c & 1) != 0 ? (0xEDB88320 ^ (c >> 1)) : (c >> 1)
        }
        return c
    }

    static func checksum(_ data: Data) -> UInt32 {
        var crc: UInt32 = 0xFFFFFFFF
        for byte in data {
            let tableIndex = Int((crc ^ UInt32(byte)) & 0xFF)
            crc = table[tableIndex] ^ (crc >> 8)
        }
        return crc ^ 0xFFFFFFFF
    }

    static func hexString(_ data: Data) -> String {
        String(format: "%08x", checksum(data))
    }
}
