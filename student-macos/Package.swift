// swift-tools-version: 6.0

import PackageDescription

let package = Package(
    name: "ClassMonitorStudent",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "ClassMonitorStudent", targets: ["ClassMonitorStudent"])
    ],
    targets: [
        .executableTarget(
            name: "ClassMonitorStudent",
            swiftSettings: [
                .enableUpcomingFeature("ExistentialAny")
            ]
        )
    ]
)
