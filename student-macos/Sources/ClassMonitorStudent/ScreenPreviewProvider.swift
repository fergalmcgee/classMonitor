import AppKit
import CoreGraphics
import Foundation
import ScreenCaptureKit

protocol ScreenPreviewProviding: Sendable {
    func captureJPEG(maxWidth: CGFloat, quality: CGFloat) async throws -> Data?
}

enum ScreenPreviewError: Error, LocalizedError {
    case noDisplay
    case conversionFailed

    var errorDescription: String? {
        switch self {
        case .noDisplay:
            return "No display is available for capture."
        case .conversionFailed:
            return "Unable to encode the screen preview."
        }
    }
}

struct MainDisplayPreviewProvider: ScreenPreviewProviding, Sendable {
    func captureJPEG(maxWidth: CGFloat = 960, quality: CGFloat = 0.55) async throws -> Data? {
        if #available(macOS 14.0, *) {
            do {
                if let image = try await captureWithScreenCaptureKit(maxWidth: maxWidth) {
                    return jpegData(from: image, maxWidth: maxWidth, quality: quality)
                }
            } catch {
                // Keep the older capture path as a fallback for local development.
            }
        }
        return await captureWithCoreGraphics(maxWidth: maxWidth, quality: quality)
    }

    @available(macOS 14.0, *)
    private func captureWithScreenCaptureKit(maxWidth: CGFloat) async throws -> CGImage? {
        let content = try await SCShareableContent.current
        guard let display = content.displays.first(where: { $0.displayID == CGMainDisplayID() })
            ?? content.displays.first else {
            throw ScreenPreviewError.noDisplay
        }
        let filter = SCContentFilter(display: display, excludingWindows: [])
        if #available(macOS 14.2, *) {
            filter.includeMenuBar = true
        }

        let sourceWidth = CGFloat(display.width)
        let sourceHeight = CGFloat(display.height)
        let scale = min(1, maxWidth / max(1, sourceWidth))
        let configuration = SCStreamConfiguration()
        configuration.width = Int(sourceWidth * scale)
        configuration.height = Int(sourceHeight * scale)
        configuration.showsCursor = true
        configuration.scalesToFit = true
        configuration.preservesAspectRatio = true
        configuration.queueDepth = 1
        configuration.pixelFormat = fourCharCode("BGRA")

        return try await withCheckedThrowingContinuation { continuation in
            SCScreenshotManager.captureImage(
                contentFilter: filter,
                configuration: configuration
            ) { image, error in
                if let error {
                    continuation.resume(throwing: error)
                } else {
                    continuation.resume(returning: image)
                }
            }
        }
    }

    private func captureWithCoreGraphics(maxWidth: CGFloat, quality: CGFloat) async -> Data? {
        await Task.detached(priority: .utility) {
            guard let image = CGDisplayCreateImage(CGMainDisplayID()) else {
                return nil
            }
            return jpegData(from: image, maxWidth: maxWidth, quality: quality)
        }.value
    }
}

private func jpegData(from image: CGImage, maxWidth: CGFloat, quality: CGFloat) -> Data? {
    let resized = resize(image: image, maxWidth: maxWidth)
    let bitmap = NSBitmapImageRep(cgImage: resized)
    return bitmap.representation(
        using: .jpeg,
        properties: [.compressionFactor: max(0.1, min(quality, 0.9))]
    )
}

private func fourCharCode(_ value: StaticString) -> OSType {
    var result: UInt32 = 0
    for character in value.utf8Start ..< value.utf8Start + value.utf8CodeUnitCount {
        result = (result << 8) + UInt32(character.pointee)
    }
    return result
}

private func resize(image: CGImage, maxWidth: CGFloat) -> CGImage {
    let sourceWidth = CGFloat(image.width)
    let sourceHeight = CGFloat(image.height)
    guard sourceWidth > maxWidth else {
        return image
    }
    let scale = maxWidth / sourceWidth
    let targetSize = CGSize(width: maxWidth, height: sourceHeight * scale)
    let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
    guard let context = CGContext(
        data: nil,
        width: Int(targetSize.width),
        height: Int(targetSize.height),
        bitsPerComponent: 8,
        bytesPerRow: 0,
        space: colorSpace,
        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    ) else {
        return image
    }
    context.interpolationQuality = .medium
    context.draw(image, in: CGRect(origin: .zero, size: targetSize))
    return context.makeImage() ?? image
}
