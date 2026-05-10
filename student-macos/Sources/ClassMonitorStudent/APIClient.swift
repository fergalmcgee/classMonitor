import Foundation

enum ClassMonitorAPIError: Error, LocalizedError {
    case invalidBaseURL
    case invalidResponse
    case http(Int, String)
    case missingDeviceSecret

    var errorDescription: String? {
        switch self {
        case .invalidBaseURL:
            return "The server URL is invalid."
        case .invalidResponse:
            return "The server returned an invalid response."
        case .http(_, let message):
            return message
        case .missingDeviceSecret:
            return "The device has not registered with the server yet."
        }
    }
}

final class ClassMonitorAPIClient: Sendable {
    private let baseURL: URL
    private let session: URLSession
    private let encoder = JSONEncoder()
    private let decoder = JSONDecoder()

    init(baseURL: URL, session: URLSession = .shared) {
        self.baseURL = baseURL
        self.session = session
    }

    func register(
        credentials: DeviceCredentials,
        registrationToken: String?,
        deviceName: String,
        appVersion: String
    ) async throws -> DeviceRegistrationResponse {
        let request = DeviceRegistrationRequest(
            deviceUUID: credentials.deviceUUID,
            deviceName: deviceName,
            osType: "macOS",
            osVersion: ProcessInfo.processInfo.operatingSystemVersionString,
            appVersion: appVersion
        )
        var headers: [String: String] = [:]
        if let registrationToken, !registrationToken.isEmpty {
            headers["X-Registration-Token"] = registrationToken
        }
        return try await post("/api/devices/register", body: request, headers: headers)
    }

    func heartbeat(credentials: DeviceCredentials) async throws -> HeartbeatResponse {
        try await post("/api/devices/heartbeat", body: EmptyBody(), headers: deviceHeaders(credentials))
    }

    func uploadFrame(
        credentials: DeviceCredentials,
        sessionID: Int,
        jpegData: Data
    ) async throws {
        let upload = PreviewFrameUpload(
            sessionID: sessionID,
            mimeType: "image/jpeg",
            imageBase64: jpegData.base64EncodedString()
        )
        let _: EmptyResponse = try await post(
            "/api/devices/frame",
            body: upload,
            headers: deviceHeaders(credentials)
        )
    }

    func fetchBroadcastFrame(
        credentials: DeviceCredentials,
        sessionID: Int
    ) async throws -> BroadcastFrame {
        let response: BroadcastFrameResponse = try await get(
            "/api/devices/sessions/\(sessionID)/broadcast-frame",
            headers: deviceHeaders(credentials)
        )
        return response.frame
    }

    func commandStream(credentials: DeviceCredentials) async throws -> URLSession.AsyncBytes {
        var request = URLRequest(url: try url("/api/devices/events"))
        request.httpMethod = "GET"
        for (key, value) in try deviceHeaders(credentials) {
            request.setValue(value, forHTTPHeaderField: key)
        }
        let (bytes, response) = try await session.bytes(for: request)
        try validate(response: response, data: Data())
        return bytes
    }

    private func get<Response: Decodable>(
        _ path: String,
        headers: [String: String]
    ) async throws -> Response {
        var request = URLRequest(url: try url(path))
        request.httpMethod = "GET"
        for (key, value) in headers {
            request.setValue(value, forHTTPHeaderField: key)
        }
        let (data, response) = try await session.data(for: request)
        try validate(response: response, data: data)
        return try decoder.decode(Response.self, from: data)
    }

    private func post<Response: Decodable, Body: Encodable>(
        _ path: String,
        body: Body,
        headers: [String: String]
    ) async throws -> Response {
        var request = URLRequest(url: try url(path))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        for (key, value) in headers {
            request.setValue(value, forHTTPHeaderField: key)
        }
        request.httpBody = try encoder.encode(body)
        let (data, response) = try await session.data(for: request)
        try validate(response: response, data: data)
        if Response.self == EmptyResponse.self {
            return EmptyResponse() as! Response
        }
        return try decoder.decode(Response.self, from: data)
    }

    private func url(_ path: String) throws -> URL {
        guard let url = URL(string: path, relativeTo: baseURL)?.absoluteURL else {
            throw ClassMonitorAPIError.invalidBaseURL
        }
        return url
    }

    private func deviceHeaders(_ credentials: DeviceCredentials) throws -> [String: String] {
        guard let deviceSecret = credentials.deviceSecret else {
            throw ClassMonitorAPIError.missingDeviceSecret
        }
        return [
            "X-Device-UUID": credentials.deviceUUID,
            "X-Device-Secret": deviceSecret
        ]
    }

    private func validate(response: URLResponse, data: Data) throws {
        guard let http = response as? HTTPURLResponse else {
            throw ClassMonitorAPIError.invalidResponse
        }
        guard (200..<300).contains(http.statusCode) else {
            let message = (try? decoder.decode(APIErrorResponse.self, from: data).error)
                ?? HTTPURLResponse.localizedString(forStatusCode: http.statusCode)
            throw ClassMonitorAPIError.http(http.statusCode, message)
        }
    }
}

struct EmptyBody: Encodable {}
struct EmptyResponse: Decodable {}
