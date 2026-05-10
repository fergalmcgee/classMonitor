import AppKit
import CoreGraphics
import Foundation
import ServiceManagement

@MainActor
final class StudentClientViewModel: ObservableObject {
    @Published private(set) var credentials: DeviceCredentials
    @Published private(set) var status: ClientStatus = .idle
    @Published private(set) var activeSession: ClassSession?
    @Published private(set) var lastHeartbeatAt: Date?
    @Published private(set) var lastFrameAt: Date?
    @Published private(set) var lastCommand: DeviceCommand?
    @Published private(set) var lastError: String?
    @Published private(set) var screenCaptureAllowed: Bool
    @Published private(set) var launchAtLoginStatus: String
    @Published private(set) var commandChannelStatus: String
    @Published private(set) var lastCommandChannelAt: Date?
    @Published private(set) var serverURLManaged: Bool
    @Published private(set) var registrationTokenManaged: Bool
    @Published var serverURLText: String
    @Published var registrationToken: String

    private let identityStore: any DeviceIdentityStoring
    private let previewProvider: any ScreenPreviewProviding
    private let overlayController: BlankOverlayController
    private var apiClient: ClassMonitorAPIClient
    private var heartbeatTask: Task<Void, Never>?
    private var commandTask: Task<Void, Never>?
    private var broadcastTask: Task<Void, Never>?

    private let appVersion = "student-macos-0.1.0"
    private let previewFrameIntervalSeconds: Double = 2
    private let previewJPEGQuality: CGFloat = 0.8
    private let serverURLWasUserSetKey = "serverURLWasUserSet"
    private let registrationTokenWasUserSetKey = "registrationTokenWasUserSet"
    private var hasWarnedAboutScreenCapturePermission = false

    init(
        identityStore: any DeviceIdentityStoring = KeychainDeviceIdentityStore(),
        previewProvider: any ScreenPreviewProviding = MainDisplayPreviewProvider(),
        overlayController: BlankOverlayController = BlankOverlayController()
    ) {
        self.identityStore = identityStore
        self.previewProvider = previewProvider
        self.overlayController = overlayController
        let loaded = (try? identityStore.load()) ?? DeviceCredentials(deviceUUID: UUID().uuidString)
        self.credentials = loaded
        let defaults = UserDefaults.standard
        let bundledConfiguration = AppConfiguration.bundled()
        let managedConfiguration = AppConfiguration.managed(userDefaults: defaults)
        let serverURLManaged = managedConfiguration.serverURL != nil
        let registrationTokenManaged = managedConfiguration.registrationToken != nil
        self.serverURLManaged = serverURLManaged
        self.registrationTokenManaged = registrationTokenManaged
        let defaultURL = if let managedURL = managedConfiguration.serverURL {
            managedURL
        } else if defaults.bool(forKey: serverURLWasUserSetKey),
                    let storedURL = defaults.string(forKey: "serverURL") {
            storedURL
        } else {
            bundledConfiguration.serverURL ?? "http://127.0.0.1:1210"
        }
        let defaultRegistrationToken = if let managedToken = managedConfiguration.registrationToken {
            managedToken
        } else if defaults.bool(forKey: registrationTokenWasUserSetKey),
                    let storedToken = defaults.string(forKey: "registrationToken") {
            storedToken
        } else {
            bundledConfiguration.registrationToken ?? ""
        }
        self.serverURLText = defaultURL
        self.registrationToken = defaultRegistrationToken
        self.apiClient = ClassMonitorAPIClient(baseURL: URL(string: defaultURL) ?? URL(string: "http://127.0.0.1:1210")!)
        self.screenCaptureAllowed = CGPreflightScreenCaptureAccess()
        self.launchAtLoginStatus = "Unknown"
        self.commandChannelStatus = "Stopped"
        refreshLaunchAtLoginStatus()
    }

    var deviceUUID: String {
        credentials.deviceUUID
    }

    var isRegistered: Bool {
        credentials.deviceSecret != nil
    }

    var isRunning: Bool {
        heartbeatTask != nil
    }

    func saveSettings() {
        if !serverURLManaged {
            UserDefaults.standard.set(serverURLText, forKey: "serverURL")
            UserDefaults.standard.set(true, forKey: serverURLWasUserSetKey)
        }
        if !registrationTokenManaged {
            UserDefaults.standard.set(registrationToken, forKey: "registrationToken")
            UserDefaults.standard.set(true, forKey: registrationTokenWasUserSetKey)
        }
        rebuildClient()
    }

