import SwiftUI
import CoreGraphics
import AppKit

@main
struct QiangCheApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    var body: some Scene {
        WindowGroup("抢车助手") {
            ContentView()
        }
        .windowStyle(HiddenTitleBarWindowStyle())
        .commands { CommandGroup(replacing: .newItem) {} }
    }
}

class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        if CommandLine.arguments.contains("--self-check") {
            guard Bundle.main.url(forResource: "wechat-rtt", withExtension: "sh") != nil else {
                print("Missing bundled RTT probe.")
                exit(1)
            }
            do {
                let plan = Schedule(target: Date().addingTimeInterval(0.3), lead: 20)
                var calls = 0
                _ = try TimerJob().run(plan, probe: { _ in fatalError() }, progress: { _, _ in },
                                       send: { calls += 1; return (Date(), Date()) })
                guard calls == 1 else { exit(1) }
            } catch { print(error.localizedDescription); exit(1) }
            print("Native app ready.")
            exit(0)
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

private let permissionHint = "请在「系统设置 → 隐私与安全性 → 辅助功能」中允许「抢车助手」，然后重新打开。"

// Each timer owns a single pair of prepared events and its original WeChat process.
private struct WeChatReturn {
    let app: NSRunningApplication
    let pid: pid_t
    let down: CGEvent
    let up: CGEvent

    init() throws {
        let apps = NSRunningApplication.runningApplications(withBundleIdentifier: "com.tencent.xinWeChat")
        guard apps.count == 1, let client = apps.first, !client.isTerminated, client.processIdentifier > 0 else {
            throw TimerError("请只打开一个 Mac 微信客户端，并选好会话。")
        }
        guard CGPreflightPostEventAccess() else {
            let options = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true]
            _ = AXIsProcessTrustedWithOptions(options as CFDictionary)
            throw TimerError(permissionHint)
        }
        guard let down = CGEvent(keyboardEventSource: nil, virtualKey: 36, keyDown: true),
              let up = CGEvent(keyboardEventSource: nil, virtualKey: 36, keyDown: false) else {
            throw TimerError("无法创建回车事件。")
        }
        down.flags = []
        up.flags = []
        self.app = client
        self.pid = client.processIdentifier
        self.down = down
        self.up = up
    }

    func send() throws -> (Date, Date) {
        guard !app.isTerminated else { throw TimerError("微信已退出，未发送回车。") }
        down.timestamp = DispatchTime.now().uptimeNanoseconds
        down.postToPid(pid)
        let pressed = Date()
        up.timestamp = DispatchTime.now().uptimeNanoseconds
        up.postToPid(pid)
        return (pressed, Date())
    }
}

final class Countdown: ObservableObject {
    @Published private(set) var job: TimerJob?
    @Published var message = ""
    @Published var deadline = Date()
    @Published var failed = false

    func start(_ plan: Schedule) throws {
        guard job == nil else { return }
        let key = try WeChatReturn()
        let task = TimerJob()
        failed = false
        deadline = plan.fireDate(leadMS: plan.lead)
        message = plan.mode == .dynamic ? "触发前约 10 秒开始动态测速" : "正在准备定时…"
        job = task
        DispatchQueue.global(qos: .userInteractive).async {
            let process = ProcessInfo.processInfo
            let activity = process.beginActivity(options: [.userInitiated, .latencyCritical],
                                                 reason: "抢车助手倒计时")
            defer { process.endActivity(activity) }
            let result = Result {
                try task.run(plan, probe: task.measure, progress: { text, date in
                    DispatchQueue.main.async {
                        guard self.job === task else { return }
                        self.message = text
                        self.deadline = date
                    }
                }, send: key.send)
            }
            DispatchQueue.main.async {
                guard self.job === task else { return }
                self.job = nil
                switch result {
                case .success(let message): self.message = message
                case .failure(let error): self.report(error)
                }
            }
        }
    }

    func report(_ error: Error) {
        failed = true
        message = error.localizedDescription
    }

    func cancel() {
        guard let task = job, task.cancel() else { return }
        job = nil
        message = "已取消定时。"
    }
}

struct ContentView: View {
    @StateObject private var timer = Countdown()
    @State private var hour = Calendar.current.component(.hour, from: Schedule.nextHour(after: Date()))
    @State private var mode = LeadMode.fixed
    @State private var leadText = ""
    @State private var saveError: String?
    @State private var now = Date()
    private let store = LeadStore()

