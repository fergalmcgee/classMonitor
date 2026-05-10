import AppKit
import SwiftUI

@MainActor
final class BlankOverlayController {
    private var windows: [NSWindow] = []
    private var broadcastModel: BroadcastOverlayModel?

    func show(message: String) {
        hide()
        windows = NSScreen.screens.map { screen in
            let window = makeOverlayWindow(for: screen)
            window.contentView = NSHostingView(rootView: BlankOverlayView(message: message))
            present(window)
            return window
        }
    }

    func showBroadcast(message: String) {
        hide()
        let model = BroadcastOverlayModel(message: message)
        broadcastModel = model
        windows = NSScreen.screens.map { screen in
            let window = makeOverlayWindow(for: screen)
            window.contentView = NSHostingView(rootView: BroadcastOverlayView(model: model))
            present(window)
            return window
        }
    }

    func updateBroadcastFrame(imageBase64: String) {
        guard let data = Data(base64Encoded: imageBase64),
              let image = NSImage(data: data) else {
            return
        }
        broadcastModel?.image = image
    }

    func hide() {
        for window in windows {
            window.orderOut(nil)
        }
        windows.removeAll()
        broadcastModel = nil
    }

    private func makeOverlayWindow(for screen: NSScreen) -> NSWindow {
        let window = OverlayWindow(
            contentRect: screen.frame,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false,
            screen: screen
        )
        window.level = .screenSaver
        window.collectionBehavior = [
            .canJoinAllSpaces,
            .fullScreenAuxiliary,
            .stationary,
            .moveToActiveSpace,
            .ignoresCycle,
        ]
        window.backgroundColor = .black
        window.isOpaque = true
        window.hasShadow = false
        window.hidesOnDeactivate = false
        window.isMovable = false
        window.isMovableByWindowBackground = false
        window.ignoresMouseEvents = false
        window.sharingType = .none
        return window
    }

    private func present(_ window: NSWindow) {
        window.orderFrontRegardless()
        window.makeKey()
        window.makeMain()
        NSApp.activate(ignoringOtherApps: true)
    }
}

private final class OverlayWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

private struct BlankOverlayView: View {
    var message: String

    var body: some View {
        ZStack {
            Color.black
            VStack(spacing: 18) {
                Text(message)
                    .font(.system(size: 48, weight: .bold, design: .rounded))
                    .multilineTextAlignment(.center)
                    .foregroundStyle(.white)
                    .padding(.horizontal, 48)
                Text("Classroom monitoring is active")
                    .font(.title3.weight(.semibold))
                    .foregroundStyle(.white.opacity(0.72))
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

@MainActor
private final class BroadcastOverlayModel: ObservableObject {
    @Published var image: NSImage?
    let message: String

    init(message: String) {
        self.message = message
    }
}

private struct BroadcastOverlayView: View {
    @ObservedObject var model: BroadcastOverlayModel

    var body: some View {
        ZStack {
            Color.black
            if let image = model.image {
                Image(nsImage: image)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Color.black)
            } else {
                VStack(spacing: 18) {
                    Text(model.message)
                        .font(.system(size: 42, weight: .bold, design: .rounded))
                        .foregroundStyle(.white)
                    Text("Waiting for teacher screen")
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(.white.opacity(0.72))
                }
            }
        }
    }
}