    func registerDevice() {
        saveSettings()
        status = .connecting
        Task {
            do {
                let response = try await apiClient.register(
                    credentials: credentials,
                    registrationToken: registrationToken.isEmpty ? nil : registrationToken,
                    deviceName: Host.current().localizedName ?? "Student Mac",
                    appVersion: appVersion
                )
                let updated = DeviceCredentials(
                    deviceUUID: response.deviceUUID,
                    deviceSecret: response.deviceSecret
                )
                try identityStore.save(updated)
                credentials = updated
                status = .registered
                lastError = nil
            } catch {
                status = .disconnected(error.localizedDescription)
                lastError = error.localizedDescription
            }
        }
    }

    func start() {
        guard isRegistered else {
            status = .waitingForApproval
            return
        }
        saveSettings()
        stop()
        status = .connecting
        heartbeatTask = Task { [weak self] in
            await self?.heartbeatLoop()
        }
        commandTask = Task { [weak self] in
            await self?.commandLoop()
        }
    }

    func stop() {
        heartbeatTask?.cancel()
        commandTask?.cancel()
        broadcastTask?.cancel()
        heartbeatTask = nil
        commandTask = nil
        broadcastTask = nil
        activeSession = nil
        overlayController.hide()
        commandChannelStatus = "Stopped"
        status = isRegistered ? .registered : .idle
    }

    func resetIdentity() {
        stop()
        do {
            try identityStore.reset()
            let fresh = try identityStore.load()
            credentials = fresh
            status = .idle
            lastError = nil
        } catch {
            lastError = error.localizedDescription
        }
    }

    func requestScreenCapturePermission() {
        screenCaptureAllowed = CGRequestScreenCaptureAccess()
        if !screenCaptureAllowed {
            lastError = "Screen Recording permission is not enabled yet. Check System Settings, then restart the app."
            hasWarnedAboutScreenCapturePermission = true
        } else {
            hasWarnedAboutScreenCapturePermission = false
            if lastError == "Screen Recording permission is not enabled yet. Check System Settings, then restart the app." {
                lastError = nil
            }
        }
    }

    func showTestBlankOverlay() {
        let message = "Test blank overlay\nTeacher message appears here"
        overlayController.show(message: message)
        lastCommand = DeviceCommand(
            id: -1,
            sessionID: activeSession?.id ?? 0,
            commandType: .blank,
            payload: CommandPayload(message: message, createdAt: isoNow())
        )
    }

    func showTestBroadcastOverlay() {
        overlayController.showBroadcast(message: "Teacher broadcast is starting")
        lastCommand = DeviceCommand(
            id: -2,
            sessionID: activeSession?.id ?? 0,
            commandType: .startBroadcast,
            payload: CommandPayload(message: "Teacher broadcast is starting", createdAt: isoNow())
        )
    }

    func hideOverlay() {
        stopBroadcastViewer()
        overlayController.hide()
    }

    func enableLaunchAtLogin() {
        do {
            if SMAppService.mainApp.status != .enabled {
                try SMAppService.mainApp.register()
            }
            lastError = nil
        } catch {
            lastError = "Launch at login could not be enabled: \(error.localizedDescription)"
        }
        refreshLaunchAtLoginStatus()
    }

    func disableLaunchAtLogin() {
        do {
            if SMAppService.mainApp.status != .notRegistered {
                try SMAppService.mainApp.unregister()
            }
            lastError = nil
        } catch {
            lastError = "Launch at login could not be disabled: \(error.localizedDescription)"
        }
        refreshLaunchAtLoginStatus()
    }

    func refreshLaunchAtLoginStatus() {
        switch SMAppService.mainApp.status {
        case .enabled:
            launchAtLoginStatus = "Enabled"
        case .notRegistered:
            launchAtLoginStatus = "Disabled"
        case .requiresApproval:
            launchAtLoginStatus = "Needs approval in System Settings"
        case .notFound:
            launchAtLoginStatus = "Unavailable for this build"
        @unknown default:
            launchAtLoginStatus = "Unknown"
        }
    }

    private func rebuildClient() {
        guard let url = URL(string: serverURLText) else {
            lastError = ClassMonitorAPIError.invalidBaseURL.localizedDescription
            return
        }
        apiClient = ClassMonitorAPIClient(baseURL: url)
    }

