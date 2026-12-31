import SwiftUI
import ImageIO
import UniformTypeIdentifiers

private struct FaceSprite {
    let sheet: CGImage
    let side: Int

    init?(_ mood: Mood) {
        guard let url = Bundle.main.url(forResource: "mood\(mood.rawValue)", withExtension: "png"),
              let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { return nil }
        self.sheet = image
        self.side = image.width / 8
    }

    func frame(_ n: Int) -> CGImage? {
        let edge = CGFloat(side)
        return sheet.cropping(to: CGRect(x: CGFloat(n % 8) * edge, y: CGFloat(n / 8) * edge,
                                         width: edge, height: edge))
    }
}

struct FacesView: View {
    @EnvironmentObject private var model: Companion
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var offlineMood = Mood.happy
    private static let sprites = Mood.allCases.map { FaceSprite($0) }
    private var chosen: Mood { model.panel?.face ?? offlineMood }

    var body: some View {
        VStack(spacing: 16) {
            TimelineView(.animation(minimumInterval: 0.1, paused: reduceMotion)) { context in
                let step = reduceMotion ? 0 : Int(context.date.timeIntervalSince1970 * 10) % 40
                sprite(chosen, frame: step).frame(height: 212)
                    .frame(maxWidth: .infinity)
                    .background(Color.panel, in: RoundedRectangle(cornerRadius: 20))
                    .accessibilityLabel(chosen.title)
            }
            LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 3), spacing: 12) {
                ForEach(Mood.allCases, id: \.self) { mood in
                    Button {
                        offlineMood = mood
                        if model.ready { model.send(.mood(mood)) }
                    } label: {
                        VStack(spacing: 6) {
                            sprite(mood, frame: 0)
                                .frame(height: 66)
                                .frame(maxWidth: .infinity)
                                .background(Color.panel, in: RoundedRectangle(cornerRadius: 12))
                                .overlay(RoundedRectangle(cornerRadius: 12)
                                    .stroke(chosen == mood ? Color.accentColor : Color.clear, lineWidth: 3))
                            Text(mood.title).font(.callout)
                        }
                    }
                    .buttonStyle(.plain)
                    .disabled(model.writing)
                    .accessibilityAddTraits(chosen == mood ? .isSelected : [])
                }
            }
            Text(model.panel == nil ? "点选下方表情可以离线预览。" : "点选表情后，小屏会切换并记住这张脸。")
                .footnoteStyle()
        }
    }

    @ViewBuilder
    private func sprite(_ mood: Mood, frame: Int) -> some View {
        if let image = Self.sprites[mood.rawValue]?.frame(frame) {
            Image(decorative: image, scale: 1).resizable().scaledToFit()
        } else {
            Image(systemName: "face.smiling").font(.largeTitle).foregroundColor(.aqua)
        }
    }
}

struct ClockView: View {
    @EnvironmentObject private var model: Companion

    private var weather: String {
        guard let state = model.panel, state.weather else { return "天气未同步" }
        let celsius = String(format: "%.1f ℃", Double(state.temp10) / 10)
        let condition: String
        switch state.code {
        case 0: condition = "晴"
        case 1, 2: condition = "多云"
        case 3: condition = "阴"
        case 45, 48: condition = "雾"
        case 51...67, 80...82: condition = "雨"
        case 71...77, 85, 86: condition = "雪"
        case 95...99: condition = "雷暴"
        default: return celsius
        }
        return "\(condition)    \(celsius)"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            TimelineView(.periodic(from: .now, by: 1)) { context in
                let date = context.date
                ZStack {
                    LinearGradient(colors: [Color(red: 0.13, green: 0.15, blue: 0.32),
                                            Color(red: 0.48, green: 0.30, blue: 0.53),
                                            Color(red: 1.0, green: 0.57, blue: 0.34)],
                                   startPoint: .topLeading, endPoint: .bottomTrailing)
                    Circle().fill(Color.orange.opacity(0.6))
                        .frame(width: 170, height: 170).offset(x: 150, y: 110)
                    VStack(spacing: 10) {
                        Text(date, format: .dateTime.month(.wide).day().weekday(.wide))
                        Text(date, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute())
                            .font(.system(size: 66, weight: .semibold, design: .rounded))
                            .monospacedDigit()
                        Text(weather).font(.headline)
                    }.foregroundColor(.white)
                }
                .frame(height: 228)
                .clipShape(RoundedRectangle(cornerRadius: 20))
            }
            HStack {
                VStack(alignment: .leading, spacing: 5) {
                    Text("本机时间").font(.headline)
                    Text(model.panel?.time == true ? "小屏已校时" : "可将本机时间和时区同步到小屏")
                        .font(.footnote).foregroundColor(.secondary)
                }
                Spacer()
                Button("立即校时") {
                    model.send(.sync(Date(), TimeZone.current), note: "已同步时间和时区")
                }.buttonStyle(.borderedProminent).disabled(!model.ready)
            }.card()
            Text("上方时间来自本机。天气由 Windows 助手通过 Open-Meteo 获取并同步。小屏完全断电后需要重新校时。")
                .footnoteStyle()
        }
    }
}

