import Foundation
import Speech

enum SpeechError: LocalizedError {
    case permissionDenied
    case recognizerUnavailable
    case emptyTranscription

    var errorDescription: String? {
        switch self {
        case .permissionDenied:
            return "Autorisation Apple Speech refusée dans Réglages."
        case .recognizerUnavailable:
            return "SFSpeechRecognizer indisponible pour cette langue."
        case .emptyTranscription:
            return "Aucun texte n'a pu être transcrit depuis l'audio."
        }
    }
}

final class SpeechTranscriber {
    func requestPermission() async -> Bool {
        await withCheckedContinuation { continuation in
            SFSpeechRecognizer.requestAuthorization { status in
                continuation.resume(returning: status == .authorized)
            }
        }
    }

    func transcribe(wavURL: URL, localeIdentifier: String = "fr-FR") async throws -> String {
        let authorized = await requestPermission()
        guard authorized else {
            throw SpeechError.permissionDenied
        }

        guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: localeIdentifier)),
              recognizer.isAvailable else {
            throw SpeechError.recognizerUnavailable
        }

        let request = SFSpeechURLRecognitionRequest(url: wavURL)
        request.shouldReportPartialResults = false

        return try await withCheckedThrowingContinuation { continuation in
            var didResume = false
            var task: SFSpeechRecognitionTask?

            task = recognizer.recognitionTask(with: request) { result, error in
                if didResume { return }

                if let error {
                    didResume = true
                    task?.cancel()
                    continuation.resume(throwing: error)
                    return
                }

                if let result, result.isFinal {
                    didResume = true
                    let text = result.bestTranscription.formattedString.trimmingCharacters(in: .whitespacesAndNewlines)
                    if text.isEmpty {
                        continuation.resume(throwing: SpeechError.emptyTranscription)
                    } else {
                        continuation.resume(returning: text)
                    }
                }
            }
        }
    }
}