    private var running: Bool { timer.job != nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack(spacing: 12) {
                Image(systemName: "return")
                    .font(.system(size: 21, weight: .semibold))
                    .frame(width: 42, height: 42)
                    .foregroundColor(.white)
                    .background(Color.accentColor)
                    .cornerRadius(12)
                VStack(alignment: .leading, spacing: 3) {
                    Text("抢车助手").font(.system(size: 21, weight: .semibold))
                    Text("请先选好微信会话，定时期间保持微信打开。").font(.callout).foregroundColor(.secondary)
                }
                Spacer()
            }
            VStack(spacing: 14) {
                row("目标时间") {
                    Picker("目标时间", selection: $hour) {
                        ForEach(0..<24, id: \.self) { h in
                            Text(Schedule.hourLabel(h)).tag(h)
                        }
                    }
                    .labelsHidden()
                    .frame(width: 116)
                    Text(hour == 0 ? "明天" : "今天").foregroundColor(.secondary)
                }
                Divider()
                row("模式") {
                    Picker("模式", selection: Binding(get: { mode }, set: selectMode)) {
                        Text("默认").tag(LeadMode.fixed)
                        Text("动态测速").tag(LeadMode.dynamic)
                    }.labelsHidden().pickerStyle(SegmentedPickerStyle())
                }
                row("提前量") {
                    TextField("毫秒", text: Binding(get: { leadText }, set: editLead))
                        .textFieldStyle(RoundedBorderTextFieldStyle()).frame(width: 80)
                        .accessibilityLabel(mode == .dynamic ? "动态测速提前量" : "默认提前量")
                    Text("毫秒")
                    Text("自动保存").font(.callout).foregroundColor(.secondary)
                }.frame(minHeight: 26)
            }
            .padding(18)
            .background(Color(NSColor.controlBackgroundColor))
            .cornerRadius(14)
            .disabled(running)
            HStack {
                if running {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(String(format: "剩余 %.1f 秒", max(0, timer.deadline.timeIntervalSince(now))))
                            .font(.system(size: 18, weight: .semibold, design: .monospaced))
                            .foregroundColor(.accentColor)
                            .onReceive(Timer.publish(every: 0.1, on: .main, in: .common).autoconnect()) { now = $0 }
                        Text(timer.message).font(.callout)
                    }
                    Spacer()
                    Button("取消定时") { timer.cancel() }.keyboardShortcut(.cancelAction)
                } else {
                    Text(status)
                        .foregroundColor(timer.failed || saveError != nil ? .red : .secondary)
                        .font(.callout)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer()
                    Button(action: start) {
                        Text("开始定时").fontWeight(.medium).padding(.horizontal, 6).padding(.vertical, 3)
                    }
                    .buttonStyle(StartStyle())
                }
            }
            .frame(minHeight: 48)
        }
        .padding(24)
        .frame(width: 420)
        .fixedSize(horizontal: false, vertical: true)
        .onAppear { reload() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            if !running && saveError == nil { reload() }
        }
        .onDisappear { timer.cancel() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in
            timer.cancel()
        }
    }

    private func row<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        HStack(spacing: 10) {
            Text(title).frame(width: 66, alignment: .leading)
            content()
        }.frame(maxWidth: .infinity, alignment: .leading)
    }

    private var status: String {
        if let error = saveError { return error }
        if !timer.message.isEmpty { return timer.message }
        return mode == .dynamic ? "实际提前量 = 输入值 + 测速补偿" : "正数提前，负数延后，0 准点。"
    }

    private func selectMode(_ selected: LeadMode) {
        mode = selected
        timer.message = ""
        timer.failed = false
        reload()
    }

    private func reload() {
        do {
            leadText = String(try store.load(mode))
            saveError = nil
        } catch { saveError = error.localizedDescription }
    }

    private func editLead(_ text: String) {
        leadText = text
        timer.message = ""
        timer.failed = false
        guard let ms = Int(text.trimmingCharacters(in: .whitespaces)) else {
            saveError = "请输入整数毫秒。"
            return
        }
        do {
            try store.save(ms, for: mode)
            saveError = nil
        } catch { saveError = error.localizedDescription }
    }

    private func start() {
        do {
            now = Date()
            let target = try Schedule.target(hour: hour, now: now)
            if let error = saveError { throw TimerError(error) }
            let lead = try store.load(mode)
            leadText = String(lead)
            try timer.start(Schedule(target: target, lead: lead, mode: mode))
        } catch { timer.report(error) }
    }
}

private struct StartStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .padding(.horizontal, 8).padding(.vertical, 5)
            .foregroundColor(.white)
            .background(Color.accentColor.opacity(configuration.isPressed ? 0.7 : 1))
            .cornerRadius(9)
    }
}
