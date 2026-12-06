import SwiftUI
import Security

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
    @Published var recommendation: Recommendation?
    @Published var onboarding: OnboardingResult?
    @Published var busy = false
    @Published var onboardingBusy = false
    @Published var error: String?
    @Published var storageBlocked = false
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
            try commit(next); recommendation = nil; generation = UUID(); return true
        } catch { self.error = error.localizedDescription; return false }
    }
    private func post<T: Decodable>(_ route: String, body: Data) async throws -> T {
        guard let url = URL(string: state.backendURL + route) else { throw PlateError.invalidResponse }
        var request = URLRequest(url: url); request.httpMethod = "POST"; request.httpBody = body
        request.timeoutInterval = 65
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let token = AccessToken.read()
        if !token.isEmpty { request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        let (data, response) = try await URLSession.shared.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            let detail = (try? JSONSerialization.jsonObject(with: data)) as? [String: String]
            throw PlateError.server(detail?["error"] ?? "Backend unavailable. Check the server and connection settings.")
        }
        return try JSONDecoder().decode(T.self, from: data)
    }
    func refresh() async {
        let id = UUID(); generation = id
        let selected = meal; let today = CampusClock.day()
        recommendation = nil; busy = true
        struct Request: Encodable { let date: String; let meal: String; let profile: Profile; let history: [Vote] }
        do {
            let request = Request(date: today, meal: selected, profile: state.profile, history: Array(state.votes.suffix(5)))
            let response: Recommendation = try await post("/recommend", body: JSONEncoder().encode(request))
            try response.validate(date: today, meal: selected)
            guard generation == id, !Task.isCancelled, CampusClock.day() == today else { return }
            recommendation = response
        } catch {
            if generation == id && !Task.isCancelled { self.error = "Could not load this meal. " + error.localizedDescription }
        }
        if generation == id { busy = false }
    }
    func loadPair() async {
        guard !onboardingBusy else { return }
        onboardingBusy = true
        defer { onboardingBusy = false }
        struct Request: Encodable { let profile: Profile; let answers: [ComparisonAnswer] }
        do {
            let response: OnboardingResult = try await post("/onboarding", body: JSONEncoder().encode(Request(profile: state.profile, answers: state.answers)))
            var next = state; next.profile.inferences = response.inferences
            if response.done { next.onboarded = true }
            try commit(next); onboarding = response
        } catch { self.error = "Onboarding could not load. Retry or skip it. " + error.localizedDescription }
    }
    func answer(_ choice: String) async {
        guard let pair = onboarding?.pair, !onboardingBusy, state.answers.count < 3,
              !state.answers.contains(where: { $0.pairID == pair.id }) else { return }
        var next = state; next.answers.append(ComparisonAnswer(pairID: pair.id, choice: choice))
        do { try commit(next); onboarding = nil; await loadPair() }
        catch { self.error = error.localizedDescription }
    }
    func finishOnboarding() {
        var next = state; next.onboarded = true
        do { try commit(next) } catch { self.error = error.localizedDescription }
    }
    func vote(_ hall: String, predictionSeen: Bool = false) {
        guard let snapshot = recommendation, snapshot.meal == meal, !busy else { return }
        do { state = try repository.voting(state, snapshot: snapshot, hall: hall, today: CampusClock.day(), predictionSeen: predictionSeen) }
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
