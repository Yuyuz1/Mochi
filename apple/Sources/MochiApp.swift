import SwiftUI

@main
@MainActor
struct MochiApp: App {
    @StateObject private var model = Companion()

    var body: some Scene {
        #if os(macOS)
        Window("Mochi", id: "main") {
            Dashboard()
                .environmentObject(model)
                .frame(minWidth: 760, minHeight: 580)
        }
        .defaultSize(width: 900, height: 720)
        .windowStyle(.hiddenTitleBar)
        #else
        WindowGroup {
            Dashboard().environmentObject(model)
        }
        #endif
    }
}

extension Color {
    static let panel = Color(red: 0.035, green: 0.04, blue: 0.095)
    static let aqua = Color(red: 0.18, green: 0.89, blue: 0.84)
    static let coral = Color(red: 1, green: 0.42, blue: 0.36)
}

extension View {
    func footnoteStyle() -> some View {
        font(.footnote).foregroundColor(.secondary).frame(maxWidth: .infinity, alignment: .leading)
            .lineSpacing(3).fixedSize(horizontal: false, vertical: true)
    }

    func card() -> some View {
        padding(16).background(.secondary.opacity(0.075), in: RoundedRectangle(cornerRadius: 18))
    }
}

private struct Dashboard: View {
    @EnvironmentObject private var model: Companion
    @Environment(\.scenePhase) private var phase

    var body: some View {
        #if os(macOS)
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 18) {
                brand.padding(.bottom, 4)
                VStack(spacing: 4) {
                    ForEach(Page.allCases, id: \.self) { page in
                        Button { model.page = page } label: {
                            HStack(spacing: 12) {
                                Image(systemName: page.symbol).frame(width: 20)
                                Text(page.title).fontWeight(page == model.page ? .semibold : .regular)
                                Spacer()
                                if model.panel?.mode == page {
                                    Circle().fill(.green).frame(width: 6, height: 6)
                                        .accessibilityLabel("小屏正在显示")
                                }
                            }
                            .padding(10)
                            .background(.primary.opacity(page == model.page ? 0.09 : 0),
                                        in: RoundedRectangle(cornerRadius: 10))
                            .contentShape(Rectangle())
                        }.buttonStyle(.plain).disabled(model.progress != nil)
                    }
                }
                Spacer()
                SettingsView()
                Divider()
                connection
            }
            .frame(width: 204).padding(.horizontal, 20).padding(.top, 40).padding(.bottom, 24)
            .background(.ultraThinMaterial)
            Divider()
            content
        }.onDisappear { model.disconnect() }
        .onChange(of: phase) { phase in if phase == .background { model.stopMusic() } }
        #else
        VStack(spacing: 0) {
            HStack { brand; Spacer(); connection }
                .padding(.horizontal, 20).padding(.vertical, 10)
            Divider()
            content
            Divider()
            HStack(spacing: 2) {
                ForEach(Page.allCases, id: \.self) { page in
                    Button { model.page = page } label: {
                        VStack(spacing: 6) {
                            Image(systemName: page.symbol).font(.system(size: 20, weight: .medium))
                            Text(page == .photo ? "图片" : page.title)
                                .font(.caption2).lineLimit(1).minimumScaleFactor(0.7)
                            Circle().fill(model.panel?.mode == page ? Color.green : Color.clear)
                                .frame(width: 5, height: 5)
                        }
                        .frame(maxWidth: .infinity, minHeight: 60)
                        .foregroundColor(page == model.page ? .primary : .secondary)
                        .background(.primary.opacity(page == model.page ? 0.075 : 0),
                                    in: RoundedRectangle(cornerRadius: 12))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(model.progress != nil)
                    .accessibilityLabel(page.title)
                    .accessibilityAddTraits(page == model.page ? .isSelected : [])
                }
            }.padding(.horizontal, 10).padding(.vertical, 5)
        }
        .onChange(of: phase) { phase in if phase == .background { model.disconnect() } }
        #endif
    }

    private var brand: some View {
        HStack(spacing: 8) {
            Image(systemName: "face.smiling").font(.system(size: 21, weight: .medium))
                .foregroundColor(.aqua).frame(width: 32, height: 32)
                .background(Color.panel, in: RoundedRectangle(cornerRadius: 10))
            Text("Mochi").font(.system(size: 21, weight: .bold, design: .rounded))
        }
    }

    private var connection: some View {
        HStack(spacing: 6) {
            Circle().fill(model.panel == nil ? Color.secondary : .green)
                .frame(width: 7, height: 7)
            Text(model.status).font(.footnote).foregroundColor(.secondary)
                .lineLimit(1).minimumScaleFactor(0.75)
            if model.stage != .idle {
                Button(model.panel == nil ? "取消" : "断开") { model.disconnect() }
                    .buttonStyle(.bordered).disabled(model.progress != nil || model.savingPassword)
                    .accessibilityLabel(model.panel == nil ? "取消连接" : "断开连接")
            }
        }
    }

    private var content: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    HStack(spacing: 8) {
                        Text(model.page.title).font(.title2.bold())
                        Spacer()
                        if model.panel?.mode == model.page {
                            Label("小屏显示中", systemImage: "checkmark.circle.fill")
                                .font(.caption).foregroundColor(.secondary)
                        } else {
                            Button("显示到小屏") { model.send(.page(model.page)) }
                                .buttonStyle(.borderedProminent).disabled(!model.ready)
                        }
                    }.id("top")
                    if model.panel == nil { ConnectionView() }
                    switch model.page {
                    case .clock: ClockView()
                    case .face: FacesView()
                    case .photo: PhotoView()
                    case .focus: FocusView()
                    case .music: MusicView()
                    }
                    #if os(iOS)
                    Divider()
                    SettingsView()
                    #endif
                }
                .frame(maxWidth: 550)
                .padding(20)
                .frame(maxWidth: .infinity)
            }
            .onChange(of: model.page) { _ in proxy.scrollTo("top", anchor: .top) }
            .onChange(of: model.stage) { stage in
                if stage == .idle || stage == .pairing { proxy.scrollTo("top", anchor: .top) }
            }
        }
        .overlay(alignment: .bottom) {
            if model.savingPassword {
                ProgressView("正在保存热点密码…").padding().background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
            } else if let notice = model.notice {
                Text(notice).font(.callout).multilineTextAlignment(.center)
                    .padding(.horizontal, 16).padding(.vertical, 10)
                    .background(.regularMaterial, in: Capsule()).shadow(color: .black.opacity(0.08), radius: 6)
                    .padding(10).allowsHitTesting(false)
            }
        }
    }
}

