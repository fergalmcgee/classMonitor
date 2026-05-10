import Foundation

struct ServerSentEvent: Equatable {
    var event: String
    var data: String
}

struct SSEParser {
    private var currentEvent = "message"
    private var dataLines: [String] = []

    mutating func receive(line: String) -> ServerSentEvent? {
        if line.isEmpty {
            guard !dataLines.isEmpty else {
                currentEvent = "message"
                return nil
            }
            let event = ServerSentEvent(event: currentEvent, data: dataLines.joined(separator: "\n"))
            currentEvent = "message"
            dataLines.removeAll(keepingCapacity: true)
            return event
        }
        if line.hasPrefix(":") {
            return nil
        }
        let parts = line.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: false)
        guard let field = parts.first else {
            return nil
        }
        let value = parts.count > 1 ? String(parts[1]).trimmingCharacters(in: .whitespaces) : ""
        switch field {
        case "event":
            currentEvent = value
        case "data":
            dataLines.append(value)
        default:
            break
        }
        return nil
    }
}

