import Foundation

struct ToolCallSummary: Identifiable {
    let id = UUID()
    let name: String
    let argsDescription: String
    let result: String
}

struct AgentResponse {
    let text: String
    let reply: String
    let toolsCalled: [ToolCallSummary]
}

enum AgentClientError: LocalizedError {
    case invalidURL
    case serverError(statusCode: Int, message: String)
    case invalidResponse

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "URL du serveur /ai-agent invalide."
        case .serverError(let code, let message):
            return "Erreur HTTP \(code) du serveur /ai-agent : \(message)"
        case .invalidResponse:
            return "Réponse JSON inattendue du serveur /ai-agent."
        }
    }
}

final class AgentClient {
    func sendCommand(text: String, baseURL: String) async throws -> AgentResponse {
        let cleanBase = baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard let url = URL(string: "\(cleanBase)/command") else {
            throw AgentClientError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 45
        request.httpBody = try JSONSerialization.data(withJSONObject: ["text": text])

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw AgentClientError.invalidResponse
        }

        guard (200...299).contains(http.statusCode) else {
            let body = String(data: data, encoding: .utf8) ?? ""
            throw AgentClientError.serverError(statusCode: http.statusCode, message: body)
        }

        guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let reply = json["reply"] as? String else {
            throw AgentClientError.invalidResponse
        }

        let echoedText = (json["text"] as? String) ?? text
        let rawTools = (json["tools_called"] as? [[String: Any]]) ?? []
        let tools = rawTools.map { item -> ToolCallSummary in
            let name = (item["name"] as? String) ?? "outil"
            let result = (item["result"] as? String) ?? ""
            let argsObj = item["args"] ?? [:]
            let argsData = (try? JSONSerialization.data(withJSONObject: argsObj)) ?? Data()
            let argsStr = String(data: argsData, encoding: .utf8) ?? "{}"
            return ToolCallSummary(name: name, argsDescription: argsStr, result: result)
        }

        return AgentResponse(text: echoedText, reply: reply, toolsCalled: tools)
    }
}
