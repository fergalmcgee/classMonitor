import Foundation

struct DeviceCredentials: Codable, Equatable {
    var deviceUUID: String
    var deviceSecret: String?
}

struct DeviceRegistrationRequest: Encodable {
    var deviceUUID: String
    var deviceName: String
    var osType: String
    var osVersion: String
    var appVersion: String

    enum CodingKeys: String, CodingKey {
        case deviceUUID = "device_uuid"
        case deviceName = "device_name"
        case osType = "os_type"
        case osVersion = "os_version"
        case appVersion = "app_version"
    }
}

struct DeviceRegistrationResponse: Decodable {
    var deviceID: Int
    var deviceUUID: String
    var deviceSecret: String

    enum CodingKeys: String, CodingKey {
        case deviceID = "device_id"
        case deviceUUID = "device_uuid"
        case deviceSecret = "device_secret"
    }
}

struct HeartbeatResponse: Decodable {
    var ok: Bool
    var session: ClassSession?
}

struct ClassSession: Codable, Equatable {
    var id: Int
    var classID: Int
    var teacherID: Int
    var startTime: String
    var endTime: String?
    var status: String
    var className: String?

    enum CodingKeys: String, CodingKey {
        case id
        case classID = "class_id"
        case teacherID = "teacher_id"
        case startTime = "start_time"
        case endTime = "end_time"
        case status
        case className = "class_name"
    }
}

struct PreviewFrameUpload: Encodable {
    var sessionID: Int
    var mimeType: String
    var imageBase64: String

    enum CodingKeys: String, CodingKey {
        case sessionID = "session_id"
        case mimeType = "mime_type"
        case imageBase64 = "image_base64"
    }
}

struct BroadcastFrameResponse: Decodable {
    var frame: BroadcastFrame
}

struct BroadcastFrame: Decodable, Equatable {
    var mimeType: String
    var imageBase64: String
    var capturedAt: String

    enum CodingKeys: String, CodingKey {
        case mimeType = "mime_type"
        case imageBase64 = "image_base64"
        case capturedAt = "captured_at"
    }
}

struct DeviceCommand: Decodable, Equatable, Identifiable {
    var id: Int
    var sessionID: Int
    var commandType: CommandType
    var payload: CommandPayload

    enum CodingKeys: String, CodingKey {
        case id
        case sessionID = "session_id"
        case commandType = "command_type"
        case payload
    }
}

enum CommandType: String, Codable {
    case blank
    case unblank
    case startBroadcast = "start_broadcast"
    case stopBroadcast = "stop_broadcast"
}

struct CommandPayload: Codable, Equatable {
    var message: String?
    var createdAt: String?

    enum CodingKeys: String, CodingKey {
        case message
        case createdAt = "created_at"
    }
}

struct APIErrorResponse: Decodable {
    var error: String
}

enum ClientStatus: Equatable {
    case idle
    case registered
    case connecting
    case connected
    case waitingForApproval
    case inSession(ClassSession)
    case disconnected(String)
}
