import SwiftUI
import ImageIO
import PhotosUI
import UniformTypeIdentifiers

enum PhotoFit: String, Hashable {
    case fill, fit
}

struct PreparedPhoto {
    let preview: CGImage
    let packet: PhotoPacket

    static func render(_ data: Data, fit: PhotoFit) throws -> PreparedPhoto {
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: 1920
        ]
        guard data.count <= 60 * 1024 * 1024,
              let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary),
              let space = CGColorSpace(name: CGColorSpace.sRGB) else { throw PanelError.invalid }

        let size = PhotoPacket.width
        let bitmapInfo = CGBitmapInfo.byteOrder32Big.rawValue | CGImageAlphaInfo.premultipliedLast.rawValue
        var pixels = [UInt8](repeating: 0, count: size * size * 4)
        let preview = try pixels.withUnsafeMutableBytes { bytes -> CGImage in
            guard let context = CGContext(data: bytes.baseAddress, width: size, height: size,
                                          bitsPerComponent: 8, bytesPerRow: size * 4,
                                          space: space, bitmapInfo: bitmapInfo) else { throw PanelError.invalid }
            let edge = CGFloat(size)
            let width = CGFloat(image.width), height = CGFloat(image.height)
            let scale = edge / (fit == .fill ? min(width, height) : max(width, height))
            context.setFillColor(red: 0.04, green: 0.05, blue: 0.10, alpha: 1)
            context.fill(CGRect(x: 0, y: 0, width: edge, height: edge))
            context.interpolationQuality = .high
            context.draw(image, in: CGRect(x: (edge - width * scale) / 2, y: (edge - height * scale) / 2,
                                           width: width * scale, height: height * scale))
            guard let rendered = context.makeImage() else { throw PanelError.invalid }
            return rendered
        }
        return try PreparedPhoto(preview: preview, packet: PhotoPacket(rgba: pixels))
    }
}

struct PhotoView: View {
    @EnvironmentObject private var model: Companion
    @State private var picker: PhotosPickerItem?
    @State private var files = false
    @State private var source: Data?
    @State private var fit = PhotoFit.fill
    @State private var photo: PreparedPhoto?
    @State private var loading = false
    @State private var alert: PhotoAction?
    @State private var error: String?

    private enum PhotoAction: String, Identifiable {
        case clear, replace
        var id: String { rawValue }
    }

    private var saved: Bool { model.panel?.photo == true }

    var body: some View {
        VStack(spacing: 16) {
            ZStack {
                RoundedRectangle(cornerRadius: 20).fill(Color.panel)
                if let photo {
                    Image(decorative: photo.preview, scale: 1)
                        .resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 12))
                        .padding(12)
                } else {
                    VStack(spacing: 12) {
                        Image(systemName: "photo.on.rectangle.angled").font(.system(size: 38))
                        Text(saved ? "小屏已保存一张图片" : "选择一张喜欢的图片")
                        Text("240 × 240").font(.caption.monospacedDigit()).foregroundColor(.gray)
                    }.foregroundColor(.white)
                }
            }
            .frame(height: 240)
            .accessibilityLabel(photo == nil ? "尚未选择图片" : "本次选图预览")
            VStack(spacing: 14) {
                HStack {
                    PhotosPicker(selection: $picker, matching: .images) {
                        Label("选择照片", systemImage: "photo")
                    }
                    Button { files = true } label: { Label("浏览文件", systemImage: "folder") }
                }.buttonStyle(.bordered)
                Picker("显示方式", selection: $fit) {
                    Text("居中裁切").tag(PhotoFit.fill)
                    Text("完整显示").tag(PhotoFit.fit)
                }.pickerStyle(.segmented).disabled(source == nil)
            }
            .disabled(loading || model.writing)
            if loading {
                ProgressView("正在读取图片")
            } else if let error {
                Text(error).font(.callout).foregroundColor(.orange)
            } else if model.panel?.storage == false {
                Text("小屏的图片存储暂不可用。").foregroundColor(.orange)
            } else if let percent = model.progress {
                let complete = percent == PhotoPacket.byteCount
                ProgressView(value: Double(percent), total: Double(PhotoPacket.byteCount))
                if complete {
                    Text("正在校验图片…")
                } else {
                    Button(model.cancelled ? "正在取消…" : "取消上传") { model.cancelUpload() }
                        .disabled(model.cancelled)
                }
            } else {
                HStack {
                    Button(saved ? "替换小屏图片" : "上传到小屏") {
                        if saved { alert = .replace }
                        else if let photo { model.upload(photo.packet) }
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(photo == nil || photo?.packet.id == model.panel?.photoId)
                    if saved {
                        Button("清除图片", role: .destructive) { alert = .clear }.buttonStyle(.bordered)
                    }
                }
                .disabled(!model.ready || model.panel?.storage != true)
            }
            Text("预览仅显示本次选图。上传时只发送缩放后的像素，小屏断电后仍会保留最后一张图片。")
                .footnoteStyle()
        }
        .task(id: picker) {
            guard let item = picker else { return }
            loading = true
            defer { loading = false }
            let bytes = try? await item.loadTransferable(type: Data.self)
            if !Task.isCancelled { prepare(bytes) }
        }
        .fileImporter(isPresented: $files, allowedContentTypes: [.image]) { result in
            guard case .success(let url) = result else { return }
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            picker = nil
            prepare(try? Data(contentsOf: url, options: [.mappedIfSafe]))
        }
        .onChange(of: fit) { _ in prepare(source) }
        .alert(item: $alert) { action in
            let clear = action == .clear
            return Alert(title: Text(clear ? "清除小屏图片？" : "替换小屏图片？"),
                         message: Text("小屏当前保存的图片将被移除。"),
                         primaryButton: .destructive(Text(clear ? "清除" : "替换")) {
                            if clear { model.send(.photo("PHOTO CLEAR"), note: "已清除小屏图片") }
                            else if let photo { model.upload(photo.packet) }
                         }, secondaryButton: .cancel(Text("取消")))
        }
    }

    private func prepare(_ data: Data?) {
        guard let data, let result = try? PreparedPhoto.render(data, fit: fit) else {
            source = nil
            photo = nil
            error = "图片无法读取，请选择 60 MB 以内的本地图片。"
            return
        }
        source = data
        photo = result
        error = nil
    }
}
