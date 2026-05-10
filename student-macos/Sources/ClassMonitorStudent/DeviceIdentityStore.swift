import Foundation
import Security

protocol DeviceIdentityStoring: Sendable {
    func load() throws -> DeviceCredentials
    func save(_ credentials: DeviceCredentials) throws
    func reset() throws
}

enum DeviceIdentityStoreError: Error, LocalizedError {
    case decodeFailed
    case keychain(OSStatus)

    var errorDescription: String? {
        switch self {
        case .decodeFailed:
            return "Unable to decode stored device identity."
        case .keychain(let status):
            return "Keychain operation failed with status \(status)."
        }
    }
}

final class KeychainDeviceIdentityStore: DeviceIdentityStoring, @unchecked Sendable {
    private let service = "edu.example.ClassMonitorStudent"
    private let account = "device-credentials"

    func load() throws -> DeviceCredentials {
        var query = baseQuery()
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne

        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        if status == errSecItemNotFound {
            let generated = DeviceCredentials(deviceUUID: UUID().uuidString, deviceSecret: nil)
            try save(generated)
            return generated
        }
        guard status == errSecSuccess else {
            throw DeviceIdentityStoreError.keychain(status)
        }
        guard let data = item as? Data,
              let credentials = try? JSONDecoder().decode(DeviceCredentials.self, from: data) else {
            throw DeviceIdentityStoreError.decodeFailed
        }
        return credentials
    }

    func save(_ credentials: DeviceCredentials) throws {
        let data = try JSONEncoder().encode(credentials)
        let query = baseQuery()
        let attributes = [kSecValueData as String: data]
        let updateStatus = SecItemUpdate(query as CFDictionary, attributes as CFDictionary)
        if updateStatus == errSecSuccess {
            return
        }
        guard updateStatus == errSecItemNotFound else {
            throw DeviceIdentityStoreError.keychain(updateStatus)
        }
        var addQuery = query
        addQuery[kSecValueData as String] = data
        let addStatus = SecItemAdd(addQuery as CFDictionary, nil)
        guard addStatus == errSecSuccess else {
            throw DeviceIdentityStoreError.keychain(addStatus)
        }
    }

    func reset() throws {
        let status = SecItemDelete(baseQuery() as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else {
            throw DeviceIdentityStoreError.keychain(status)
        }
    }

    private func baseQuery() -> [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account
        ]
    }
}
