import Foundation

@main struct StateTests {
    static func main() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let repo = LocalRepository(url: directory.appendingPathComponent("state.json"))
        let date = "2026-12-05"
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
        precondition(restored.votes[0].profile?.likes == ["chicken"] && restored.votes[0].predictionSeen == false)
        do { _ = try repo.voting(restored, snapshot: result, hall: "evk", today: date); fatalError("Duplicate vote accepted") } catch PlateError.duplicateVote {}
        result.meal = "dinner"; result.menus[0].meal = "dinner"
        do { _ = try repo.voting(restored, snapshot: result, hall: "evk", today: date); fatalError("Meal switch unlocked vote") } catch PlateError.duplicateVote {}
        do { try result.validate(date: date, meal: "lunch"); fatalError("Wrong meal accepted") } catch PlateError.invalidResponse {}
        result.date = "2026-12-06"; result.menus[0].date = "2026-12-06"
        let tomorrow = try repo.voting(restored, snapshot: result, hall: "evk", today: "2026-12-06")
        precondition(tomorrow.votes.count == 2)
        do { _ = try repo.voting(restored, snapshot: result, hall: "evk", today: "2026-12-07"); fatalError("Stale vote accepted") } catch PlateError.staleVote {}
        result.probabilities = ["evk": -1]
        do { try result.validate(date: "2026-12-06", meal: "dinner"); fatalError("Invalid probability accepted") } catch PlateError.invalidResponse {}
        let beforeMidnight = ISO8601DateFormatter().date(from: "2026-12-06T07:59:59Z")!
        let afterMidnight = ISO8601DateFormatter().date(from: "2026-12-06T08:00:00Z")!
        precondition(CampusClock.day(beforeMidnight) == "2026-12-05")
        precondition(CampusClock.day(afterMidnight) == "2026-12-06")
        print("PASS: persistence, full snapshot, duplicate vote, meal-switch lock, next-day unlock, stale snapshot, response validation, campus midnight")
    }
}
