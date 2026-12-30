import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

// Ignore captive-portal redirects. No selected image may be forwarded off-device.
private final class LocalOnly: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

@MainActor
final class PanelAPI: PanelTransport {
    #if PROTOCOL_TESTS
    private let endpoint: String
    init(testPort: UInt16) { endpoint = "http://127.0.0.1:\(testPort)/api/" }
    #else
    private let endpoint = "http://192.168.4.1/api/"
    #endif

    private let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.httpCookieStorage = nil
        configuration.urlCredentialStorage = nil
        configuration.urlCache = nil
        configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
        configuration.allowsCellularAccess = false
        configuration.httpMaximumConnectionsPerHost = 1
        configuration.timeoutIntervalForRequest = 3
        configuration.timeoutIntervalForResource = 6
        return URLSession(configuration: configuration, delegate: LocalOnly(), delegateQueue: nil)
    }()

    deinit { session.invalidateAndCancel() }

    private func request(_ command: Command) async throws -> Data {
        let route = try command.route
        guard let url = URL(string: endpoint + route) else { throw PanelError.invalid }
        var request = URLRequest(url: url)
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if case let .photo(body) = command {
            guard body.utf8.count <= 3880 else { throw PanelError.invalid }
            request.httpMethod = "POST"
            request.setValue("text/plain", forHTTPHeaderField: "Content-Type")
            request.httpBody = Data(body.utf8)
        }
        let (data, response) = try await session.data(for: request)
        guard let response = response as? HTTPURLResponse else { throw PanelError.incompatible }
        guard response.statusCode != 400 else { throw PanelError.rejected }
        guard response.statusCode == 200, response.mimeType == "application/json",
              data.count <= 4096 else { throw PanelError.incompatible }
        return data
    }

    func state() async throws -> Panel {
        let data = try await request(.state)
        return try Panel.decode(data)
    }

    private struct Acknowledgement: Decodable {
        let ok: Bool
    }

    func perform(_ command: Command) async throws {
        let data = try await request(command)
        guard (try? JSONDecoder().decode(Acknowledgement.self, from: data))?.ok == true else {
            throw PanelError.rejected
        }
    }

    @MainActor
    func upload(_ image: PhotoPacket, progress: (Int) -> Bool) async throws -> Panel {
        try await perform(.photo("PHOTO BEGIN \(image.id)"))
        do {
            for index in 0..<PhotoPacket.blocks {
                guard progress(index * PhotoPacket.blockSize) else { throw CancellationError() }
                let block = Command.photo(image.block(index))
                do {
                    try await perform(block)
                } catch let error as URLError where error.code == .timedOut || error.code == .networkConnectionLost {
                    // The board accepts a duplicate of exactly the last acknowledged block.
                    try await perform(block)
                }
            }
            guard progress(image.data.count) else { throw CancellationError() }
        } catch {
            try? await perform(.photo("PHOTO CANCEL"))
            throw error
        }
        // Never repeat END. Read the CRC back even if the final reply was lost.
        do {
            try await perform(.photo("PHOTO END"))
        } catch is URLError {
            // A lost reply can still mean the device has committed the image.
        }
        guard let saved = try? await state(), saved.photo, saved.photoId == image.id else {
            throw PanelError.unconfirmed
        }
        return saved
    }
}