private struct ConnectionView: View {
    @EnvironmentObject private var model: Companion

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            switch model.stage {
            case .idle:
                Text("选择连接方式").font(.headline)
                if let detail = model.detail {
                    Text(detail).font(.callout).foregroundColor(.orange)
                }
                HStack {
                    Button { model.scan() } label: {
                        Label("搜索蓝牙", systemImage: "antenna.radiowaves.left.and.right")
                    }.buttonStyle(.borderedProminent)
                    Button { model.connectWiFi() } label: {
                        Label("连接热点", systemImage: "wifi")
                    }.buttonStyle(.bordered)
                }
                Text("使用 Wi-Fi 时，请先在系统设置里加入 Mochi- 开头的热点，并允许本地网络访问。要修改热点密码，请通过蓝牙连接固件 1.1.1 或更高版本的小屏。")
                    .footnoteStyle()
            case .scanning, .results:
                HStack {
                    Text("附近的小屏").font(.headline)
                    Spacer()
                    if model.stage == .scanning {
                        ProgressView().controlSize(.small)
                    } else {
                        Button("重新搜索") { model.scan() }
                    }
                }
                if model.devices.isEmpty {
                    Text(model.stage == .scanning ? "请将小屏放在附近，保持通电。"
                         : "未发现可用的小屏。请确认其他助手已断开蓝牙，再重新搜索。")
                        .footnoteStyle()
                }
                ForEach(model.devices) { device in
                    HStack {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(device.label).fontWeight(.medium)
                            if let value = device.signal {
                                Text("\(value) dBm").font(.caption).foregroundColor(.secondary)
                            }
                        }
                        Spacer()
                        Button("连接") { model.connect(device) }.buttonStyle(.borderedProminent)
                    }
                }
                if !model.devices.isEmpty {
                    Text("名称旁的编号用于区分设备。若弹出系统配对窗口，请输入目标小屏显示的六位数字。")
                        .footnoteStyle()
                }
            case .connecting, .pairing:
                HStack {
                    ProgressView().controlSize(.small)
                    Text(model.stage == .pairing ? "正在验证 Mochi" : "正在连接小屏").font(.headline)
                }
                if model.stage == .pairing {
                    Text("首次连接需要配对。请在系统弹窗中输入小屏上的六位数字，配对完成后会自动进入控制页面。")
                        .footnoteStyle()
                }
            case .connected: EmptyView()
            }
        }.card()
    }
}

