import SwiftUI

struct FocusView: View {
    @EnvironmentObject private var model: Companion
    @State private var draft: [Int]?
    @State private var resetting = false

    private var timer: Focus { model.panel?.focus ?? Focus.initial }
    private var accent: Color { timer.phase == .work ? .coral : .aqua }
    private var primaryTitle: String {
        switch timer.status {
        case .paused: return "继续"
        case .running: return "暂停"
        default: return "开始"
        }
    }

    var body: some View {
        VStack(spacing: 16) {
            ZStack {
                Circle().stroke(.white.opacity(0.13), lineWidth: 9)
                Circle()
                    .trim(from: 0, to: CGFloat(timer.left) / CGFloat(timer.duration))
                    .stroke(accent, style: StrokeStyle(lineWidth: 9, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                VStack(spacing: 8) {
                    Text(timer.phase.title + (timer.status == .paused ? " · 已暂停" : ""))
                        .font(.callout).foregroundColor(accent)
                    Text(model.panel == nil ? "– – : – –" : String(format: "%02d:%02d", timer.left / 60, timer.left % 60))
                        .font(.system(size: 40, weight: .semibold, design: .rounded))
                        .monospacedDigit().foregroundColor(.white)
                    Text(timer.status == .done ? "上一段已结束" : "已完成 \(timer.rounds) 轮")
                        .font(.caption).foregroundColor(.white.opacity(0.76))
                }
            }
            .frame(width: 188, height: 188)
            .padding(.vertical, 24)
            .frame(maxWidth: .infinity)
            .background(Color.panel, in: RoundedRectangle(cornerRadius: 20))
            HStack(spacing: 14) {
                Button(primaryTitle) {
                    model.send(.timer(timer.status == .running ? .pause : .start))
                }
                .buttonStyle(.borderedProminent)
                .disabled(draft != nil && timer.canEdit)
                Button("跳过") { model.send(.timer(.skip)) }
                Button("重置", role: .destructive) { resetting = true }
            }
            .buttonStyle(.bordered)
            .disabled(!model.ready)
            .alert("重置番茄钟？", isPresented: $resetting) {
                Button("取消", role: .cancel) {}
                Button("重置", role: .destructive) { draft = nil; model.send(.timer(.reset)) }
            } message: { Text("本轮进度和累计轮数将清零，已保存的时长保持不变。") }
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("计时设置").font(.headline)
                    Spacer()
                    if draft != nil { Button("撤销") { draft = nil }.buttonStyle(.plain) }
                    Button("保存时长") {
                        if let times = draft {
                            model.send(.durations(times), note: "已保存计时时长")
                            draft = nil
                        }
                    }.disabled(draft == nil)
                }
                stepper("专注", index: 0, limit: 90)
                stepper("短休息", index: 1, limit: 30)
                stepper("长休息", index: 2, limit: 60)
            }
            .card()
            .disabled(!model.ready || !timer.canEdit)
            .onChange(of: timer.canEdit) { editable in if !editable { draft = nil } }
            Text(timer.canEdit
                 ? "每完成四轮专注后进入长休息。每一段都需手动开始。"
                 : "小屏独立计时。更改时长前请先结束当前阶段或重置。")
                .footnoteStyle()
        }
    }

    private func stepper(_ title: String, index: Int, limit: Int) -> some View {
        let value = Binding<Int>(
            get: { (draft ?? timer.times)[index] },
            set: { value in
                var times = draft ?? timer.times
                times[index] = value
                draft = times == timer.times ? nil : times
            })
        return HStack {
            Text(title)
            Spacer()
            Text("\(value.wrappedValue) 分钟").monospacedDigit().foregroundColor(.secondary)
            Stepper(title, value: value, in: 1...limit).labelsHidden()
        }
    }
}
