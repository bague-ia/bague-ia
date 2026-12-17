import SwiftUI

struct ContentView: View {
    @StateObject private var viewModel = BridgeViewModel()
    @State private var manualPrompt: String = "Note que la bague iOS fonctionne"

    var body: some View {
        NavigationStack {
            Form {
                Section("1. Connexion Bague BLE") {
                    HStack {
                        Text("État")
                        Spacer()
                        Text(viewModel.bleManager.state.rawValue)
                            .foregroundStyle(statusColor)
                            .bold()
                    }

                    if let name = viewModel.bleManager.connectedDeviceName {
                        HStack {
                            Text("Périphérique")
                            Spacer()
                            Text(name)
                                .foregroundStyle(.secondary)
                        }
                    }

                    if viewModel.bleManager.state == .receiving {
                        ProgressView(value: viewModel.bleManager.progress) {
                            Text("Réception audio \(Int(viewModel.bleManager.progress * 100))%")
                        }
                    }

                    HStack {
                        Button("Scanner / Connecter") {
                            viewModel.bleManager.startScanning()
                        }
                        .buttonStyle(.borderedProminent)

                        Button("Déconnecter") {
                            viewModel.bleManager.disconnect()
                        }
                        .buttonStyle(.bordered)
                    }

                    Button("Déclencher test 7s (TRIGGER BLE)") {
                        viewModel.bleManager.sendRemoteTrigger()
                    }
                    .disabled(viewModel.bleManager.state != .connected)
                }

                Section("2. Serveur /ai-agent (Wi-Fi local)") {
                    TextField("http://IP_DU_PC:8000", text: $viewModel.agentBaseURL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)

                    Picker("Langue Apple Speech", selection: $viewModel.speechLocale) {
                        Text("Français (fr-FR)").tag("fr-FR")
                        Text("English (en-US)").tag("en-US")
                    }

                    HStack {
                        TextField("Test HTTP direct...", text: $manualPrompt)
                        Button("Tester") {
                            viewModel.sendManualTestCommand(manualPrompt)
                        }
                        .disabled(viewModel.isProcessing || manualPrompt.trimmingCharacters(in: .whitespaces).isEmpty)
                    }
                }

                if !viewModel.lastTranscription.isEmpty || !viewModel.lastReply.isEmpty {
                    Section("3. Dernier résultat") {
                        if !viewModel.lastTranscription.isEmpty {
                            VStack(alignment: .leading, spacing: 4) {
                                Text("Transcription :")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                                Text(viewModel.lastTranscription)
                            }
                        }

                        if !viewModel.lastTools.isEmpty {
                            VStack(alignment: .leading, spacing: 4) {
                                Text("Outils déclenchés :")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                                ForEach(viewModel.lastTools) { tool in
                                    Text("• \(tool.name)(\(tool.argsDescription))")
                                        .font(.caption.monospaced())
                                }
                            }
                        }

                        if !viewModel.lastReply.isEmpty {
                            VStack(alignment: .leading, spacing: 4) {
                                Text("Réponse Gemini :")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                                Text(viewModel.lastReply)
                            }
                        }
                    }
                }

                Section("4. Journal en direct") {
                    if viewModel.logs.isEmpty {
                        Text("Aucun événement pour le moment.")
                            .foregroundStyle(.secondary)
                    } else {
                        ForEach(viewModel.logs, id: \.self) { entry in
                            Text(entry)
                                .font(.caption.monospaced())
                        }
                    }
                }
            }
            .navigationTitle("Bague IA Bridge")
        }
    }

    private var statusColor: Color {
        switch viewModel.bleManager.state {
        case .connected, .receiving, .recording:
            return .green
        case .scanning, .connecting:
            return .orange
        case .bluetoothUnavailable:
            return .red
        case .idle:
            return .secondary
        }
    }
}
