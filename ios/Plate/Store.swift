import SwiftUI
import Security
import CryptoKit

enum UserCredential {
    static func readOrCreate(backend: String) throws -> String {
        let suffix = SHA256.hash(data: Data(backend.utf8)).map { String(format: "%02x", $0) }.joined()
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "com.johnnydoescoding.plate.user." + suffix]
        var lookup = query; lookup[kSecReturnData as String] = true
        var item: CFTypeRef?
        let status = SecItemCopyMatching(lookup as CFDictionary, &item)
        if status == errSecSuccess, let data = item as? Data, let token = String(data: data, encoding: .utf8) { return token }
        guard status == errSecItemNotFound else { throw PlateError.storage }
        let token = (UUID().uuidString + UUID().uuidString).replacingOccurrences(of: "-", with: "").lowercased()
        var insert = query; insert[kSecValueData as String] = Data(token.utf8)
        insert[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        guard SecItemAdd(insert as CFDictionary, nil) == errSecSuccess else { throw PlateError.storage }
        return token
    }
}

// Only the optional LAN access token is stored here; Cloudflare/Jev keys never enter the app.
enum AccessToken {
    static let service = "com.johnnydoescoding.plate.backend"
    static func read() -> String {
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service, kSecReturnData as String: true]
        var value: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &value) == errSecSuccess, let data = value as? Data else { return "" }
        return String(data: data, encoding: .utf8) ?? ""
    }
    static func save(_ value: String) throws {
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service]
        let data = Data(value.utf8)
        let status = SecItemUpdate(query as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        if status == errSecItemNotFound {
            var item = query; item[kSecValueData as String] = data
            item[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            guard SecItemAdd(item as CFDictionary, nil) == errSecSuccess else { throw PlateError.storage }
        } else if status != errSecSuccess { throw PlateError.storage }
    }
}
@MainActor final class PlateStore: ObservableObject {
    @Published var state = LocalState()
    @Published var meal = "lunch"
    @Published var menuDate = Date()
    var menuDay: String { CampusClock.day(menuDate) }
    @Published var recommendation: Recommendation?
    @Published var mealAvailability: MealAvailability?
    @Published var onboarding: TasteResult?
    @Published var comparison: HistoricalComparison?
    @Published var comparisonBusy = false
    @Published var comparisonMessage: String?
    @Published var busy = false
    @Published var onboardingBusy = false
    @Published var error: String?
    @Published var storageBlocked = false
    @Published var syncMessage = "Saved on this device; waiting to sync"
    private var syncTask: Task<Void, Error>?
    private var hydratedBackend: String?
    private var generation = UUID()
    let repository: LocalRepository
    let meals = ["breakfast", "brunch", "lunch", "dinner"]
    init() {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        repository = LocalRepository(url: dir.appendingPathComponent("Plate/state.json"))
        do { state = try repository.load() }
        catch { self.error = "Saved data could not be read. It has not been overwritten. Restore your local state.json before continuing."; storageBlocked = true }
    }
    var todayVote: Vote? { state.votes.first { $0.date == CampusClock.day() } }
    func commit(_ updated: LocalState) throws {
        guard !storageBlocked else { throw PlateError.storage }
        try repository.save(updated)
        state = updated
        scheduleSync()
    }
    private func scheduleSync() {
        Task { do { try await syncHistory() } catch {
            syncMessage = "Saved on this device. Backend sync needs a retry."
        } }
    }
    func syncHistory() async throws {
        if let task = syncTask {
            try await task.value
            if state.remoteSync?.backendURL == state.backendURL,
               try RemoteUserData(state).changes(since: state.remoteSync?.fingerprints ?? [:]).isEmpty { return }
            await Task.yield()
            try await syncHistory(); return
        }
        let task = Task { try await performSync() }
        syncTask = task
        do { try await task.value; syncTask = nil }
        catch { syncTask = nil; hydratedBackend = nil; throw error }
    }
    private func performSync() async throws {
        guard !storageBlocked else { throw PlateError.storage }
        let backend = state.backendURL
        syncMessage = "Syncing saved choices…"
        if hydratedBackend != backend {
            struct Response: Decodable { var exists: Bool; var data: RemoteUserData? }
            let remote: Response = try await post("/user/state", body: Data("{}".utf8), backend: backend)
            guard state.backendURL == backend else { throw CancellationError() }
            let acknowledged = state.remoteSync?.backendURL == backend ? state.remoteSync!.fingerprints : [:]
            var next = state
            if remote.exists {
                guard let payload = remote.data else { throw PlateError.invalidResponse }
                next = try payload.merging(into: state, acknowledged: acknowledged)
                next.remoteSync = RemoteSyncCursor(backendURL: backend, fingerprints: try payload.fingerprints())
            } else {
                next.remoteSync = RemoteSyncCursor(backendURL: backend, fingerprints: [:])
            }
            try repository.save(next); state = next; hydratedBackend = backend
        }
        while true {
            guard state.backendURL == backend else { throw CancellationError() }
            let snapshot = RemoteUserData(state)
            let changes = try snapshot.changes(since: state.remoteSync?.fingerprints ?? [:])
            if changes.isEmpty { syncMessage = "Choices synced to backend"; return }
            struct Ack: Decodable { var ok: Bool }
            let ack: Ack = try await post("/user/sync", body: JSONEncoder().encode(changes), backend: backend)
            guard ack.ok, state.backendURL == backend else { throw PlateError.invalidResponse }
            // A choice made during this await stays dirty and is sent on the next loop.
            var next = state
            next.remoteSync = RemoteSyncCursor(backendURL: backend, fingerprints: try snapshot.fingerprints())
            try repository.save(next); state = next
        }
    }
    func savePreferences(likes: String, dislikes: String) {
        func terms(_ text: String) -> [String] {
            Array(Set(text.split(separator: ",").map { $0.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() }.filter { !$0.isEmpty })).sorted()
        }
        var next = state
        next.profile.likes = terms(likes); next.profile.dislikes = terms(dislikes)
        next.profile.inferences = next.profile.inferences.filter { !next.profile.likes.contains($0.key) && !next.profile.dislikes.contains($0.key) }
        next.preferencesEntered = true
        do { try commit(next) } catch { self.error = error.localizedDescription }
    }
    func removeInference(_ key: String) {
        var next = state; next.profile.inferences.removeValue(forKey: key)
        do { try commit(next) } catch { self.error = error.localizedDescription }
    }
    func saveConnection(url: String, token: String) -> Bool {
        guard let parsed = URL(string: url.trimmingCharacters(in: .whitespacesAndNewlines)),
              ["http", "https"].contains(parsed.scheme ?? ""), parsed.host != nil,
              parsed.user == nil, parsed.password == nil, parsed.query == nil, parsed.fragment == nil else {
            error = "Enter a backend URL such as http://127.0.0.1:8765"; return false
        }
        do {
            try AccessToken.save(token)
            var next = state; next.backendURL = parsed.absoluteString.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            try commit(next); recommendation = nil; mealAvailability = nil; generation = UUID(); return true
        } catch { self.error = error.localizedDescription; return false }
    }
    func loadSavedProbability(voteID: String) async throws {
        guard let vote = state.votes.first(where: { $0.id == voteID }), vote.savedProbability == nil else { return }
        struct Request: Encodable { let traceID: String; let date: String; let meal: String; let hall: String }
        struct Response: Decodable { let probability: Double? }
        let response: Response = try await post("/saved-probability", body: JSONEncoder().encode(
            Request(traceID: vote.traceID, date: vote.date, meal: vote.meal, hall: vote.hall)))
        guard !Task.isCancelled, let value = response.probability, value.isFinite, (0...1).contains(value) else { return }
        var next = state
        guard let index = next.votes.firstIndex(where: { $0.id == voteID && $0.traceID == vote.traceID && $0.hall == vote.hall }) else { return }
        next.votes[index].savedProbability = value
        try commit(next)
    }
    func loadSavedPhoto(voteID: String) async throws {
        guard let vote = state.votes.first(where: { $0.id == voteID }), vote.mode == "live",
              let menu = vote.menus.first(where: { $0.id == vote.hall }),
              menu.featuredSpecialty != nil, menu.storyPhotos?.isEmpty != false else { return }
        struct Request: Encodable { let menu: HallMenu }
        struct Response: Decodable { let photos: [StoryPhoto] }
        let response: Response = try await post("/menu-photo", body: JSONEncoder().encode(Request(menu: menu)))
        guard !Task.isCancelled, !response.photos.isEmpty else { return }
        var next = state
        guard let voteIndex = next.votes.firstIndex(where: { $0.id == voteID }),
              next.votes[voteIndex].hall == vote.hall,
              let menuIndex = next.votes[voteIndex].menus.firstIndex(where: { $0 == menu }) else { return }
        next.votes[voteIndex].menus[menuIndex].storyPhotos = response.photos
        try commit(next)
    }
    private func post<T: Decodable>(_ route: String, body: Data, backend: String? = nil) async throws -> T {
        let base = backend ?? state.backendURL
        guard let url = URL(string: base + route) else { throw PlateError.invalidResponse }
        var request = URLRequest(url: url); request.httpMethod = "POST"; request.httpBody = body
        request.timeoutInterval = 65
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let token = AccessToken.read()
        if !token.isEmpty { request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        if route.hasPrefix("/user/") || route == "/recommend" {
            request.setValue(try UserCredential.readOrCreate(backend: base), forHTTPHeaderField: "X-Plate-User-Token")
        }
        let (data, response) = try await URLSession.shared.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            let detail = (try? JSONSerialization.jsonObject(with: data)) as? [String: String]
            throw PlateError.server(detail?["error"] ?? "Backend unavailable. Check the server and connection settings.")
        }
        return try JSONDecoder().decode(T.self, from: data)
    }
    func refresh() async {
        let id = UUID(); generation = id
        let selected = meal; let today = menuDay
        if mealAvailability?.date != today { mealAvailability = nil }
        async let availability: Void = refreshAvailability(date: today, generation: id)
        recommendation = nil; busy = true
        struct Request: Encodable { let date: String; let meal: String }
        do {
            try await syncHistory()
            guard generation == id, !Task.isCancelled else { throw CancellationError() }
            let request = Request(date: today, meal: selected)
            let response: Recommendation = try await post("/recommend", body: JSONEncoder().encode(request))
            try response.validate(date: today, meal: selected)
            guard generation == id, !Task.isCancelled, menuDay == today else { return }
            recommendation = response
        } catch {
            hydratedBackend = nil
            if generation == id && !Task.isCancelled { self.error = "Could not load this meal. " + error.localizedDescription }
        }
        if generation == id { busy = false }
        await availability
    }
    private func refreshAvailability(date: String, generation id: UUID) async {
        struct Request: Encodable { let date: String }
        do {
            let response: MealAvailability = try await post("/meal-availability", body: JSONEncoder().encode(Request(date: date)))
            try response.validate(date: date)
            guard generation == id, !Task.isCancelled, menuDay == date else { return }
            mealAvailability = response
        } catch {
            // A failed request is unknown availability, not proof that all halls have no menu.
            if generation == id { mealAvailability = nil }
        }
    }
    private var foodProfile: Profile {
        var profile = state.profile
        profile.ethnicity = nil
        return profile
    }
    func loadPair() async {
        if (state.tasteAnswers ?? []).count == 5 { await loadComparison(); return }
        guard !onboardingBusy else { return }
        onboardingBusy = true
        defer { onboardingBusy = false }
        // Restart a partially completed legacy adaptive flow in the new fixed order.
        let expected = ["spice", "seafood", "protein", "ethnicity", "preparation"]
        let existing = state.tasteAnswers ?? []
        if existing.count > 5 || existing.enumerated().contains(where: { index, answer in
            index >= expected.count || answer.questionID != expected[index] ||
            (answer.questionID == "protein" && !["meat", "plant", "either"].contains(answer.choice))
        }) {
            var reset = state; reset.tasteAnswers = []
            do { try commit(reset) } catch { self.error = error.localizedDescription; return }
        }
        struct Request: Encodable { let date: String; let profile: Profile; let answers: [TasteAnswer] }
        do {
            let response: TasteResult = try await post("/taste-onboarding", body: JSONEncoder().encode(Request(date: CampusClock.day(), profile: foodProfile, answers: state.tasteAnswers ?? [])))
            if let question = response.question {
                guard (question.id == "ethnicity" ? question.inputType == "text" && question.options.isEmpty : (1...3).contains(question.options.count)), Set(question.options.map(\.id)).count == question.options.count,
                      !(state.tasteAnswers ?? []).contains(where: { $0.questionID == question.id }) else { throw PlateError.invalidResponse }
            }
            var next = state; next.profile.tastePreferences = response.tastePreferences
            if response.done { next.onboarded = (next.practiceChoices ?? []).count >= 10 }
            try commit(next); onboarding = response
        } catch { self.error = "Onboarding could not load. Retry or skip it. " + error.localizedDescription }
    }
    func answer(_ choice: String) async {
        guard let question = onboarding?.question, !onboardingBusy,
              (state.tasteAnswers ?? []).count < 5,
              (question.id == "ethnicity" || question.options.contains(where: { $0.id == choice })),
              !(state.tasteAnswers ?? []).contains(where: { $0.questionID == question.id }) else { return }
        var next = state
        next.tasteAnswers = (next.tasteAnswers ?? []) + [TasteAnswer(questionID: question.id, choice: question.id == "ethnicity" ? "skip" : choice)]
        // Save the explicit answer immediately, even if the next network request fails.
        var tastes = next.profile.tastePreferences ?? [:]
        if question.id == "ethnicity" {
            let text = choice.trimmingCharacters(in: .whitespacesAndNewlines)
            next.profile.ethnicity = text.isEmpty ? nil : text
        } else { tastes[question.id] = choice }
        next.profile.tastePreferences = tastes
        do {
            if next.tasteAnswers?.count == 5 { next.onboarded = (next.practiceChoices ?? []).count >= 10 }
            try commit(next); onboarding = nil
            if !next.onboarded { await loadPair() }
        } catch { self.error = error.localizedDescription }
    }
    var onboardingComplete: Bool { state.onboardingComplete }
    func resumeOnboarding() {
        var next = state; next.onboarded = false
        do { try commit(next); onboarding = nil } catch { self.error = error.localizedDescription }
    }
    func loadComparison() async {
        guard !comparisonBusy else { return }
        comparisonBusy = true; comparisonMessage = nil
        defer { comparisonBusy = false }
        struct Request: Encodable { let answeredIDs: [String] }
        do {
            let response: HistoricalComparisonResult = try await post("/menu-comparison", body: JSONEncoder().encode(
                Request(answeredIDs: (state.practiceChoices ?? []).map(\.id))))
            guard !Task.isCancelled else { return }
            if let item = response.comparison {
                guard item.menus.count == 3, Set(item.menus.map(\.id)).count == 3,
                      item.menus.allSatisfy({ $0.date == item.date && $0.meal == item.meal && $0.available }),
                      !(state.practiceChoices ?? []).contains(where: { $0.id == item.id }) else { throw PlateError.invalidResponse }
            }
            comparison = response.comparison
            if comparison == nil { comparisonMessage = "You've compared all available menus. Come back when more are added." }
        } catch {
            comparison = nil
            comparisonMessage = "Could not load past menus. You can retry or return later."
        }
    }
    func chooseComparison(_ hall: String) async {
        guard !comparisonBusy, let item = comparison,
              (hall == "none" || item.menus.contains(where: { $0.id == hall })),
              !(state.practiceChoices ?? []).contains(where: { $0.id == item.id }) else { return }
        do {
            let next = try state.recordingComparison(item, hall: hall)
            // Save before advancing, so skipping, quitting or a failed request never loses an answer.
            try commit(next); comparison = nil
            await loadComparison()
        } catch { self.error = error.localizedDescription }
    }
    func restartTasteQuestions() {
        var next = state; next.tasteAnswers = []; next.onboarded = false
        do { try commit(next); onboarding = nil } catch { self.error = error.localizedDescription }
    }
    func finishOnboarding() {
        var next = state; next.onboarded = true
        do { try commit(next) } catch { self.error = error.localizedDescription }
    }
    func vote(_ hall: String, predictionSeen: Bool = false) {
        guard let snapshot = recommendation, snapshot.meal == meal, snapshot.date == menuDay,
              menuDay == CampusClock.day(), !busy else { return }
        do {
            state = try repository.voting(state, snapshot: snapshot, hall: hall, today: CampusClock.day(), predictionSeen: predictionSeen)
            scheduleSync()
        }
        catch { self.error = error.localizedDescription }
    }
    func export() -> URL? {
        let target = FileManager.default.temporaryDirectory.appendingPathComponent("plate-feedback.json")
        do {
            let encoder = JSONEncoder(); encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            try encoder.encode(state).write(to: target, options: .atomic); return target
        } catch { self.error = error.localizedDescription; return nil }
    }
}
