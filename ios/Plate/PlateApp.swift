import SwiftUI

@main struct PlateApp: App {
    @StateObject private var store = PlateStore()
    var body: some Scene {
        WindowGroup {
            RootView().environmentObject(store)
                .tint(Color.cardinal)
                .alert("Plate", isPresented: Binding(get: { store.error != nil }, set: { if !$0 { store.error = nil } })) {
                    Button("OK") { store.error = nil }
                } message: { Text(store.error ?? "") }
        }
    }
}
extension Color {
    static let cardinal = Color(red: 0.57, green: 0.12, blue: 0.18)
    static let paper = Color(red: 0.98, green: 0.96, blue: 0.92)
}
struct RootView: View {
    @EnvironmentObject var store: PlateStore
    var body: some View {
        if store.storageBlocked {
            ContentUnavailableView("Local data needs attention", systemImage: "externaldrive.badge.exclamationmark", description: Text("Plate has preserved your saved file. See the error message and the recovery instructions in the README."))
        } else if !store.state.onboarded {
            OnboardingView()
        } else {
            TabView {
                TodayView().tabItem { Label("Today", systemImage: "fork.knife") }
                HistoryView().tabItem { Label("Your choices", systemImage: "clock") }
                PreferencesView().tabItem { Label("Preferences", systemImage: "slider.horizontal.3") }
            }
        }
    }
}
struct TodayView: View {
    @EnvironmentObject var store: PlateStore
    @Environment(\.scenePhase) var phase
    @State private var selectedHall: HallMenu?
    @State private var showConnection = false
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    HStack {
                        Label("USC DINING", systemImage: "sun.max").font(.caption.weight(.semibold)).tracking(2)
                        Spacer()
                        Text(CampusClock.day()).font(.caption.monospacedDigit())
                    }.foregroundStyle(.secondary)
                    VStack(alignment: .leading, spacing: 8) {
                        Text("What sounds\ngood today?").font(.system(size: 38, weight: .bold, design: .serif))
                        Text("Three halls. A little less deciding.").foregroundStyle(.secondary)
                    }
                    Picker("Meal period", selection: $store.meal) {
                        ForEach(store.meals, id: \.self) { Text($0.capitalized).tag($0) }
                    }.pickerStyle(.segmented)
                    if store.busy {
                        ProgressView("Finding your \(store.meal) picks…").frame(maxWidth: .infinity).padding(30)
                    } else if let result = store.recommendation {
                        if result.mode == "demo" {
                            Notice(text: "Demo · sample menus and simulated scores. Not live AI predictions.", icon: "testtube.2")
                        }
                        if result.partial { Notice(text: "Partial comparison · some halls have no valid menu for this meal.", icon: "exclamationmark.circle") }
                        if result.predictionStatus != "ready" { Notice(text: result.message, icon: "sparkles") }
                        if let vote = store.todayVote {
                            Notice(text: "Today's choice is saved: \(hallName(vote.hall)) · \(vote.meal). Voting reopens tomorrow.", icon: "checkmark.seal.fill")
                        } else {
                            Text("Choose once today. Your vote is final, even if you switch meals.").font(.footnote).foregroundStyle(.secondary)
                        }
                        ForEach(result.menus) { menu in
                            HallCard(menu: menu, probability: result.probabilities[menu.id],
                                     locked: store.todayVote != nil || !menu.available,
                                     chosen: store.todayVote?.hall == menu.id && store.todayVote?.meal == menu.meal) {
                                selectedHall = menu
                            }
                        }
                        Text("Estimates of personal menu appeal—not nutrition or allergy guidance. Menus may change. Check USC Dining for dietary details.")
                            .font(.caption).foregroundStyle(.secondary)
                        Link("View official USC menus ↗", destination: URL(string: "https://hospitality.usc.edu/dining-hall-menus/")!).font(.footnote)
                        Text("\(result.provider ?? result.mode) · Trace \(result.traceID.prefix(8))").font(.caption2.monospaced()).foregroundStyle(.secondary)
                    } else {
                        ContentUnavailableView("Let's connect", systemImage: "network", description: Text("Start the Plate backend on your Mac, then check the connection settings."))
                        Button("Connection settings") { showConnection = true }.buttonStyle(.borderedProminent)
                        Button("Try again") { Task { await store.refresh() } }.buttonStyle(.bordered)
                    }
                }.padding(22)
            }
            .background(Color.paper)
            .navigationTitle("Plate").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) { Button { Task { await store.refresh() } } label: { Image(systemName: "arrow.clockwise") }.disabled(store.busy).accessibilityLabel("Refresh menus") }
            }
            .task(id: store.meal) { await store.refresh() }
            .onChange(of: phase) { _, value in if value == .active { Task { await store.refresh() } } }
            .refreshable { await store.refresh() }
            .sheet(isPresented: $showConnection) { ConnectionView() }
            .alert("Save your daily choice?", isPresented: Binding(get: { selectedHall != nil }, set: { if !$0 { selectedHall = nil } })) {
                Button("Cancel", role: .cancel) { selectedHall = nil }
                Button("Save choice") {
                    if let menu = selectedHall {
                        let predictionsVisible = store.recommendation?.probabilities.isEmpty == false
                        store.vote(menu.id, predictionSeen: predictionsVisible)
                    }
                    selectedHall = nil
                }
            } message: { Text("\(selectedHall?.name ?? "This hall") for \(store.meal). You cannot change or repeat this vote today.") }
        }
    }
}
func hallName(_ id: String) -> String { ["evk": "EVK", "parkside": "Parkside", "university-village": "USC Village"][id] ?? id }
struct Notice: View {
    let text: String; let icon: String
    var body: some View { Label(text, systemImage: icon).font(.footnote).padding(14).frame(maxWidth: .infinity, alignment: .leading).background(Color.cardinal.opacity(0.07), in: RoundedRectangle(cornerRadius: 14)) }
}
struct HallCard: View {
    let menu: HallMenu; let probability: Double?; let locked: Bool; let chosen: Bool; let action: () -> Void
    @State private var menuExpanded = false
    @State private var staplesExpanded = false
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(menu.name).font(.title2.bold())
                    Text(menu.available ? "\(menu.items.count) dishes · \(menu.meal.capitalized)" : menu.status.capitalized).font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName: menu.id == "parkside" ? "leaf" : menu.id == "evk" ? "house" : "building.2").font(.title2).foregroundStyle(Color.cardinal)
            }
            if menu.available {
                Text(menu.rotatingItems.isEmpty ? "Your everyday favorites are available below." : menu.rotatingItems.prefix(3).map(\.name).joined(separator: " · "))
                    .font(.subheadline).fixedSize(horizontal: false, vertical: true)
                if let probability {
                    HStack(alignment: .firstTextBaseline) {
                        Text(probability, format: .percent.precision(.fractionLength(1))).font(.system(size: 30, weight: .bold, design: .rounded)).foregroundStyle(Color.cardinal)
                        Text("estimated top choice").font(.caption).foregroundStyle(.secondary)
                    }
                    ProgressView(value: probability).tint(.cardinal).accessibilityLabel("Preference probability")
                }
                DisclosureGroup("Full menu", isExpanded: $menuExpanded) {
                    VStack(alignment: .leading, spacing: 14) {
                        if !menu.stapleItems.isEmpty && !menu.rotatingItems.isEmpty {
                            Text("Today's dishes").font(.headline)
                        }
                        ForEach(Array(menu.sections(staples: false).enumerated()), id: \.offset) { _, station in
                            Text(station.name).font(.subheadline.bold()).padding(.top, 6)
                            ForEach(Array(station.items.enumerated()), id: \.offset) { _, item in
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(item.name).font(.subheadline)
                                    if !item.labels.isEmpty { Text(item.labels.joined(separator: " · ")).font(.caption2).foregroundStyle(.secondary) }
                                }
                            }
                        }
                        if !menu.stapleItems.isEmpty {
                            DisclosureGroup("Everyday staples (\(menu.stapleItems.count))", isExpanded: $staplesExpanded) {
                                VStack(alignment: .leading, spacing: 14) {
                                    Text("Regularly served here at \(menu.meal), based on recent menus.")
                                        .font(.caption).foregroundStyle(.secondary)
                                    ForEach(Array(menu.sections(staples: true).enumerated()), id: \.offset) { _, station in
                                        Text(station.name).font(.subheadline.bold())
                                        ForEach(Array(station.items.enumerated()), id: \.offset) { _, item in
                                            VStack(alignment: .leading, spacing: 3) {
                                                Text(item.name).font(.subheadline)
                                                if !item.labels.isEmpty { Text(item.labels.joined(separator: " · ")).font(.caption2).foregroundStyle(.secondary) }
                                            }
                                        }
                                    }
                                }.frame(maxWidth: .infinity, alignment: .leading).padding(.top, 8)
                            }
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.font(.footnote)
                Button(action: action) { Label(chosen ? "Your saved choice" : "I prefer this one", systemImage: chosen ? "checkmark" : "heart").frame(maxWidth: .infinity).padding(.vertical, 4) }
                    .buttonStyle(.borderedProminent).disabled(locked)
            } else { Text(menu.message).font(.subheadline).foregroundStyle(.secondary) }
        }.padding(20).background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 22))
            .overlay(RoundedRectangle(cornerRadius: 22).stroke(chosen ? Color.cardinal : Color.primary.opacity(0.06), lineWidth: 1))
            .contentShape(RoundedRectangle(cornerRadius: 22))
            .onTapGesture {
                if menuExpanded { withAnimation { menuExpanded = false } }
            }
            .onChange(of: menuExpanded) { _, expanded in if !expanded { staplesExpanded = false } }
    }
}
struct OnboardingView: View {
    @EnvironmentObject var store: PlateStore
    @State private var connection = false
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    Image(systemName: "fork.knife.circle.fill").font(.system(size: 48)).foregroundStyle(Color.cardinal)
                    Text("Let's find your flavor.").font(.system(size: 34, weight: .bold, design: .serif))
                    Text("Just three quick taps. No typing.").foregroundStyle(.secondary)
                    Text("QUESTION \(min((store.state.tasteAnswers ?? []).count + 1, 3)) OF 3")
                        .font(.caption.weight(.semibold)).tracking(2).foregroundStyle(Color.cardinal)
                    if store.onboardingBusy {
                        ProgressView((store.state.tasteAnswers ?? []).isEmpty ? "Getting started…" : "Finding your next question…")
                            .frame(maxWidth: .infinity).padding(.vertical, 30)
                    } else if let result = store.onboarding, let question = result.question {
                        Text(question.title).font(.title2.bold()).fixedSize(horizontal: false, vertical: true)
                        ForEach(question.options) { option in
                            Button { Task { await store.answer(option.id) } } label: {
                                HStack {
                                    Text(option.label).font(.headline)
                                    Spacer()
                                    Image(systemName: "chevron.right").font(.subheadline)
                                }.padding(22).frame(maxWidth: .infinity, alignment: .leading)
                                    .background(.background, in: RoundedRectangle(cornerRadius: 18))
                                    .overlay(RoundedRectangle(cornerRadius: 18).stroke(Color.cardinal.opacity(0.18)))
                            }.buttonStyle(.plain)
                        }
                        if result.selectionSource == "ai" && result.historyStatus == "available" {
                            Text("Picked for you using recent USC menus.").font(.caption).foregroundStyle(.secondary)
                        } else if result.selectionSource == "fallback" {
                            Text("A quick taste question while personalized selection is unavailable.").font(.caption).foregroundStyle(.secondary)
                        }
                        if result.mode == "demo" { Text("Demo · sample question flow").font(.caption).foregroundStyle(.secondary) }
                    } else {
                        Button("Try again") { Task { await store.loadPair() } }.buttonStyle(.borderedProminent)
                    }
                    Button("Skip for now") { store.finishOnboarding() }.font(.footnote).disabled(store.onboardingBusy)
                    Text("Your answers stay editable in Preferences. Food preferences help personalize recommendations; they aren't allergy restrictions.")
                        .font(.caption).foregroundStyle(.secondary)
                }.padding(26)
            }.background(Color.paper)
                .toolbar { Button { connection = true } label: { Image(systemName: "network") }.accessibilityLabel("Connection settings") }
                .sheet(isPresented: $connection, onDismiss: { Task { await store.loadPair() } }) { ConnectionView() }
                .task { await store.loadPair() }
        }
    }
}
@ViewBuilder func preferenceFields(likes: Binding<String>, dislikes: Binding<String>) -> some View {
    VStack(alignment: .leading, spacing: 8) {
        Text("Foods & flavors you like").font(.subheadline.bold())
        TextField("e.g. spicy food, chicken, tomato pasta", text: likes, axis: .vertical).textFieldStyle(.roundedBorder)
        Text("Foods & flavors you dislike").font(.subheadline.bold()).padding(.top, 8)
        TextField("e.g. creamy sauces, mushrooms", text: dislikes, axis: .vertical).textFieldStyle(.roundedBorder)
        Text("Separate preferences with commas. These describe taste, not allergy restrictions.").font(.caption).foregroundStyle(.secondary)
    }
}
struct PreferencesView: View {
    @EnvironmentObject var store: PlateStore
    @State private var likes = ""
    @State private var dislikes = ""
    @State private var connection = false
    @State private var saved = false
    var body: some View {
        NavigationStack {
            Form {
                Section("Quick taste questions") {
                    ForEach((store.state.profile.tastePreferences ?? [:]).keys.sorted(), id: \.self) { key in
                        Label(tasteSummary(key, store.state.profile.tastePreferences?[key] ?? ""), systemImage: "checkmark.circle")
                    }
                    Button("Retake the three questions") { store.restartTasteQuestions() }
                    Text("Update your taste with a few taps. Your saved daily votes stay unchanged.").font(.footnote).foregroundStyle(.secondary)
                }
                Section("Optional extra preferences") {
                    preferenceFields(likes: $likes, dislikes: $dislikes)
                    Button("Save preferences") { store.savePreferences(likes: likes, dislikes: dislikes); saved = store.error == nil; Task { await store.refresh() } }
                    if saved { Label("Preferences saved", systemImage: "checkmark.circle").foregroundStyle(.green) }
                }
                Section {
                    if store.state.profile.inferences.isEmpty { Text("No tentative preferences yet.").foregroundStyle(.secondary) }
                    ForEach(store.state.profile.inferences.keys.sorted(), id: \.self) { key in
                        HStack { Text("\(store.state.profile.inferences[key] ?? "like"): \(key)"); Spacer(); Button("Remove") { store.removeInference(key) } }
                    }
                } header: { Text("Tentative onboarding inferences") } footer: { Text("These can be wrong. Remove an inference or set an explicit preference above to override it.") }
                Section("Connection") { Button("Backend settings") { connection = true }; Text(store.state.backendURL).font(.caption.monospaced()) }
                Section("About Plate") { Text("Plate estimates menu appeal, not location, queues, nutrition, or allergy safety. It is an independent student capstone, not an official USC app.").font(.footnote) }
            }.navigationTitle("Preferences")
                .onAppear { likes = store.state.profile.likes.joined(separator: ", "); dislikes = store.state.profile.dislikes.joined(separator: ", ") }
                .sheet(isPresented: $connection) { ConnectionView() }
        }
    }
}
struct ConnectionView: View {
    @EnvironmentObject var store: PlateStore
    @Environment(\.dismiss) var dismiss
    @State private var url = ""
    @State private var token = ""
    var body: some View {
        NavigationStack {
            Form {
                Section("Backend URL") {
                    TextField("http://127.0.0.1:8765", text: $url).textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                    Text("Simulator: use 127.0.0.1. iPhone: use your Mac's local IP or .local hostname on the same Wi-Fi, and start the server with --lan.").font(.footnote)
                }
                Section("Optional backend access token") {
                    SecureField("PLATE_ACCESS_TOKEN", text: $token).textInputAutocapitalization(.never).autocorrectionDisabled()
                    Text("Required for LAN mode. This is your own backend token, not your Cloudflare or Jev API key.").font(.footnote)
                }
                Section { Text("Local HTTP is supported for development. Use HTTPS for any remotely hosted backend.").font(.footnote) }
            }.navigationTitle("Connection").navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                    ToolbarItem(placement: .confirmationAction) { Button("Save") { if store.saveConnection(url: url, token: token) { dismiss() } } }
                }
                .onAppear { url = store.state.backendURL; token = AccessToken.read() }
        }
    }
}
struct HistoryView: View {
    @EnvironmentObject var store: PlateStore
    @State private var exportURL: URL?
    var body: some View {
        NavigationStack {
            List {
                if store.state.votes.isEmpty { ContentUnavailableView("Your taste, over time", systemImage: "heart.text.clipboard", description: Text("Your daily menu choices will appear here.")) }
                ForEach(store.state.votes.reversed()) { vote in
                    VStack(alignment: .leading, spacing: 8) {
                        HStack { Text(hallName(vote.hall)).font(.headline); Spacer(); Text(vote.date).font(.caption.monospacedDigit()) }
                        Text("\(vote.meal.capitalized) · \(vote.mode == "demo" ? "Sample menu" : "Live menu")").font(.subheadline).foregroundStyle(.secondary)
                        if let chosen = vote.menus.first(where: { $0.id == vote.hall }) {
                            Text(chosen.items.prefix(3).map(\.name).joined(separator: " · ")).font(.caption)
                        }
                        Text("Trace \(vote.traceID.prefix(8))").font(.caption2.monospaced()).foregroundStyle(.secondary)
                    }.padding(.vertical, 6)
                }
                Section {
                    Button("Prepare feedback export") { exportURL = store.export() }
                    if let exportURL { ShareLink("Share JSON export", item: exportURL) }
                } footer: { Text("The export contains your food preferences, choices, menu snapshots, and prediction traces. It contains no API credentials.") }
            }.navigationTitle("Your choices")
        }
    }
}
