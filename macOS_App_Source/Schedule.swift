import Foundation

struct TimerError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

enum LeadMode: String, CaseIterable {
    case fixed = "default"
    case dynamic = "dynamic"

    var initial: Int { self == .fixed ? 80 : 0 }
}

struct LeadStore {
    let file: URL

    init(bundle: URL = Bundle.main.bundleURL) {
        var root = bundle.deletingLastPathComponent()
        if root.lastPathComponent == "build" { root.deleteLastPathComponent() }
        file = root.appendingPathComponent("config.local.json")
    }

    private func read() throws -> [String: Any] {
        guard FileManager.default.fileExists(atPath: file.path) else { return [:] }
        guard let data = try? Data(contentsOf: file),
              var config = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            throw TimerError("无法读取 config.local.json，请检查配置。")
        }
        let home = config.removeValue(forKey: "home")
        config.removeValue(forKey: "work")
        if config["default"] == nil { config["default"] = home }
        for mode in LeadMode.allCases {
            guard let raw = config[mode.rawValue] else { continue }
            guard let value = raw as? NSNumber,
                  CFGetTypeID(value) != CFBooleanGetTypeID(),
                  !["d", "f"].contains(String(cString: value.objCType)),
                  Int(value.stringValue) != nil else {
                throw TimerError("请检查 config.local.json 中的提前量。")
            }
        }
        return config
    }

    func load(_ mode: LeadMode = .fixed) throws -> Int {
        try read()[mode.rawValue] as? Int ?? mode.initial
    }

    func save(_ ms: Int, for mode: LeadMode = .fixed) throws {
        var config = try read()
        config[mode.rawValue] = ms
        let data = try JSONSerialization.data(withJSONObject: config, options: [.sortedKeys])
        let temp = file.deletingLastPathComponent().appendingPathComponent(".auto-enter-" + UUID().uuidString)
        let manager = FileManager.default
        defer { try? manager.removeItem(at: temp) }
        guard manager.createFile(atPath: temp.path, contents: data, attributes: [.posixPermissions: 0o600]),
              rename(temp.path, file.path) == 0 else {
            throw TimerError("提前量未保存，请检查项目目录的写入权限。")
        }
    }
}

struct Schedule {
    let target: Date
    let lead: Int
    var mode: LeadMode = .fixed

    func totalLead(measured: Int) throws -> Int {
        guard (0...15).contains(measured) else { throw TimerError("动态测速结果无效。") }
        let (total, overflow) = lead.addingReportingOverflow(measured)
        guard !overflow else { throw TimerError("提前量过大。") }
        return total
    }

    static func nextHour(after now: Date) -> Date {
        Calendar.current.dateInterval(of: .hour, for: now)!.end
    }

    static func hourLabel(_ hour: Int) -> String {
        String(format: "%02d:00", hour)
    }

    static func target(hour: Int, now: Date) throws -> Date {
        let calendar = Calendar.current
        let midnight = calendar.startOfDay(for: now)
        if hour == 0 { return calendar.date(byAdding: .day, value: 1, to: midnight)! }
        guard (1...23).contains(hour),
              let date = calendar.date(bySettingHour: hour, minute: 0, second: 0, of: now,
                                       matchingPolicy: .strict),
              calendar.isDate(date, inSameDayAs: now), date > now else {
            throw TimerError("今天的目标整点已过或不存在，请重新选择。")
        }
        return date
    }

    static func clock(_ date: Date) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "HH:mm:ss.SSS"
        return formatter.string(from: date)
    }

    func fireDate(leadMS: Int) -> Date {
        target.addingTimeInterval(-Double(leadMS) / 1000)
    }
}

// One instance per start. A cancelled timer can never be reactivated by a later start.
final class TimerJob {
    private let lock = NSLock()
    private var cancelled = false
    private var committed = false

    @discardableResult
    func cancel() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard !committed else { return false }
        cancelled = true
        return true
    }

    private func checkCancellation() throws {
        lock.lock()
        defer { lock.unlock() }
        if cancelled { throw TimerError("已取消定时。") }
    }

    // The final check and cancellation are mutually exclusive. Release the lock
    // before calling AppKit so a main-thread cancellation never waits on AppKit.
    private func commit() throws {
        lock.lock()
        defer { lock.unlock() }
        if cancelled || committed { throw TimerError("定时已结束。") }
        committed = true
    }

    private func wait(until deadline: Date) throws {
        while true {
            try checkCancellation()
            let remaining = deadline.timeIntervalSinceNow
            if remaining <= 0 { return }
            if remaining > 0.01 { Thread.sleep(forTimeInterval: min(0.1, remaining - 0.005)) }
        }
    }

    func measure(count: Int) throws -> Int {
        let failure = TimerError("动态测速失败，请检查微信连接或改用默认模式。")
        guard let script = Bundle.main.url(forResource: "wechat-rtt", withExtension: "sh") else {
            throw failure
        }
        let process = Process()
        let output = Pipe()
        process.executableURL = URL(fileURLWithPath: "/bin/bash")
        process.arguments = [script.path, String(count)]
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch { throw failure }
        let timeout = ProcessInfo.processInfo.systemUptime + Double(count + 3)
        defer { if process.isRunning { process.terminate() } }
        while process.isRunning {
            try checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < timeout else { throw failure }
            Thread.sleep(forTimeInterval: 0.01)
        }
        guard process.terminationStatus == 0,
              let text = String(data: output.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8),
              let value = Int(text.trimmingCharacters(in: .whitespacesAndNewlines)) else { throw failure }
        return value
    }

    func run(_ plan: Schedule, probe: (Int) throws -> Int, progress: (String, Date) -> Void,
             send: () throws -> (Date, Date)) throws -> String {
        try checkCancellation()
        guard plan.target > Date() else { throw TimerError("目标时间已过，请重新设置。") }
        var lead = plan.lead
        if plan.mode == .dynamic {
            // Finish sampling before the user-adjusted deadline, even for a large base lead.
            let deadline = plan.fireDate(leadMS: lead)
            guard deadline > Date() else { throw TimerError("提前后的触发时间已过。") }
            try wait(until: deadline.addingTimeInterval(-10))
            let count = max(1, min(10, Int(deadline.timeIntervalSinceNow + 0.25)))
            progress("正在测速…", deadline)
            lead = try plan.totalLead(measured: probe(count))
        }
        let fire = plan.fireDate(leadMS: lead)
        guard fire > Date() else { throw TimerError("补偿后的触发时间已过，请重新设置。") }
        let offset = lead == 0 ? "准点" : lead > 0 ? "提前 \(lead) 毫秒" : "延后 \(lead.magnitude) 毫秒"
        progress("微信 · \(offset)", fire)
        try wait(until: fire)
        try commit()
        guard -fire.timeIntervalSinceNow < 0.25 else {
            throw TimerError("系统错过了触发时刻，已停止。")
        }
        let (down, up) = try send()
        return "已向微信投递一次回车\n按下 \(Schedule.clock(down))   释放 \(Schedule.clock(up))"
    }
}
