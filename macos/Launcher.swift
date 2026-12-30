import AppKit

// The engine and the helper binaries are built for a specific Desktop version.
struct Installation {
  let desktop: URL
  let engine: URL
  let python = URL(
    fileURLWithPath: ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory()
  )
  .appendingPathComponent(".local/share/codex-ccm/bin/python")

  init() throws {
    let bundle = Bundle.main
    guard let path = bundle.object(forInfoDictionaryKey: "CCMDesktopPath") as? String,
      let resources = bundle.resourceURL
    else { throw Failure("Run the launcher from its app bundle.") }
    desktop = URL(fileURLWithPath: path)
    engine = resources.appendingPathComponent("codex-cli/bin/codex")
    let info = Bundle(url: desktop)
    guard info?.bundleIdentifier == "com.openai.codex",
      let build = info?.object(forInfoDictionaryKey: "CFBundleVersion") as? String,
      build == bundle.object(forInfoDictionaryKey: "CCMDesktopBuild") as? String,
      try manifest(desktop.appendingPathComponent("Contents/Resources")) == manifest(resources)
    else {
      throw Failure("Desktop changed. Use the regular app until CCM is built for this version.")
    }
    for file in [
      engine, python,
      engine.deletingLastPathComponent().appendingPathComponent("codex-code-mode-host"),
    ] {
      guard FileManager.default.isExecutableFile(atPath: file.path) else {
        throw Failure("Missing executable: \(file.path)")
      }
    }
  }

  private func manifest(_ resources: URL) throws -> Data {
    try Data(contentsOf: resources.appendingPathComponent("codex-cli/codex-package.json"))
  }
}

struct Failure: LocalizedError {
  let message: String
  init(_ message: String) { self.message = message }
  var errorDescription: String? { message }
}

private func matchesEngine(_ pid: pid_t, _ expected: String) -> Bool {
  var path = [CChar](repeating: 0, count: Int(MAXPATHLEN) * 4)
  guard proc_pidpath(pid, &path, UInt32(path.count)) > 0 else { return false }
  return path.withUnsafeBufferPointer { String(cString: $0.baseAddress!) } == expected
}

// Only count the chat server in this instance's Electron helper. A daemon,
// exec-server or another Desktop process can use a different Codex binary.
func chatServer(_ desktop: pid_t, engine: URL) -> pid_t? {
  func children(_ pid: pid_t) -> [pid_t] {
    var pids = [pid_t](repeating: 0, count: 128)
    let size = Int32(pids.count * MemoryLayout<pid_t>.stride)
    guard proc_listchildpids(pid, &pids, size) > 0 else { return [] }
    return pids.filter { $0 > 0 }
  }
  let expected = engine.resolvingSymlinksInPath().path
  for helper in children(desktop) {
    for pid in children(helper) {
      guard matchesEngine(pid, expected) else { continue }
      let ps = Process()
      let pipe = Pipe()
      ps.executableURL = URL(fileURLWithPath: "/bin/ps")
      ps.arguments = ["-ww", "-p", String(pid), "-o", "command="]
      ps.standardOutput = pipe
      ps.standardError = FileHandle.nullDevice
      do { try ps.run() } catch { continue }
      let args = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        .split(whereSeparator: { $0.isWhitespace })
      ps.waitUntilExit()
      if args.contains("app-server") && !args.contains("daemon") { return pid }
    }
  }
  return nil
}

@main @MainActor
final class Launcher: NSObject, NSApplicationDelegate {
  private var status: NSStatusItem?
  private var stats: Process?
  private var installation: Installation?

  static func main() {
    if CommandLine.arguments.contains("--check") {
      do {
        print(try Installation().engine.path)
        return
      } catch {
        FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
        exit(1)
      }
    }
    let delegate = Launcher()
    NSApplication.shared.delegate = delegate
    withExtendedLifetime(delegate) { NSApp.run() }
  }

  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool
  {
    NSRunningApplication.runningApplications(withBundleIdentifier: "com.openai.codex").first?
      .activate()
    return false
  }

  private func stop(_ message: String) {
    let alert = NSAlert()
    alert.messageText = "Codex + CCM"
    alert.informativeText = message
    NSApp.activate()
    alert.runModal()
    NSApp.terminate(nil)
  }

  func applicationDidFinishLaunching(_ notification: Notification) {
    do {
      let install = try Installation()
      installation = install
      if let app = NSRunningApplication.runningApplications(
        withBundleIdentifier: "com.openai.codex"
      ).first {
        if chatServer(app.processIdentifier, engine: install.engine) != nil {
          watch(app, install)
          app.activate()
        } else {
          stop("Finish your tasks and quit ChatGPT with ⌘Q before switching to CCM.")
        }
        return
      }
      let config = NSWorkspace.OpenConfiguration()
      config.environment = ["CODEX_CLI_PATH": install.engine.path]
      NSWorkspace.shared.openApplication(at: install.desktop, configuration: config) { app, error in
        DispatchQueue.main.async {
          guard let app else {
            self.stop(error?.localizedDescription ?? "Could not open Desktop.")
            return
          }
          self.watch(app, install)
        }
      }
    } catch {
      stop(error.localizedDescription)
    }
  }

  private func watch(_ app: NSRunningApplication, _ install: Installation) {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    status = item
    item.button?.title = "CCM…"
    let menu = NSMenu()
    let open = menu.addItem(withTitle: "CCM Stats", action: #selector(openStats), keyEquivalent: "")
    open.target = self
    item.menu = menu
    _ = NSWorkspace.shared.notificationCenter.addObserver(
      forName: NSWorkspace.didTerminateApplicationNotification, object: nil, queue: .main
    ) { [pid = app.processIdentifier] event in
      if let closed = event.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
        closed.processIdentifier == pid
      {
        Task { @MainActor in NSApp.terminate(nil) }
      }
    }
    Task {
      var server: pid_t?
      var deadline = Date().addingTimeInterval(60)
      while !app.isTerminated {
        if let pid = server, !matchesEngine(pid, install.engine.resolvingSymlinksInPath().path) {
          server = nil
        }
        if server == nil {
          server = chatServer(app.processIdentifier, engine: install.engine)
          item.button?.title = server == nil ? "CCM…" : "CCM ✓"
          if server == nil && Date() >= deadline {
            stop("Could not verify the CCM app-server. Desktop will stay open.")
            return
          }
        }
        if server != nil { deadline = Date().addingTimeInterval(60) }
        do {
          try await Task.sleep(nanoseconds: server == nil ? 1_000_000_000 : 15_000_000_000)
        } catch { return }
      }
      NSApp.terminate(nil)
    }
  }

  @objc private func openStats() {
    guard let install = installation else { return }
    let process = Process()
    process.executableURL = install.python
    process.arguments = ["-I", "-m", "codex_ccm.usage"]
    do {
      if let old = stats, old.isRunning { old.terminate() }
      try process.run()
      stats = process
    } catch {
      NSAlert(error: error).runModal()
    }
  }

  func applicationWillTerminate(_ notification: Notification) {
    if let stats, stats.isRunning { stats.terminate() }
  }
}
