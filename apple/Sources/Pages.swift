import SwiftUI
import ImageIO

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
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var playing: Bool { model.panel?.playing == true }

    private var status: String {
        guard let panel = model.panel else { return "等待连接小屏" }
        if !panel.online { return "等待 Windows 助手" }
        if panel.mode != .music { return "切换小屏后开始律动" }
        if !panel.audio { return "等待音频数据" }
        return panel.playing ? "正在播放" : "已连接 · 暂无声音"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            TimelineView(.animation(minimumInterval: 0.09, paused: !playing || reduceMotion)) { timeline in
                let t = playing && !reduceMotion ? timeline.date.timeIntervalSinceReferenceDate : 0
                HStack(alignment: .bottom, spacing: 4) {
                    ForEach(0..<16, id: \.self) { i in
                        let tone = Double(i) / 15
                        let strength = 0.5 + 0.5 * sin(t * 4.8 + tone * 9) * cos(t * 2.6 + tone * 7)
                        Capsule()
                            .fill(Color(hue: 0.45 + tone * 0.33, saturation: 0.71, brightness: 0.95))
                            .frame(height: playing ? CGFloat(24 + 110 * strength) : 8)
                    }
                }
                .frame(maxWidth: 360, minHeight: 140, alignment: .bottom)
                .padding(26)
                .frame(maxWidth: .infinity, minHeight: 214)
                .background(Color.panel, in: RoundedRectangle(cornerRadius: 20))
                .accessibilityHidden(true)
            }
            Label(status, systemImage: "waveform").font(.headline)
            Text("在 Windows 助手连接小屏的情况下，用电脑的默认输出设备播放音乐。上方柱形仅示意播放状态，小屏显示真实的 16 段频谱。本应用不读取本机音频。")
                .footnoteStyle()
        }
    }
}