private struct SettingsView: View {
    @EnvironmentObject private var model: Companion
    @State private var draft: Double?
    @State private var hotspot = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Label("屏幕亮度", systemImage: "sun.max")
                Spacer()
                Text(model.panel == nil ? "—" : "\(Int(draft ?? Double(model.panel?.brightness ?? 0)))%")
                    .monospacedDigit().foregroundColor(.secondary)
            }
            Slider(value: Binding(get: { draft ?? Double(model.panel?.brightness ?? 0) },
                                  set: { draft = $0 }), in: 0...100, step: 1) { editing in
                if !editing, let value = draft {
                    model.send(.brightness(Int(value)))
                    draft = nil
                }
            }
            .accessibilityLabel("屏幕亮度")
            Label("开机页面", systemImage: "power")
            Picker("开机页面", selection: Binding(
                get: { model.panel?.home ?? .clock },
                set: { model.send(.home($0), note: "已保存开机页面") }
            )) {
                ForEach(Home.allCases, id: \.self) { home in Text(home.title).tag(home) }
            }.labelsHidden().pickerStyle(.segmented)
            Button { model.stopMusic(); hotspot = true } label: {
                Label("Wi-Fi 热点密码", systemImage: "wifi").frame(maxWidth: .infinity)
            }.buttonStyle(.bordered)
        }
        .disabled(!model.ready)
        .font(.callout)
        .sheet(isPresented: $hotspot) { HotspotView() }
        .onChange(of: model.stage) { stage in if stage != .connected { hotspot = false } }
    }
}

private struct HotspotView: View {
    @EnvironmentObject private var model: Companion
    @Environment(\.dismiss) private var dismiss
    @Environment(\.scenePhase) private var phase
    @State private var password = ""
    @State private var confirmation = ""
    @State private var revealed = false

    private var valid: Bool { HotspotPassword.valid(password) }
    private var matches: Bool { password.utf8.elementsEqual(confirmation.utf8) }

    var body: some View {
        #if os(macOS)
        form.frame(width: 420)
        #else
        ScrollView { form }
        #endif
    }

    private var form: some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack {
                Label("Wi-Fi 热点密码", systemImage: "wifi").font(.headline)
                Spacer()
                Button("关闭") { dismiss() }
            }
            if model.usingBluetooth {
                HStack {
                    Text(model.panel?.pair == true ? "小屏正在显示热点信息" : "当前密码仅在小屏显示")
                        .footnoteStyle()
                    Button("在小屏上查看") { model.showHotspot() }
                        .buttonStyle(.bordered).disabled(!model.ready)
                }
                if model.panel?.apKey == true {
                    editor
                } else {
                    Text("如需修改热点密码，请将小屏固件升级至 1.1.1 或更高版本。").footnoteStyle()
                }
            } else {
                Text("密码只能通过配对后的蓝牙修改。请先断开助手的 Wi-Fi 连接，搜索并选择自己的 Mochi 小屏。")
                    .footnoteStyle()
                Button("断开并搜索蓝牙") {
                    dismiss()
                    model.scan()
                }.buttonStyle(.borderedProminent)
            }
        }
        .padding(24)
        .onChange(of: phase) { phase in if phase != .active { revealed = false } }
        .onDisappear(perform: clear)
    }

    private var editor: some View {
        VStack(alignment: .leading, spacing: 12) {
            Divider()
            entry("新密码", text: $password)
            entry("确认新密码", text: $confirmation)
            Toggle("显示输入的密码", isOn: $revealed).font(.callout)
            Text("请输入 8–63 位英文字母、数字或半角符号，不含空格。").footnoteStyle()
            if !password.isEmpty && !valid {
                Text("请检查新密码的长度和字符。").font(.footnote).foregroundColor(.orange)
            } else if !confirmation.isEmpty && !matches {
                Text("两次输入的密码不一致。").font(.footnote).foregroundColor(.orange)
            }
            Text("更改后，连接此热点的设备需要用新密码重新加入 Wi-Fi。").footnoteStyle()
            Button {
                model.changePassword(password)
                clear()
                dismiss()
            } label: {
                Text("保存密码").frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .disabled(!model.ready || !valid || !matches)
        }
    }

    @ViewBuilder
    private func entry(_ title: String, text: Binding<String>) -> some View {
        let field = Group {
            if revealed { TextField(title, text: text) }
            else { SecureField(title, text: text) }
        }
        .textFieldStyle(.roundedBorder)
        .privacySensitive()
        .autocorrectionDisabled()
        #if os(iOS)
        field.keyboardType(.asciiCapable).textInputAutocapitalization(.never)
        #else
        field
        #endif
    }

    private func clear() {
        password = ""
        confirmation = ""
        revealed = false
    }
}
