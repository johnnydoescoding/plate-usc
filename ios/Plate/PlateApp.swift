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
    static let selectedHall = Color(red: 0.1, green: 0.42, blue: 0.23)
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
    @State private var showConnection = false
    @State private var now = Date()
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    VStack(alignment: .leading, spacing: 8) {
                        Text(CampusClock.weekday(store.menuDate)).font(.headline)
                        HStack {
                            DatePicker("Menu date", selection: $store.menuDate, displayedComponents: .date)
                                .labelsHidden().datePickerStyle(.compact)
                                .environment(\.timeZone, TimeZone(identifier: "America/Los_Angeles")!)
                            Spacer()
                            Text("\(CampusClock.time(now)) PT").font(.caption.monospacedDigit())
                                .accessibilityLabel("Current Los Angeles time, \(CampusClock.time(now))")
                        }.foregroundStyle(.secondary)
                        HStack(spacing: 7) {
                            let isOpen = store.mealAvailability?.currentHours?.isOpen(at: now)
                            Circle().fill(isOpen == true ? Color.selectedHall : isOpen == false ? Color.red : Color.secondary)
                                .frame(width: 8, height: 8)
                            Text(isOpen == true ? "Open" : isOpen == false ? "Closed" : "Hours unavailable")
                                .font(.caption.weight(.medium))
                        }
                        .accessibilityElement(children: .combine)
                        .accessibilityHint("Current dining hall status. Open means at least one hall is open now.")
                    }
                    HStack(spacing: 6) {
                        ForEach(store.meals, id: \.self) { meal in
                            MealOption(meal: meal, status: store.mealAvailability?.date == store.menuDay ? store.mealAvailability?.status(for: meal, at: now) ?? "unknown" : "unknown",
                                       selected: store.meal == meal) { store.meal = meal }
                        }
                    }.accessibilityElement(children: .contain).accessibilityLabel("Meal period")
                    if store.busy {
                        ProgressView("Finding your \(store.meal) picks…").frame(maxWidth: .infinity).padding(30)
                    } else if let result = store.recommendation {
                        if result.mode == "demo" {
                            Notice(text: "Demo · sample menus and simulated scores. Not live AI predictions.", icon: "testtube.2")
                        }
                        ForEach(result.menus) { menu in
                            HallCard(menu: menu, probability: result.probabilities[menu.id],
                                     locked: !menu.available,
                                     chosen: store.todayVote?.date == result.date && store.todayVote?.hall == menu.id && store.todayVote?.meal == menu.meal) {
                                store.vote(menu.id, predictionSeen: !result.probabilities.isEmpty)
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
            .task(id: store.meal + store.menuDay) { await store.refresh() }
            .onReceive(Timer.publish(every: 30, on: .main, in: .common).autoconnect()) { value in
                if store.menuDay == CampusClock.day(now) { store.menuDate = value }
                now = value
            }
            .onChange(of: phase) { _, value in if value == .active { Task { await store.refresh() } } }
            .refreshable { await store.refresh() }
            .sheet(isPresented: $showConnection) { ConnectionView() }
        }
    }
}
struct MealOption: View {
    let meal: String
    let status: String
    let selected: Bool
    let action: () -> Void
    @Environment(\.colorScheme) private var scheme
    private var color: Color {
        if status == "available" { return scheme == .dark ? .green : Color(red: 0.1, green: 0.42, blue: 0.23) }
        if status == "missing" || status == "expired" { return Color.red.opacity(0.6) }
        return .secondary
    }
    var body: some View {
        Button(action: action) {
            Text(meal.capitalized).font(.caption.weight(.semibold))
                .lineLimit(1).minimumScaleFactor(0.8)
                .frame(maxWidth: .infinity, minHeight: 44)
                .foregroundStyle(color)
                .background(color.opacity(status == "missing" || status == "expired" ? 0.06 : 0.12), in: RoundedRectangle(cornerRadius: 10))
                .overlay(RoundedRectangle(cornerRadius: 10).stroke(selected ? Color.primary : color.opacity(0.25), lineWidth: selected ? 2 : 1))
        }.buttonStyle(.plain)
            .accessibilityValue(status == "available" ? "Menu available" : status == "expired" ? "Meal period ended" : status == "missing" ? "No menus at any hall" : "Availability unknown")
            .accessibilityAddTraits(selected ? .isSelected : [])
    }
}
func hallName(_ id: String) -> String { ["evk": "EVK", "parkside": "Parkside", "university-village": "USC Village"][id] ?? id }
struct Notice: View {
    let text: String; let icon: String
    var body: some View { Label(text, systemImage: icon).font(.footnote).padding(14).frame(maxWidth: .infinity, alignment: .leading).background(Color.cardinal.opacity(0.07), in: RoundedRectangle(cornerRadius: 14)) }
}
struct HallCard: View {
    @EnvironmentObject var store: PlateStore
    let menu: HallMenu; let probability: Double?; let locked: Bool; let chosen: Bool; let action: () -> Void
    var savedDate: String? = nil
    var allowVoting = true
    var historicalComparison = false
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    private var summaryLayout: AnyLayout {
        dynamicTypeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: 8))
            : AnyLayout(HStackLayout(alignment: .top, spacing: 12))
    }
    @State private var menuExpanded = false
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .center, spacing: 8) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(menu.name).font(.headline)
                    if let savedDate {
                        Text("\(savedDate) · \(menu.meal.capitalized)").font(.caption2).foregroundStyle(.secondary)
                    } else {
                        Text(menu.meal.capitalized).font(.caption2).foregroundStyle(.secondary)
                    }
                }
                Spacer(minLength: 4)
                DiningLogo(hall: menu.id, compact: true)
            }
            if menu.available {
                summaryLayout {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(menu.featuredSpecialty ?? "No specials")
                            .font(.subheadline).fixedSize(horizontal: false, vertical: true)
                        if let probability {
                            Text(probability, format: .percent.precision(.fractionLength(1)))
                                .font(.system(size: 26, weight: .bold, design: .rounded)).foregroundStyle(Color.cardinal)
                                .accessibilityLabel("Estimated top choice, \(probability.formatted(.percent))")
                            Text("estimated top choice").font(.caption2).foregroundStyle(.secondary)
                            ProgressView(value: probability).tint(.cardinal).accessibilityLabel("Preference probability")
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading)
                    if menu.featuredSpecialty != nil, let photo = menu.storyPhotos?.first {
                        StoryPhotoView(photo: photo, backendURL: store.state.backendURL)
                    }
                }
                DisclosureGroup("Full menu", isExpanded: $menuExpanded) {
                    VStack(alignment: .leading, spacing: 14) {
                        ForEach(Array(menu.stations.enumerated()), id: \.offset) { _, station in
                            Text(station.name).font(.subheadline.bold()).padding(.top, 6)
                            ForEach(Array(station.items.enumerated()), id: \.offset) { _, item in
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(item.name).font(.subheadline)
                                    if !item.labels.isEmpty { Text(item.labels.joined(separator: " · ")).font(.caption2).foregroundStyle(.secondary) }
                                }
                            }
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.font(.footnote)
                if allowVoting && (historicalComparison || menu.date == CampusClock.day()) {
                    Button(action: action) { Label(chosen ? "Selected" : "I prefer this one", systemImage: chosen ? "checkmark" : "heart").font(.subheadline.weight(.semibold)).frame(maxWidth: .infinity, minHeight: 34) }
                        .buttonStyle(.plain)
                        .foregroundStyle(chosen ? Color.selectedHall : Color.cardinal)
                        .background((chosen ? Color.selectedHall : Color.cardinal).opacity(chosen ? 0.10 : 0), in: RoundedRectangle(cornerRadius: 9))
                        .overlay(RoundedRectangle(cornerRadius: 9).stroke(chosen ? Color.selectedHall : Color.cardinal, lineWidth: 1))
                        .accessibilityAddTraits(chosen ? .isSelected : [])
                        .disabled(locked)
                }
            } else { Text(menu.message).font(.subheadline).foregroundStyle(.secondary) }
        }.padding(12).background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).stroke(chosen ? Color.selectedHall : Color.primary.opacity(0.08), lineWidth: 1))
            .contentShape(RoundedRectangle(cornerRadius: 16))
            .onTapGesture {
                if savedDate != nil { withAnimation { menuExpanded.toggle() } }
                else if menuExpanded { withAnimation { menuExpanded = false } }
            }
    }
}
struct StoryPhotoView: View {
    let photo: StoryPhoto
    let backendURL: String
    @State private var image: UIImage?
    @State private var loading = true
    @State private var attempt = 0
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            if let image {
                Image(uiImage: image).resizable().scaledToFill().frame(width: 116, height: 92)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    .accessibilityLabel("\(photo.label) of \(photo.specialty)")
                if photo.kind != "generated" {
                    Text("Previous serving\(photo.servedDate.map { " · " + $0 } ?? " · date unknown")")
                        .font(.system(size: 10)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
            else if loading {
                ProgressView().frame(width: 116, height: 92).accessibilityLabel("Loading specialty image")
            } else {
                Button("Retry specialty image") { attempt += 1 }.font(.caption)
            }
        }.frame(width: 116, alignment: .leading).task(id: backendURL + photo.image + String(attempt)) {
            image = nil
            loading = true
            defer { loading = false }
            guard photo.image.range(of: #"^[a-f0-9]{64}\.(png|jpg)$"#, options: .regularExpression) != nil,
                  let url = URL(string: backendURL + (photo.kind == "generated" ? "/special-images/" : "/story-images/") + photo.image) else { return }
            var request = URLRequest(url: url)
            request.timeoutInterval = 180
            let token = AccessToken.read()
            if !token.isEmpty { request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
            do {
                let (data, response) = try await URLSession.shared.data(for: request)
                guard !Task.isCancelled, (response as? HTTPURLResponse)?.statusCode == 200 else { return }
                image = UIImage(data: data)
            } catch { image = nil }
        }
    }
}
struct DiningLogo: View {
    let hall: String
    var compact = false
    private var logo: UIImage? {
        guard let url = Bundle.main.url(forResource: hall, withExtension: "png") else { return nil }
        return UIImage(contentsOfFile: url.path)
    }
    var body: some View {
        Group {
            if let logo {
                Image(uiImage: logo).renderingMode(.original).resizable().scaledToFit()
            } else {
                Text(hallName(hall)).font(.caption.bold()).foregroundStyle(.black)
            }
        }
        .frame(width: compact ? 88 : 108, height: compact ? 36 : 60)
        .padding(4)
        .background(.white, in: RoundedRectangle(cornerRadius: 8))
        .fixedSize()
        .accessibilityHidden(true)
    }
}
struct OnboardingView: View {
    @EnvironmentObject var store: PlateStore
    @State private var ethnicity = ""
    @State private var connection = false
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    Image(systemName: "fork.knife.circle.fill").font(.system(size: 48)).foregroundStyle(Color.cardinal)
                    Text("Let's find your flavor.").font(.system(size: 34, weight: .bold, design: .serif))
                    Text("Five questions, then ten menu comparisons. You can pause anytime.").foregroundStyle(.secondary)
                    Text((store.state.tasteAnswers ?? []).count < 5 ? "QUESTION \(min((store.state.tasteAnswers ?? []).count + 1, 5)) OF 5" : "MENU COMPARISON \(min((store.state.practiceChoices ?? []).count + 1, 10)) OF 10")
                        .font(.caption.weight(.semibold)).tracking(2).foregroundStyle(Color.cardinal)
                    if (store.state.tasteAnswers ?? []).count == 5 {
                        HistoricalComparisonContent()
                    } else if store.onboardingBusy {
                        ProgressView((store.state.tasteAnswers ?? []).isEmpty ? "Getting started…" : "Finding your next question…")
                            .frame(maxWidth: .infinity).padding(.vertical, 30)
                    } else if let result = store.onboarding, let question = result.question {
                        Text(question.title).font(.title2.bold()).fixedSize(horizontal: false, vertical: true)
                        if question.id == "ethnicity" {
                            Text("Optional").font(.caption).foregroundStyle(.secondary)
                            TextField("Your ethnicity", text: $ethnicity).textFieldStyle(.roundedBorder)
                            Button("Continue") { Task { await store.answer(ethnicity) } }.buttonStyle(.borderedProminent)
                            Button("Skip") { Task { await store.answer("") } }.buttonStyle(.bordered)
                        }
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
                    Button("Skip for now · resume later") { store.finishOnboarding() }.font(.footnote)
                    Text("Your answers stay editable in Preferences. Food preferences help personalize recommendations; they aren't allergy restrictions.")
                        .font(.caption).foregroundStyle(.secondary)
                }.padding(26)
            }.background(Color.paper)
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) { Button("Skip for now") { store.finishOnboarding() } }
                    ToolbarItem(placement: .topBarTrailing) { Button { connection = true } label: { Image(systemName: "network") }.accessibilityLabel("Connection settings") }
                }
                .sheet(isPresented: $connection, onDismiss: { Task { await store.loadPair() } }) { ConnectionView() }
                .task { await store.loadPair() }
        }
    }
}
struct HistoricalComparisonContent: View {
    @EnvironmentObject var store: PlateStore
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Which menu would you choose?").font(.title3.bold())
            Text("Past menus · choose based on the food").font(.caption).foregroundStyle(.secondary)
            if store.comparisonBusy {
                ProgressView("Loading menus…").frame(maxWidth: .infinity).padding()
            } else if let comparison = store.comparison {
                Text("\(comparison.date) · \(comparison.meal.capitalized)").font(.caption).foregroundStyle(.secondary)
                ForEach(comparison.menus) { menu in
                    HallCard(menu: menu, probability: nil, locked: store.comparisonBusy, chosen: false,
                             action: { Task { await store.chooseComparison(menu.id) } }, historicalComparison: true)
                }
                Button { Task { await store.chooseComparison("none") } } label: {
                    VStack(spacing: 3) {
                        Text("Neither").font(.headline)
                        Text("None of these menus appeals to me").font(.caption)
                    }.frame(maxWidth: .infinity).padding(.vertical, 8)
                }.buttonStyle(.bordered).disabled(store.comparisonBusy)
            } else {
                Text(store.comparisonMessage ?? "No past menus loaded yet.").font(.subheadline)
                Button("Try again") { Task { await store.loadComparison() } }
            }
        }
    }
}
struct MoreMenuChoicesView: View {
    @EnvironmentObject var store: PlateStore
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    Text("\((store.state.practiceChoices ?? []).count) comparisons saved").font(.caption).foregroundStyle(.secondary)
                    HistoricalComparisonContent()
                }.padding(20)
            }.background(Color.paper).navigationTitle("More menu choices")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar { Button("Done") { dismiss() } }
                .task { await store.loadComparison() }
        }
    }
}
struct PreferencesView: View {
    @EnvironmentObject var store: PlateStore
    @State private var moreChoices = false
    var body: some View {
        NavigationStack {
            Form {
                Section("Your preferences") {
                    ForEach(["spice", "seafood", "protein", "preparation"], id: \.self) { key in
                        if let value = store.state.profile.tastePreferences?[key] {
                            Label(tasteSummary(key, value), systemImage: "checkmark.circle")
                        }
                    }
                    LabeledContent("Ethnicity", value: store.state.profile.ethnicity ?? "Not provided")
                    Button("Retake the five questions") { store.restartTasteQuestions() }
                    Text("Your saved choices stay unchanged.").font(.footnote).foregroundStyle(.secondary)
                }
                Section("Help improve your recommendations") {
                    Button("Choose between past menus") { moreChoices = true }
                    Text("\((store.state.practiceChoices ?? []).count) menu comparisons saved").font(.caption).foregroundStyle(.secondary)
                    if !store.onboardingComplete {
                        Button("Resume onboarding") { store.resumeOnboarding() }
                        Text("\((store.state.tasteAnswers ?? []).count)/5 questions · \(min((store.state.practiceChoices ?? []).count, 10))/10 comparisons").font(.caption).foregroundStyle(.secondary)
                    }
                }
                Section("About Plate") { Text("Plate estimates menu appeal, not location, queues, nutrition, or allergy safety. It is an independent student capstone, not an official USC app.").font(.footnote) }
                Section("Saved choices") {
                    Text(store.syncMessage).font(.footnote)
                    Button("Retry sync") { Task {
                        do { try await store.syncHistory() }
                        catch { store.syncMessage = "Saved on this device. Could not reach the backend." }
                    } }
                }
            }.navigationTitle("Preferences")
                .sheet(isPresented: $moreChoices) { MoreMenuChoicesView() }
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
struct SavedChoiceCard: View {
    @EnvironmentObject var store: PlateStore
    let vote: Vote
    let menu: HallMenu
    @State private var loading = false
    @State private var failed = false
    @State private var attempt = 0
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HallCard(menu: menu, probability: vote.savedProbability, locked: true, chosen: false,
                     action: {}, savedDate: vote.date, allowVoting: false)
            if loading { ProgressView("Finding specialty image…").font(.caption) }
            if failed {
                Button("Retry specialty image") { attempt += 1 }.font(.caption)
            }
        }.task(id: "probability" + store.state.backendURL + vote.id + vote.traceID) {
            try? await store.loadSavedProbability(voteID: vote.id)
        }.task(id: store.state.backendURL + vote.id + String(attempt)) {
            guard menu.featuredSpecialty != nil, menu.storyPhotos?.isEmpty != false, vote.mode == "live" else { return }
            loading = true; failed = false
            do { try await store.loadSavedPhoto(voteID: vote.id) }
            catch { if !Task.isCancelled { failed = true } }
            loading = false
        }
    }
}
struct HistoryView: View {
    @EnvironmentObject var store: PlateStore
    @State private var exportURL: URL?
    var body: some View {
        NavigationStack {
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 20) {
                    if store.state.votes.isEmpty {
                        ContentUnavailableView("Your taste, over time", systemImage: "heart.text.clipboard", description: Text("Your daily menu choices will appear here."))
                    }
                    ForEach(store.state.votes.sorted { $0.date > $1.date }) { vote in
                        if let chosen = vote.menus.first(where: { $0.id == vote.hall }) {
                            SavedChoiceCard(vote: vote, menu: chosen)
                        } else {
                            VStack(alignment: .leading, spacing: 8) {
                                Text(hallName(vote.hall)).font(.headline)
                                Text("\(vote.date) · \(vote.meal.capitalized)").font(.caption).foregroundStyle(.secondary)
                                Text("Saved menu unavailable").font(.subheadline)
                            }.padding(20)
                        }
                    }
                    VStack(alignment: .leading, spacing: 10) {
                        Button("Prepare feedback export") { exportURL = store.export() }
                        if let exportURL { ShareLink("Share JSON export", item: exportURL) }
                        Text("The export contains your food preferences, choices, menu snapshots, and prediction traces. It contains no API credentials.")
                            .font(.footnote).foregroundStyle(.secondary)
                    }.padding(.top, 8)
                }.padding(20)
            }.background(Color.paper).navigationTitle("Your choices")
        }
    }
}
