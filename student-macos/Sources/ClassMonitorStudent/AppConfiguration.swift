import Foundation

struct AppConfiguration: Decodable, Equatable {
    var serverURL: String?
    var registrationToken: String?

    static func bundled() -> AppConfiguration {
        guard let url = Bundle.main.url(
            forResource: "ClassMonitorStudentConfig",
            withExtension: "json"
        ),
              let data = try? Data(contentsOf: url),
              let configuration = try? JSONDecoder().decode(AppConfiguration.self, from: data) else {
            return AppConfiguration(serverURL: nil, registrationToken: nil)
        }
        return configuration
    }

    static func managed(userDefaults: UserDefaults = .standard) -> AppConfiguration {
        var configuration = AppConfiguration(serverURL: nil, registrationToken: nil)
        if userDefaults.objectIsForced(forKey: "serverURL") {
            configuration.serverURL = userDefaults.string(forKey: "serverURL")
        }
        if userDefaults.objectIsForced(forKey: "registrationToken") {
            configuration.registrationToken = userDefaults.string(forKey: "registrationToken")
        }
        return configuration
    }
}
