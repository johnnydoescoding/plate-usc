import Foundation
import CryptoKit

struct Profile: Codable {
    var likes: [String] = []
    var dislikes: [String] = []
    var inferences: [String: String] = [:]
    var tastePreferences: [String: String]? = nil
    var ethnicity: String? = nil
}
struct MenuItem: Codable, Hashable { var name: String; var labels: [String] }
struct Station: Codable, Hashable { var name: String; var items: [MenuItem] }
struct StoryPhoto: Codable, Hashable, Identifiable {
    var storyID: String; var image: String; var specialty: String; var label: String
    var servedDate: String?; var sourceURL: String?
    var kind: String? = nil
    var id: String { storyID }
}
struct HallMenu: Codable, Identifiable, Hashable {
    var id: String; var name: String; var date: String; var meal: String
    var status: String; var message: String; var stations: [Station]
    var storyPhotos: [StoryPhoto]? = nil
    var available: Bool { status == "available" && stations.contains { !$0.items.isEmpty } }
    var items: [MenuItem] { stations.flatMap(\.items) }
    var featuredSpecialty: String? {
        // USC lists themed bars as menu headings. Prefer the main serving stations.
        let priority = ["hot line", "bistro", "grill"]
        let ordered = stations.enumerated().sorted {
            let left = priority.firstIndex(of: $0.element.name.lowercased()) ?? priority.count
            let right = priority.firstIndex(of: $1.element.name.lowercased()) ?? priority.count
            return left == right ? $0.offset < $1.offset : left < right
        }
        for entry in ordered {
            for item in entry.element.items {
                let name = item.name.trimmingCharacters(in: .whitespacesAndNewlines)
                let lower = name.lowercased()
                // Everyday salad/deli/waffle bars aren't the featured specialty.
                guard !["salad", "deli", "waffle"].contains(where: { lower.contains($0) }),
                      lower.range(of: #"\bbar\s*(\([^)]*\)|available\b.*)?$"#, options: .regularExpression) != nil else { continue }
                return name == name.uppercased() ? name.capitalized : name
            }
        }
        return nil
    }
}
struct DiningHours: Decodable {
    struct Interval: Decodable { var start: Double; var end: Double }
    var date: String
    var halls: [String: [Interval]]
    func isOpen(at now: Date) -> Bool? {
        guard date == CampusClock.day(now) else { return nil }
        let time = now.timeIntervalSince1970
        if halls.values.joined().contains(where: { $0.start <= time && time < $0.end }) { return true }
        return Set(halls.keys) == Set(["evk", "parkside", "university-village"]) ? false : nil
    }
    var isValid: Bool {
        Set(halls.keys).isSubset(of: Set(["evk", "parkside", "university-village"])) &&
        halls.values.joined().allSatisfy { $0.start.isFinite && $0.end.isFinite && $0.start < $0.end }
    }
}
struct MealAvailability: Decodable {
    var date: String
    var meals: [String: String]
    var endsAt: [String: Double]? = nil
    var currentHours: DiningHours? = nil
    func status(for meal: String, at now: Date) -> String {
        if date < CampusClock.day(now) { return "expired" }
        let status = meals[meal] ?? "unknown"
        if status == "available", let end = endsAt?[meal], now.timeIntervalSince1970 >= end { return "expired" }
        return status
    }
    func validate(date expected: String) throws {
        guard date == expected, Set(meals.keys) == Set(["breakfast", "brunch", "lunch", "dinner"]),
              meals.values.allSatisfy({ ["available", "missing", "unknown"].contains($0) }),
              (endsAt ?? [:]).allSatisfy({ meals[$0.key] != nil && $0.value.isFinite }),
              currentHours?.isValid != false else { throw PlateError.invalidResponse }
    }
}
struct Recommendation: Codable {
    var date: String; var meal: String; var mode: String; var menus: [HallMenu]
    var partial: Bool; var probabilities: [String: Double]; var predictionStatus: String
    var message: String; var traceID: String; var provider: String?
    func validate(date expectedDate: String, meal expectedMeal: String) throws {
        guard date == expectedDate, meal == expectedMeal,
              Set(menus.map(\.id)).count == menus.count,
              menus.allSatisfy({ $0.date == date && $0.meal == meal }) else { throw PlateError.invalidResponse }
        if predictionStatus == "ready" {
            let ids = Set(menus.filter(\.available).map(\.id))
            guard !ids.isEmpty, Set(probabilities.keys) == ids,
                  probabilities.values.allSatisfy({ $0.isFinite && (0...1).contains($0) }),
                  abs(probabilities.values.reduce(0, +) - 1) <= 0.001 else { throw PlateError.invalidResponse }
        }
    }
}
struct Pair: Codable, Identifiable { var id: String; var focus: String; var left: String; var right: String }
struct ComparisonAnswer: Codable { var pairID: String; var choice: String }
struct OnboardingResult: Codable {
    var pair: Pair?; var inferences: [String: String]; var done: Bool; var mode: String; var traceID: String
}
struct TasteOption: Codable, Identifiable { var id: String; var label: String }
struct TasteQuestion: Codable, Identifiable { var id: String; var title: String; var options: [TasteOption]; var inputType: String? = nil }
struct TasteAnswer: Codable { var questionID: String; var choice: String }
struct TasteResult: Codable {
    var question: TasteQuestion?; var tastePreferences: [String: String]; var done: Bool
    var mode: String; var selectionSource: String; var historyStatus: String; var traceID: String
}
struct Vote: Codable, Identifiable {
    var id: String; var date: String; var meal: String; var hall: String; var menus: [HallMenu]
    var traceID: String; var mode: String
    var predictionSeen: Bool? = nil
    var savedProbability: Double? = nil
    var source: String? = nil
}
struct HistoricalComparison: Codable, Identifiable {
    var id: String; var date: String; var meal: String; var menus: [HallMenu]
}
struct HistoricalComparisonResult: Decodable {
    var comparison: HistoricalComparison?; var availableCount: Int; var target: Int
}
struct LocalState: Codable {
    var remoteSync: RemoteSyncCursor? = nil
    var profile = Profile()
    var votes: [Vote] = []
    var answers: [ComparisonAnswer] = []
    var tasteAnswers: [TasteAnswer]? = nil
    var practiceChoices: [Vote]? = nil
    var onboarded = false
    var preferencesEntered = false
    var backendURL = "http://127.0.0.1:8765"
    var onboardingComplete: Bool { (tasteAnswers ?? []).count == 5 && (practiceChoices ?? []).count >= 10 }
    func recordingComparison(_ item: HistoricalComparison, hall: String) throws -> LocalState {
        guard item.menus.count == 3, Set(item.menus.map(\.id)).count == 3,
              item.menus.allSatisfy({ $0.date == item.date && $0.meal == item.meal && $0.available }),
              (hall == "none" || item.menus.contains(where: { $0.id == hall })),
              !(practiceChoices ?? []).contains(where: { $0.id == item.id }) else { throw PlateError.invalidResponse }
        var next = self
        next.practiceChoices = (practiceChoices ?? []) + [Vote(id: item.id, date: item.date,
            meal: item.meal, hall: hall, menus: item.menus, traceID: item.id, mode: "live",
            predictionSeen: false, source: "historical-comparison")]
        if next.onboardingComplete { next.onboarded = true }
        return next
    }
}
struct RemoteSyncCursor: Codable {
    var backendURL: String
    var fingerprints: [String: String]
}
struct RemoteProgress: Codable {
    var tasteAnswers: [TasteAnswer]
    var onboarded: Bool
    var preferencesEntered: Bool
}
struct RemoteChanges: Encodable {
    var profile: Profile?
    var progress: RemoteProgress?
    var votes: [Vote]
    var practiceChoices: [Vote]
    var isEmpty: Bool { profile == nil && progress == nil && votes.isEmpty && practiceChoices.isEmpty }
}
struct RemoteUserData: Codable {
    var profile: Profile
    var progress: RemoteProgress
    var votes: [Vote]
    var practiceChoices: [Vote]
    init(_ state: LocalState) {
        profile = state.profile; profile.ethnicity = nil
        progress = RemoteProgress(tasteAnswers: state.tasteAnswers ?? [], onboarded: state.onboarded, preferencesEntered: state.preferencesEntered)
        progress.tasteAnswers = progress.tasteAnswers.map { .init(questionID: $0.questionID, choice: $0.questionID == "ethnicity" ? "skip" : $0.choice) }
        votes = state.votes.map { var v = $0; v.source = "daily-choice"; return v }
        practiceChoices = (state.practiceChoices ?? []).map { var v = $0; v.source = "historical-comparison"; return v }
    }
    static func fingerprint<T: Encodable>(_ value: T) throws -> String {
        let encoder = JSONEncoder(); encoder.outputFormatting = [.sortedKeys]
        return SHA256.hash(data: try encoder.encode(value)).map { String(format: "%02x", $0) }.joined()
    }
    func fingerprints() throws -> [String: String] {
        var result = ["profile": try Self.fingerprint(profile), "progress": try Self.fingerprint(progress)]
        for v in votes { result["daily:" + v.date] = try Self.fingerprint(v) }
        for v in practiceChoices { result["practice:" + v.id] = try Self.fingerprint(v) }
        return result
    }
    func changes(since acknowledged: [String: String]) throws -> RemoteChanges {
        let hashes = try fingerprints()
        return RemoteChanges(profile: hashes["profile"] == acknowledged["profile"] ? nil : profile,
            progress: hashes["progress"] == acknowledged["progress"] ? nil : progress,
            votes: votes.filter { hashes["daily:" + $0.date] != acknowledged["daily:" + $0.date] },
            practiceChoices: practiceChoices.filter { hashes["practice:" + $0.id] != acknowledged["practice:" + $0.id] })
    }
    // Remote copies fill the cache; unsynced local changes win on this installation.
    func merging(into local: LocalState, acknowledged: [String: String]) throws -> LocalState {
        var merged = local
        let current = RemoteUserData(local), hashes = try current.fingerprints()
        let fresh = local.votes.isEmpty && (local.practiceChoices ?? []).isEmpty && (local.tasteAnswers ?? []).isEmpty && !local.preferencesEntered
        if fresh || hashes["profile"] == acknowledged["profile"] {
            merged.profile = profile; merged.profile.ethnicity = local.profile.ethnicity
        }
        if fresh || hashes["progress"] == acknowledged["progress"] {
            merged.tasteAnswers = progress.tasteAnswers; merged.onboarded = progress.onboarded
            merged.preferencesEntered = progress.preferencesEntered
        }
        func combine(_ remote: [Vote], _ cached: [Vote], prefix: String, key: (Vote) -> String) -> [Vote] {
            var result = remote
            for vote in cached {
                let k = key(vote)
                if hashes[prefix + k] != acknowledged[prefix + k] || !result.contains(where: { key($0) == k }) {
                    if let i = result.firstIndex(where: { key($0) == k }) { result[i] = vote }
                    else { result.append(vote) }
                }
            }
            return result
        }
        merged.votes = combine(votes, current.votes, prefix: "daily:", key: { $0.date })
        merged.practiceChoices = combine(practiceChoices, current.practiceChoices, prefix: "practice:", key: { $0.id })
        return merged
    }
}
enum PlateError: LocalizedError {
    case invalidResponse, staleVote, storage, server(String)
    var errorDescription: String? {
        switch self {
        case .invalidResponse: return "The backend returned an invalid or mismatched response. Please retry."
        case .staleVote: return "This menu is no longer current. Refresh before voting."
        case .storage: return "Your local data could not be saved. Your previous data has been preserved."
        case .server(let text): return text
        }
    }
}
enum CampusClock {
    static func weekday(_ date: Date) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(identifier: "America/Los_Angeles")
        formatter.dateFormat = "EEEE"
        return formatter.string(from: date)
    }
    static func time(_ date: Date) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(identifier: "America/Los_Angeles")
        formatter.dateFormat = "h:mm a"
        return formatter.string(from: date)
    }
    static func day(_ date: Date = Date()) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(identifier: "America/Los_Angeles")
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.string(from: date)
    }
}
struct LocalRepository {
    let url: URL
    func load() throws -> LocalState {
        guard FileManager.default.fileExists(atPath: url.path) else { return LocalState() }
        let data = try Data(contentsOf: url)
        let state = try JSONDecoder().decode(LocalState.self, from: data)
        // Remove legacy per-choice snapshots from disk, not only from future exports.
        let raw = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        let votes = raw?["votes"] as? [[String: Any]] ?? []
        if votes.contains(where: { $0["probabilities"] != nil || $0["profile"] != nil }) {
            try save(state)
        }
        return state
    }
    func save(_ state: LocalState) throws {
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        let encoder = JSONEncoder(); encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try encoder.encode(state).write(to: url, options: .atomic)
    }
    func voting(_ state: LocalState, snapshot: Recommendation, hall: String, today: String, predictionSeen: Bool = false) throws -> LocalState {
        guard snapshot.date == today, snapshot.menus.contains(where: { $0.id == hall && $0.available }) else { throw PlateError.staleVote }
        try snapshot.validate(date: today, meal: snapshot.meal)
        var next = state
        let voteID = state.votes.first(where: { $0.date == today })?.id ?? UUID().uuidString
        next.votes.removeAll { $0.date == today }
        next.votes.append(Vote(id: voteID, date: today, meal: snapshot.meal, hall: hall,
                               menus: snapshot.menus,
                               traceID: snapshot.traceID, mode: snapshot.mode, predictionSeen: predictionSeen,
                               savedProbability: snapshot.predictionStatus == "ready" ? snapshot.probabilities[hall] : nil))
        try save(next)
        return next
    }
}

func tasteSummary(_ key: String, _ value: String) -> String {
    let labels = [
        "spice": ["mild":"Mild spice", "medium":"A little heat", "hot":"Lots of heat"],
        "cuisine": ["asian":"Asian dishes", "mexican":"Mexican dishes", "either":"Asian or Mexican dishes"],
        "protein": ["meat":"Meat", "chicken":"Chicken", "plant":"Plant-based", "either":"Meat or plant-based"],
        "preparation": ["crispy":"Crispy and fried", "grilled":"Grilled or roasted", "either":"Any cooking style"],
        "sauce": ["tomato":"Tomato sauce", "creamy":"Creamy sauce", "either":"Tomato or creamy sauce"],
        "seafood": ["yes":"Love seafood", "sometimes":"Seafood sometimes", "no":"Prefer no seafood"],
        "style": ["comfort":"Comfort food", "fresh":"Bowls and salads", "either":"Comfort food or fresh bowls"]
    ]
    return labels[key]?[value] ?? value
}