struct MusicView: View {
    @EnvironmentObject private var model: Companion
    @State private var localFile = false
    @State private var importing = false
    @State private var fileError = false
    private var occupied: Bool { model.music == nil && model.panel?.live?.isEmpty == false }

    private var status: String {
        guard let panel = model.panel else { return "等待连接小屏" }
        if let source = model.music {
            guard model.streaming else { return "正在准备音频…" }
            return source.file?.lastPathComponent ?? "麦克风拾音中"
        }
        if occupied { return "其他设备正在律动" }
        if panel.mode == .music && panel.audio { return panel.playing ? "电脑正在律动" : "电脑已连接 · 暂无声音" }
        return "选择音源开始律动"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 12) {
                if let source = model.music {
                    LiveBars(source: source)
                } else {
                    Image(systemName: "waveform")
                        .font(.system(size: 56, weight: .light))
                        .foregroundStyle(LinearGradient(colors: [.aqua, .blue, .purple],
                                                        startPoint: .leading, endPoint: .trailing))
                        .frame(maxWidth: .infinity, minHeight: 112)
                        .accessibilityHidden(true)
                }
                Label(status, systemImage: model.streaming ? "dot.radiowaves.left.and.right" : "waveform")
                    .lineLimit(1).truncationMode(.middle).font(.headline).foregroundColor(.white)
            }
            .padding(22).frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.panel, in: RoundedRectangle(cornerRadius: 20))

            if let panel = model.panel, panel.live == nil {
                Text("本机律动需要小屏固件 1.1.2 或更高版本。当前仍可用 Windows 助手发送频谱。").footnoteStyle()
            } else {
                VStack(alignment: .leading, spacing: 14) {
                    Picker("音源", selection: $localFile) {
                        Text("麦克风").tag(false)
                        Text("本地音频").tag(true)
                    }
                    .pickerStyle(.segmented).disabled(model.music != nil)
                    if localFile {
                        Text("选择本地音频文件，Mochi 会边播放边分析。戴耳机也能律动，无需麦克风权限。").footnoteStyle()
                    } else {
                        Text("先外放音乐，再点「开始律动」并允许麦克风拾音。麦克风只能听到周围的声音，戴耳机时可改用本地音频。").footnoteStyle()
                    }
                    if model.music != nil {
                        Button { model.stopMusic() } label: {
                            Label(model.streaming ? "停止律动" : "取消", systemImage: "stop.fill")
                                .frame(maxWidth: .infinity)
                        }.buttonStyle(.borderedProminent).tint(.red)
                    } else {
                        Button {
                            fileError = false
                            if localFile { importing = true }
                            else { model.startMusic() }
                        } label: {
                            Label(localFile ? "选择文件并播放" : "开始律动", systemImage: localFile ? "music.note" : "mic.fill")
                                .frame(maxWidth: .infinity)
                        }.buttonStyle(.borderedProminent).disabled(!model.ready || occupied)
                    }
                    if occupied {
                        Text("请先在另一台设备停止律动，再从本机开始。").footnoteStyle()
                    } else if localFile && fileError {
                        Text("无法打开所选文件，请先下载到本机。").font(.footnote).foregroundColor(.orange)
                    }
                }.card()
                Text("声音只在本机分析，不保存录音。小屏只接收 16 段频谱强度。请保持在此页面，切页、退到后台或断开连接会停止律动。")
                    .footnoteStyle()
            }
        }
        .fileImporter(isPresented: $importing, allowedContentTypes: [.audio]) { result in
            switch result {
            case let .success(url): model.startMusic(file: url)
            case .failure: fileError = true
            }
        }
    }
}

// Only this small part of the page observes the current local spectrum.
private struct LiveBars: View {
    @ObservedObject var source: MusicSource
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            ForEach(0..<16, id: \.self) { i in
                let tone = Double(i) / 15
                let height = CGFloat(source.levels[i]) / 255 * 104
                Capsule()
                    .fill(Color(hue: 0.45 + tone * 0.33, saturation: 0.71, brightness: 0.95))
                    .frame(height: 8 + height)
            }
        }
        .frame(maxWidth: .infinity, minHeight: 112, alignment: .bottom)
        .animation(reduceMotion ? nil : .linear(duration: 0.06), value: source.levels)
        .accessibilityHidden(true)
    }
}
