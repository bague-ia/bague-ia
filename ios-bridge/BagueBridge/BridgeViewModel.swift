import Combine
import Foundation
import SwiftUI

@MainActor
final class BridgeViewModel: ObservableObject {
    @AppStorage("agentBaseURL") var agentBaseURL: String = "http://192.168.1.50:8000"
    @AppStorage("speechLocale") var speechLocale: String = "fr-FR"

    @Published var lastTranscription: String = ""
    @Published var lastReply: String = ""
    @Published var lastTools: [ToolCallSummary] = []
    @Published var logs: [String] = []
    @Published var isProcessing: Bool = false

    let bleManager = BLEManager()
    private let transcriber = SpeechTranscriber()
    private let agentClient = AgentClient()
    private var cancellables = Set<AnyCancellable>()

    init() {
        bleManager.objectWillChange
            .receive(on: RunLoop.main)
            .sink { [weak self] _ in
                self?.objectWillChange.send()
            }
            .store(in: &cancellables)

        bleManager.onLog = { [weak self] msg in
            Task { @MainActor in
                self?.appendLog(msg)
            }
        }

        bleManager.onAudioReceived = { [weak self] wavURL in
            Task { @MainActor in
                await self?.handleReceivedAudio(wavURL: wavURL)
            }
        }
    }

    func appendLog(_ message: String) {
        let formatter = DateFormatter()
        formatter.dateFormat = "HH:mm:ss"
        let line = "\(formatter.string(from: Date())) \(message)"
        logs.insert(line, at: 0)
        if logs.count > 60 {
            logs.removeLast(logs.count - 60)
        }
    }

    func sendManualTestCommand(_ text: String) {
        Task {
            await forwardToAgent(transcribedText: text)
        }
    }

    private func handleReceivedAudio(wavURL: URL) async {
        isProcessing = true
        defer {
            isProcessing = false
            try? FileManager.default.removeItem(at: wavURL)
        }

        do {
            appendLog("[Speech] Transcription Apple Speech (\(speechLocale))...")
            let text = try await transcriber.transcribe(wavURL: wavURL, localeIdentifier: speechLocale)
            lastTranscription = text
            appendLog("[Speech] Transcrit : \"\(text)\"")
            await forwardToAgent(transcribedText: text)
        } catch {
            appendLog("[Erreur] \(error.localizedDescription)")
        }
    }

    private func forwardToAgent(transcribedText: String) async {
        isProcessing = true
        defer { isProcessing = false }

        do {
            appendLog("[HTTP] Envoi vers \(agentBaseURL)/command...")
            let response = try await agentClient.sendCommand(text: transcribedText, baseURL: agentBaseURL)
            lastTranscription = response.text
            lastReply = response.reply
            lastTools = response.toolsCalled
            appendLog("[Agent] Réponse reçue (\(response.toolsCalled.count) outil(s) exécuté(s)).")
        } catch {
            appendLog("[HTTP Erreur] \(error.localizedDescription)")
        }
    }
}
