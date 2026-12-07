import Foundation

@main struct StateTests {
    static func main() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let repo = LocalRepository(url: directory.appendingPathComponent("state.json"))
        let date = "2026-12-05"
        var availability = MealAvailability(date: date, meals: ["breakfast": "missing", "brunch": "unknown", "lunch": "available", "dinner": "available"])
        try availability.validate(date: date)
        let fourPM = ISO8601DateFormatter().date(from: "2026-12-06T00:00:00Z")!
        availability.endsAt = ["lunch": fourPM.timeIntervalSince1970]
        precondition(availability.status(for: "lunch", at: fourPM.addingTimeInterval(-1)) == "available")
        precondition(availability.status(for: "lunch", at: fourPM) == "expired")
        precondition(availability.status(for: "dinner", at: fourPM.addingTimeInterval(3600)) == "available")
        precondition(availability.status(for: "dinner", at: fourPM.addingTimeInterval(86400)) == "expired")
        precondition(availability.status(for: "dinner", at: fourPM.addingTimeInterval(-86400)) == "available")
        precondition(CampusClock.time(fourPM) == "4:00 PM")
        precondition(CampusClock.weekday(fourPM) == "Saturday")
        var hours = DiningHours(date: date, halls: ["evk": [.init(start: fourPM.timeIntervalSince1970, end: fourPM.addingTimeInterval(3600).timeIntervalSince1970)], "parkside": [], "university-village": []])
        precondition(hours.isOpen(at: fourPM.addingTimeInterval(-1)) == false)
        precondition(hours.isOpen(at: fourPM) == true)
        precondition(hours.isOpen(at: fourPM.addingTimeInterval(3600)) == false)
        hours.halls.removeValue(forKey: "parkside")
        precondition(hours.isOpen(at: fourPM.addingTimeInterval(3600)) == nil)
        precondition(hours.isOpen(at: fourPM) == true)
        precondition(hours.isOpen(at: fourPM.addingTimeInterval(86400)) == nil)
        do { try availability.validate(date: "2026-12-06"); fatalError("Stale meal availability accepted") } catch PlateError.invalidResponse {}
        availability.meals.removeValue(forKey: "dinner")
        do { try availability.validate(date: date); fatalError("Incomplete meal availability accepted") } catch PlateError.invalidResponse {}
        let item = MenuItem(name: "Grilled chicken", labels: [])
        let menu = HallMenu(id: "evk", name: "EVK", date: date, meal: "lunch", status: "available", message: "", stations: [Station(name: "Hot line", items: [item])])
        precondition(menu.featuredSpecialty == nil)
        var featured = menu
        featured.stations = [Station(name: "Fresh from the Farm", items: [MenuItem(name: "SALAD AND DELI BAR", labels: [])]),
                             Station(name: "Grill", items: [MenuItem(name: "BURGER BAR", labels: [])]),
                             Station(name: "Hot Line", items: [MenuItem(name: "WET BURRITO BAR", labels: [])])]
        precondition(featured.featuredSpecialty == "Wet Burrito Bar")
        featured.stations = [Station(name: "Hot Line", items: [MenuItem(name: "Louisiana Bowl Bar", labels: [])])]
        precondition(featured.featuredSpecialty == "Louisiana Bowl Bar")
        featured.stations[0].items = [MenuItem(name: "NACHO BAR (Available at 2pm)", labels: [])]
        precondition(featured.featuredSpecialty == "NACHO BAR (Available at 2pm)")
        featured.stations[0].items = [MenuItem(name: "Barley Soup", labels: []), MenuItem(name: "Burrito Bar Beef Carne Asada", labels: []), MenuItem(name: "SALAD BAR", labels: [])]
        precondition(featured.featuredSpecialty == nil)
        var result = Recommendation(date: date, meal: "lunch", mode: "live", menus: [menu], partial: true, probabilities: ["evk": 1], predictionStatus: "ready", message: "", traceID: "test", provider: "cloudflare")
        try result.validate(date: date, meal: "lunch")
        var state = LocalState(); state.profile.likes = ["chicken"]
        state = try repo.voting(state, snapshot: result, hall: "evk", today: date)
        let restored = try repo.load()
        precondition(restored.votes.count == 1 && restored.profile.likes == ["chicken"])
        precondition(restored.votes[0].menus == [menu])
        precondition(restored.votes[0].predictionSeen == false)
        var legacy = try JSONSerialization.jsonObject(with: Data(contentsOf: repo.url)) as! [String: Any]
        var legacyVotes = legacy["votes"] as! [[String: Any]]
        legacyVotes[0]["probabilities"] = ["evk": 1.0]
        legacyVotes[0]["profile"] = ["likes": ["old preference"]]
        legacy["votes"] = legacyVotes
        try JSONSerialization.data(withJSONObject: legacy).write(to: repo.url)
        let migrated = try repo.load()
        precondition(migrated.profile.likes == ["chicken"] && migrated.votes.count == 1)
        let cleaned = try JSONSerialization.jsonObject(with: Data(contentsOf: repo.url)) as! [String: Any]
        let cleanVotes = cleaned["votes"] as! [[String: Any]]
        precondition(cleanVotes[0]["probabilities"] == nil && cleanVotes[0]["profile"] == nil)
        precondition(migrated.votes[0].menus == restored.votes[0].menus)
        let repeated = try repo.voting(restored, snapshot: result, hall: "evk", today: date)
        precondition(repeated.votes.count == 1 && repeated.votes[0].id == restored.votes[0].id)
        var other = menu; other.id = "parkside"; other.name = "Parkside"
        result.menus.append(other); result.probabilities = ["evk": 0.4, "parkside": 0.6]
        result.traceID = "updated-trace"
        var editedProfile = repeated; editedProfile.profile.likes = ["pasta"]
        let changed = try repo.voting(editedProfile, snapshot: result, hall: "parkside", today: date, predictionSeen: true)
        precondition(changed.votes.count == 1 && changed.votes[0].hall == "parkside")
        precondition(changed.votes[0].menus == result.menus && changed.profile.likes == ["pasta"])
        precondition(changed.votes[0].traceID == "updated-trace" && changed.votes[0].predictionSeen == true)
        let encodedChoice = try JSONSerialization.jsonObject(with: JSONEncoder().encode(changed.votes[0])) as! [String: Any]
        precondition(encodedChoice["probabilities"] == nil && encodedChoice["profile"] == nil)
        precondition(changed.votes[0].savedProbability == result.probabilities["parkside"])
        let savedChange = try repo.load()
        precondition(savedChange.votes[0].hall == "parkside")
        precondition(savedChange.votes[0].savedProbability == result.probabilities["parkside"])
        result.meal = "dinner"; for index in result.menus.indices { result.menus[index].meal = "dinner" }
        let dinner = try repo.voting(changed, snapshot: result, hall: "evk", today: date)
        precondition(dinner.votes.count == 1 && dinner.votes[0].meal == "dinner" && dinner.votes[0].hall == "evk")
        do { try result.validate(date: date, meal: "lunch"); fatalError("Wrong meal accepted") } catch PlateError.invalidResponse {}
        result.date = "2026-12-06"; for index in result.menus.indices { result.menus[index].date = "2026-12-06" }
        let tomorrow = try repo.voting(dinner, snapshot: result, hall: "evk", today: "2026-12-06")
        precondition(tomorrow.votes.count == 2)
        do { _ = try repo.voting(restored, snapshot: result, hall: "evk", today: "2026-12-07"); fatalError("Stale vote accepted") } catch PlateError.staleVote {}
        result.probabilities = ["evk": -1]
        do { try result.validate(date: "2026-12-06", meal: "dinner"); fatalError("Invalid probability accepted") } catch PlateError.invalidResponse {}
        let beforeMidnight = ISO8601DateFormatter().date(from: "2026-12-06T07:59:59Z")!
        let afterMidnight = ISO8601DateFormatter().date(from: "2026-12-06T08:00:00Z")!
        precondition(CampusClock.day(beforeMidnight) == "2026-12-05")
        precondition(CampusClock.day(afterMidnight) == "2026-12-06")
        var training = LocalState()
        training.tasteAnswers = ["spice", "seafood", "protein", "ethnicity", "preparation"].map { TasteAnswer(questionID: $0, choice: "skip") }
        var trainingMenus = result.menus
        for index in trainingMenus.indices { trainingMenus[index].date = "2026-11-01"; trainingMenus[index].meal = "dinner" }
        // Use three valid, distinct halls for each historical comparison.
        if trainingMenus.count < 3 {
            var third = trainingMenus[0]; third.id = "university-village"; trainingMenus.append(third)
        }
        for index in 0..<10 {
            let comparison = HistoricalComparison(id: "comparison-\(index)", date: "2026-11-01", meal: "dinner", menus: trainingMenus)
            training = try training.recordingComparison(comparison, hall: trainingMenus[0].id)
            if index == 3 {
                training.onboarded = true // Skip does not discard progress.
                try repo.save(training)
                training = try repo.load()
                precondition(training.practiceChoices?.count == 4 && !training.onboardingComplete)
                training.onboarded = false // Resume.
            }
        }
        precondition(training.onboardingComplete && training.onboarded && training.votes.isEmpty)
        precondition(training.practiceChoices?.count == 10)
        let repeatedComparison = HistoricalComparison(id: "comparison-0", date: "2026-11-01", meal: "dinner", menus: trainingMenus)
        do { _ = try training.recordingComparison(repeatedComparison, hall: trainingMenus[0].id); fatalError("Repeated comparison accepted") } catch PlateError.invalidResponse {}
        let extra = HistoricalComparison(id: "comparison-10", date: "2026-11-01", meal: "dinner", menus: trainingMenus)
        training = try training.recordingComparison(extra, hall: trainingMenus[0].id)
        precondition(training.practiceChoices?.count == 11)
        let neitherItem = HistoricalComparison(id: "comparison-neither", date: "2026-11-01", meal: "dinner", menus: trainingMenus)
        training = try training.recordingComparison(neitherItem, hall: "none")
        try repo.save(training)
        let neitherRestored = try repo.load()
        precondition(neitherRestored.practiceChoices?.last?.hall == "none")
        precondition(neitherRestored.practiceChoices?.last?.menus == trainingMenus)
        precondition(neitherRestored.practiceChoices?.count == 12)
        print("PASS: persistence, full snapshot, same-day replacement, updated snapshot, meal-switch replacement, next-day history, stale snapshot, response validation, campus midnight")
    }
}
