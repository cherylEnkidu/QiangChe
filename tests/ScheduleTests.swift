// Compile with Schedule.swift. No event delivery backend is linked.
import Foundation

@main
struct ScheduleTests {
    static func expectFailure(_ block: () throws -> Void) {
        do { try block(); fatalError("Expected a rejected schedule") }
        catch is TimerError { }
        catch { fatalError("Unexpected error: \(error)") }
    }

    static func main() throws {
        let calendar = Calendar.current
        let now = calendar.date(from: DateComponents(year: 2025, month: 6, day: 10, hour: 15, minute: 42))!
        let next = try Schedule.target(hour: 16, now: now)
        precondition(next == Schedule.nextHour(after: now))
        precondition(Schedule.hourLabel(16) == "16:00" && Schedule.hourLabel(0) == "00:00")
        for hour in [-1, 1, 15, 24] {
            expectFailure { _ = try Schedule.target(hour: hour, now: now) }
        }
        let midnight = try Schedule.target(hour: 0, now: now)
        precondition(midnight == Schedule.nextHour(after: midnight.addingTimeInterval(-1)))

        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let store = LeadStore(bundle: root.appendingPathComponent("抢车助手.app"))
        let reopened = LeadStore(bundle: root.appendingPathComponent("build/抢车助手.app"))
        let initial = try store.load()
        let dynamicInitial = try store.load(.dynamic)
        precondition(initial == 80 && dynamicInitial == 0)
        try Data(#"{"home":-2,"work":0,"extra":"fixture"}"#.utf8).write(to: store.file)
        let legacy = try store.load()
        precondition(legacy == -2)
        try Data(#"{"default":0,"home":-2,"work":3,"extra":"fixture"}"#.utf8).write(to: store.file)
        let edited = try store.load()
        precondition(edited == 0)
        try store.save(17, for: .dynamic)
        let original = try reopened.load()
        precondition(original == 0)
        for ms in [70, -20, 0] {
            try store.save(ms)
            let saved = try reopened.load()
            let dynamic = try reopened.load(.dynamic)
            precondition(saved == ms && dynamic == 17)
        }
        let json = try JSONSerialization.jsonObject(with: Data(contentsOf: store.file)) as! [String: Any]
        precondition(json["extra"] as? String == "fixture" && json["home"] == nil && json["work"] == nil)
        let attrs = try FileManager.default.attributesOfItem(atPath: store.file.path)
        precondition(attrs[.posixPermissions] as? Int == 0o600)
        for bad in ["true", "2.5", "2.0", "null", #""5""#] {
            let invalid = Data("{\"default\":\(bad)}".utf8)
            try invalid.write(to: store.file)
            expectFailure { try store.save(10) }
            let after = try Data(contentsOf: store.file)
            precondition(after == invalid)
        }

        var sends = 0
        func send() -> (Date, Date) { sends += 1; return (Date(), Date()) }
        func plan(_ lead: Int, mode: LeadMode = .fixed) -> Schedule {
            Schedule(target: Date().addingTimeInterval(0.15), lead: lead, mode: mode)
        }
        let cancelled = TimerJob()
        expectFailure {
            _ = try cancelled.run(plan(0), probe: { _ in fatalError() },
                                  progress: { _, _ in cancelled.cancel() }, send: send)
        }
        expectFailure {
            _ = try TimerJob().run(plan(1000), probe: { _ in fatalError() },
                                   progress: { _, _ in }, send: send)
        }
        expectFailure {
            _ = try TimerJob().run(plan(20, mode: .dynamic), probe: { _ in throw TimerError("fixture") },
                                   progress: { _, _ in }, send: send)
        }
        precondition(sends == 0)
        let manual = plan(-20)
        _ = try TimerJob().run(manual, probe: { _ in fatalError() },
                               progress: { _, fire in precondition(fire == manual.target.addingTimeInterval(0.02)) },
                               send: send)
        precondition(sends == 1)
        let automatic = plan(20, mode: .dynamic)
        var deadline = Date()
        _ = try TimerJob().run(automatic, probe: { _ in 10 }, progress: { _, fire in deadline = fire }, send: send)
        precondition(deadline == automatic.target.addingTimeInterval(-0.03) && sends == 2)
        let zero = try automatic.totalLead(measured: 0)
        let maximum = try automatic.totalLead(measured: 15)
        precondition(zero == 20 && maximum == 35)
        expectFailure { _ = try automatic.totalLead(measured: 16) }
        expectFailure { _ = try plan(Int.max, mode: .dynamic).totalLead(measured: 1) }
        print("Native schedule tests passed.")
    }
}