    private func heartbeatLoop() async {
        while !Task.isCancelled {
            do {
                let heartbeat = try await apiClient.heartbeat(credentials: credentials)
                lastHeartbeatAt = Date()
                lastError = nil
                if let session = heartbeat.session {
                    activeSession = session
                    status = .inSession(session)
                    await uploadPreviewIfPossible(sessionID: session.id)
                } else {
                    activeSession = nil
                    status = .connected
                }
            } catch {
                activeSession = nil
                status = .disconnected(error.localizedDescription)
                lastError = error.localizedDescription
            }
            try? await Task.sleep(for: .seconds(max(1, previewFrameIntervalSeconds)))
        }
    }

    private func uploadPreviewIfPossible(sessionID: Int) async {
        screenCaptureAllowed = CGPreflightScreenCaptureAccess()
        guard screenCaptureAllowed else {
            if !hasWarnedAboutScreenCapturePermission {
                lastError = "Screen Recording permission is required before preview capture can start. Use the request button, then restart the app after allowing access."
                hasWarnedAboutScreenCapturePermission = true
            }
            return
        }

        do {
            guard let jpeg = try await previewProvider.captureJPEG(
                maxWidth: 960,
                quality: previewJPEGQuality
            ) else {
                lastError = "Screen preview unavailable. Check Screen Recording permission."
                return
            }
            try await apiClient.uploadFrame(
                credentials: credentials,
                sessionID: sessionID,
                jpegData: jpeg
            )
            lastFrameAt = Date()
            screenCaptureAllowed = CGPreflightScreenCaptureAccess()
            hasWarnedAboutScreenCapturePermission = false
        } catch {
            screenCaptureAllowed = CGPreflightScreenCaptureAccess()
            if !screenCaptureAllowed {
                if !hasWarnedAboutScreenCapturePermission {
                    lastError = "Screen Recording permission is required before preview capture can start. Use the request button, then restart the app after allowing access."
                    hasWarnedAboutScreenCapturePermission = true
                }
            } else {
                lastError = error.localizedDescription
            }
        }
    }

    private func commandLoop() async {
        while !Task.isCancelled {
            do {
                commandChannelStatus = "Connecting..."
                var parser = SSEParser()
                let bytes = try await apiClient.commandStream(credentials: credentials)
                commandChannelStatus = "Connected"
                for try await line in bytes.lines {
                    guard !Task.isCancelled else { return }
                    if let event = parser.receive(line: line) {
                        lastCommandChannelAt = Date()
                        if event.event == "heartbeat" {
                            commandChannelStatus = "Connected"
                            continue
                        }
                        if event.event == "command" {
                            let data = Data(event.data.utf8)
                            let command = try JSONDecoder().decode(DeviceCommand.self, from: data)
                            commandChannelStatus = "Connected"
                            handle(command)
                        }
                    }
                }
            } catch {
                if !Task.isCancelled {
                    commandChannelStatus = "Disconnected"
                    lastError = error.localizedDescription
                    try? await Task.sleep(for: .seconds(4))
                }
            }
        }
    }

    private func handle(_ command: DeviceCommand) {
        lastCommand = command
        switch command.commandType {
        case .blank:
            stopBroadcastViewer()
            overlayController.show(message: command.payload.message ?? "Please look at the front")
        case .unblank:
            overlayController.hide()
        case .startBroadcast:
            startBroadcastViewer(sessionID: command.sessionID)
        case .stopBroadcast:
            stopBroadcastViewer()
        }
    }

    private func startBroadcastViewer(sessionID: Int) {
        broadcastTask?.cancel()
        overlayController.showBroadcast(message: "Teacher broadcast is starting")
        broadcastTask = Task { [weak self] in
            await self?.broadcastFrameLoop(sessionID: sessionID)
        }
    }

    private func stopBroadcastViewer() {
        broadcastTask?.cancel()
        broadcastTask = nil
        overlayController.hide()
    }

    private func broadcastFrameLoop(sessionID: Int) async {
        while !Task.isCancelled {
            do {
                let frame = try await apiClient.fetchBroadcastFrame(
                    credentials: credentials,
                    sessionID: sessionID
                )
                overlayController.updateBroadcastFrame(imageBase64: frame.imageBase64)
                lastError = nil
            } catch ClassMonitorAPIError.http(let status, _) where status == 404 {
                // The teacher may still be granting browser screen-share permission.
            } catch {
                lastError = error.localizedDescription
            }
            try? await Task.sleep(for: .seconds(1))
        }
    }
}

private func isoNow() -> String {
    ISO8601DateFormatter().string(from: Date())
}
