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
        let repeated = try repo.voting(restored, snapshot: result, hall: "evk", today: date)
        precondition(repeated.votes.count == 1 && repeated.votes[0].id == restored.votes[0].id)
        var other = menu; other.id = "parkside"; other.name = "Parkside"
        result.menus.append(other); result.probabilities = ["evk": 0.4, "parkside": 0.6]
        result.traceID = "updated-trace"
        var editedProfile = repeated; editedProfile.profile.likes = ["pasta"]
        let changed = try repo.voting(editedProfile, snapshot: result, hall: "parkside", today: date, predictionSeen: true)
        precondition(changed.votes.count == 1 && changed.votes[0].hall == "parkside")
        precondition(changed.votes[0].menus == result.menus && changed.votes[0].probabilities == result.probabilities)
        precondition(changed.votes[0].profile?.likes == ["pasta"] && changed.votes[0].traceID == "updated-trace" && changed.votes[0].predictionSeen == true)
        let savedChange = try repo.load()
        precondition(savedChange.votes[0].hall == "parkside")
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
        print("PASS: persistence, full snapshot, same-day replacement, updated snapshot, meal-switch replacement, next-day history, stale snapshot, response validation, campus midnight")
    }
}
