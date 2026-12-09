import Foundation

@main struct RemoteSyncTests {
    static func main() throws {
        var local = LocalState()
        local.profile.ethnicity = "local only"
        local.profile.likes = ["chicken"]
        let date = "2026-12-05"
        let menu = HallMenu(id: "evk", name: "EVK", date: date, meal: "lunch", status: "available", message: "", stations: [])
        let vote = Vote(id: "first", date: date, meal: "lunch", hall: "evk", menus: [menu], traceID: "trace", mode: "demo")
        local.votes = [vote]
        let snapshot = RemoteUserData(local)
        precondition(snapshot.profile.ethnicity == nil)
        let initial = try snapshot.changes(since: [:])
        precondition(initial.votes.count == 1 && initial.profile != nil)
        let acknowledged = try snapshot.fingerprints()
        let clean = try snapshot.changes(since: acknowledged); precondition(clean.isEmpty)
        // A failed upload leaves no acknowledgement: all pending data is retried.
        let retry = try snapshot.changes(since: [:]); precondition(retry.votes.count == 1)
        local.votes[0].hall = "parkside"
        let pending = RemoteUserData(local)
        let delta = try pending.changes(since: acknowledged)
        precondition(delta.votes.count == 1 && delta.profile == nil && delta.progress == nil)
        // A response for an older snapshot must not erase an edit made in flight.
        let merged = try snapshot.merging(into: local, acknowledged: acknowledged)
        precondition(merged.votes.count == 1 && merged.votes[0].hall == "parkside")
        precondition(merged.profile.ethnicity == "local only")
        let restored = try snapshot.merging(into: LocalState(), acknowledged: [:])
        precondition(restored.votes.count == 1 && restored.profile.likes == ["chicken"])
        let recovered = try RemoteUserData(restored).changes(since: acknowledged); precondition(recovered.isEmpty)
        // Old state files remain decodable without sync metadata.
        let encoded = try JSONEncoder().encode(LocalState())
        let decoded = try JSONDecoder().decode(LocalState.self, from: encoded); precondition(decoded.remoteSync == nil)
        print("Remote sync checks passed: migration, delta, retry, in-flight edit, restore, privacy")
    }
}
