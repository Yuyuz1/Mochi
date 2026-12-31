import Foundation

// A Hann-windowed FFT with logarithmic bands. The same code runs in the two
// apps and the protocol tests. Mix channel power so opposite phases survive.
struct Spectrum {
    static let silence = [UInt8](repeating: 0, count: 16)
    let size: Int
    private let window: [Double]
    private let order: [Int]
    private let cosine: [Double]
    private let sine: [Double]
    private let bins: [Int]
    private var reference = 0.035
    private var envelope = [Double](repeating: 0, count: 16)

    init(sampleRate: Double) {
        var n = 512
        while n < 8192 && Double(n) * 24 < sampleRate { n *= 2 }
        size = n
        let step = 2 * Double.pi / Double(n)
        window = (0..<n).map { 0.5 - 0.5 * cos(step * Double($0)) }
        cosine = (0..<(n / 2)).map { cos(step * Double($0)) }
        sine = (0..<(n / 2)).map { -sin(step * Double($0)) }
        var reversed = [Int](repeating: 0, count: n)
        for i in 1..<n {
            reversed[i] = (reversed[i >> 1] >> 1) | ((i & 1) * (n / 2))
        }
        order = reversed
        let spacing = log(min(13_500, sampleRate * 0.405) / 50) / 15
        bins = (0..<(n / 2)).map { bin -> Int in
            let hz = Double(bin) * sampleRate / Double(n)
            guard hz >= 35 && hz < 16_500 else { return -1 }
            return min(15, max(0, Int((log(hz / 50) / spacing).rounded())))
        }
    }

    private func transform(_ samples: [Float], power: inout [Double]) {
        var real = [Double](repeating: 0, count: size)
        var imag = real
        for i in samples.indices {
            let x = samples[i]
            real[order[i]] = x.isFinite ? Double(min(1, max(-1, x))) * window[i] : 0
        }
        var half = 1
        while half < size {
            let jump = size / (half * 2)
            for start in stride(from: 0, to: size, by: half * 2) {
                for j in 0..<half {
                    let a = start + j, b = a + half
                    let c = cosine[j * jump], s = sine[j * jump]
                    let x = c * real[b] - s * imag[b]
                    let y = s * real[b] + c * imag[b]
                    real[b] = real[a] - x
                    imag[b] = imag[a] - y
                    real[a] += x
                    imag[a] += y
                }
            }
            half *= 2
        }
        for i in bins.indices where bins[i] >= 0 {
            power[bins[i]] += real[i] * real[i] + imag[i] * imag[i]
        }
    }

    mutating func measure(_ channels: [[Float]]) -> [UInt8] {
        guard !channels.isEmpty, channels.allSatisfy({ $0.count == size }) else { return Self.silence }
        var power = [Double](repeating: 0, count: 16)
        for channel in channels { transform(channel, power: &power) }
        let scale = 4 / (Double(size) * sqrt(Double(channels.count)))
        for band in power.indices {
            let high = Double(band) / 15
            power[band] = max(0, sqrt(power[band]) * scale - 0.0006) * (1 + 1.5 * high * high)
        }
        let peak = power.max() ?? 0
        reference = max(0.006, reference * 0.96, peak)
        var values = Self.silence
        for band in power.indices {
            let level = pow(max(0, power[band] / reference - 0.003), 0.55)
            envelope[band] = peak == 0 ? 0 : max(level, envelope[band] * 0.56)
            values[band] = UInt8(clamping: Int((envelope[band] * 255).rounded()))
        }
        return values
    }
}
