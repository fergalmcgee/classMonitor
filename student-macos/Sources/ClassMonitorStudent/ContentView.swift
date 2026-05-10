import AppKit
import SwiftUI

struct ContentView: View {
    @ObservedObject var viewModel: StudentClientViewModel
    @State private var didCopyUUID = false

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            header
            settings
            statusPanel
            actions
            Spacer(minLength: 0)
        }
        .padding(24)
        .frame(minWidth: 520, minHeight: 520)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("ClassMonitor Student")
                .font(.largeTitle.weight(.bold))
            Text("Classroom monitoring is visible while this client is connected.")
                .foregroundStyle(.secondary)
        }
    }

    private var settings: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Connection")
                .font(.headline)
            TextField("Server URL", text: $viewModel.serverURLText)
                .textFieldStyle(.roundedBorder)
                .disabled(viewModel.serverURLManaged)
            SecureField("Registration token", text: $viewModel.registrationToken)
                .textFieldStyle(.roundedBorder)
                .disabled(viewModel.registrationTokenManaged)
            if viewModel.serverURLManaged || viewModel.registrationTokenManaged {
                Text("Some connection settings are managed by school deployment and cannot be changed in the app.")
                    .font(.callout)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var statusPanel: some View {
        VStack(alignment: .leading, spacing: 10) {
            Label(statusText, systemImage: statusIcon)
                .font(.title3.weight(.semibold))
                .foregroundStyle(statusColor)
            uuidRow
            LabeledContent("Registered", value: viewModel.isRegistered ? "Yes" : "No")
            if viewModel.serverURLManaged {
                LabeledContent("Server URL source", value: "Managed by school")
            }
            if viewModel.registrationTokenManaged {
                LabeledContent("Registration token", value: "Managed by school")
            }
            LabeledContent("Screen Recording", value: viewModel.screenCaptureAllowed ? "Allowed" : "Needs permission")
            LabeledContent("Launch at login", value: viewModel.launchAtLoginStatus)
            LabeledContent("Command channel", value: viewModel.commandChannelStatus)
            if let lastCommandChannelAt = viewModel.lastCommandChannelAt {
                LabeledContent("Channel updated", value: lastCommandChannelAt.formatted(date: .omitted, time: .standard))
            }
            if let session = viewModel.activeSession {
                LabeledContent("Session", value: "\(session.id)")
                LabeledContent("Class", value: session.className ?? "Active class")
            }
            if let lastHeartbeatAt = viewModel.lastHeartbeatAt {
                LabeledContent("Last heartbeat", value: lastHeartbeatAt.formatted(date: .omitted, time: .standard))
            }
            if let lastFrameAt = viewModel.lastFrameAt {
                LabeledContent("Last preview", value: lastFrameAt.formatted(date: .omitted, time: .standard))
            }
            if let lastCommand = viewModel.lastCommand {
                LabeledContent("Last command", value: lastCommand.commandType.rawValue)
            }
            if let error = viewModel.lastError {
                Text(error)
                    .foregroundStyle(.red)
                    .font(.callout)
            }
        }
        .padding(14)
        .background(.regularMaterial)
        .clipShape(RoundedRectangle(cornerRadius: 8))
    }

    private var uuidRow: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text("Device UUID")
                .foregroundStyle(.secondary)
            Spacer()
            Text(viewModel.deviceUUID)
                .font(.system(.body, design: .monospaced))
                .lineLimit(1)
                .truncationMode(.middle)
                .textSelection(.enabled)
            Button(didCopyUUID ? "Copied" : "Copy") {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(viewModel.deviceUUID, forType: .string)
                didCopyUUID = true
                Task {
                    try? await Task.sleep(for: .seconds(1.5))
                    await MainActor.run {
                        didCopyUUID = false
                    }
                }
            }
            .buttonStyle(.bordered)
        }
    }

    private var actions: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 10) {
                Button("Save Settings") {
                    viewModel.saveSettings()
                }
                .disabled(viewModel.serverURLManaged && viewModel.registrationTokenManaged)
                Button("Register Device") {
                    viewModel.registerDevice()
                }
                .buttonStyle(.borderedProminent)
                Button(viewModel.isRunning ? "Stop Client" : "Start Client") {
                    viewModel.isRunning ? viewModel.stop() : viewModel.start()
                }
                .buttonStyle(.borderedProminent)
                Button("Request Screen Permission") {
                    viewModel.requestScreenCapturePermission()
                }
                Button("Enable Login Launch") {
                    viewModel.enableLaunchAtLogin()
                }
                Button("Disable Login Launch") {
                    viewModel.disableLaunchAtLogin()
                }
                Button("Reset Identity", role: .destructive) {
                    viewModel.resetIdentity()
                }
            }

            HStack(spacing: 10) {
                Button("Test Blank Overlay") {
                    viewModel.showTestBlankOverlay()
                }
                Button("Test Broadcast Overlay") {
                    viewModel.showTestBroadcastOverlay()
                }
                Button("Hide Overlay") {
                    viewModel.hideOverlay()
                }
            }
        }
    }

    private var statusText: String {
        switch viewModel.status {
        case .idle:
            return "Idle"
        case .registered:
            return "Registered"
        case .connecting:
            return "Connecting"
        case .connected:
            return "Connected, waiting for active class"
        case .waitingForApproval:
            return "Register this device before starting"
        case .inSession(let session):
            return "Joined session \(session.id)"
        case .disconnected:
            return "Disconnected"
        }
    }

    private var statusIcon: String {
        switch viewModel.status {
        case .idle, .registered:
            return "circle"
        case .connecting:
            return "arrow.triangle.2.circlepath"
        case .connected:
            return "checkmark.circle"
        case .waitingForApproval:
            return "exclamationmark.triangle"
        case .inSession:
            return "display"
        case .disconnected:
            return "xmark.octagon"
        }
    }

    private var statusColor: Color {
        switch viewModel.status {
        case .connected, .inSession:
            return .green
        case .waitingForApproval, .connecting:
            return .orange
        case .disconnected:
            return .red
        case .idle, .registered:
            return .secondary
        }
    }
}
