import Foundation
import Glibc
import GeneratedTeaQL
import TeaQLCore
import TeaQLSQLite

struct CaseFailure: Error, CustomStringConvertible {
    let description: String
}
func require(_ condition: Bool, _ message: String) throws {
    if !condition { throw CaseFailure(description: message) }
}
func present<T>(_ value: T?, _ field: String) throws -> T {
    guard let value else { throw CaseFailure(description: "Required loaded value is absent: " + field) }
    return value
}
actor AuditBuffer: AuditSink {
    private var events: [AuditEvent] = []
    func record(_ event: AuditEvent) { events.append(event) }
    func snapshot() -> [AuditEvent] { events }
}
struct PlatformInput: Decodable { let key: String; let name: String; let base_url: String }
struct SchoolInput: Decodable {
    let tenant: String; let name: String; let address: String; let established_date: String
    let student_capacity: Int64; let active: Bool; let updated_address: String
}
struct Fixture: Decodable { let platforms: [PlatformInput]; let schools: [SchoolInput] }
struct Identities: Codable { var platforms: [Int64]; var schools: [Int64] }
struct SchoolSnapshot: Codable, Sendable {
    let id: Int64; let version: Int64; let name: String; let address: String
    let established_date: String; let student_capacity: Int64; let active: Bool
    let platform_id: Int64; let school_type_id: Int64
    let create_time: String; let update_time: String
    let create_time_milliseconds: Double; let update_time_milliseconds: Double
}
func handles(_ database: String) throws -> Int {
    let manager = FileManager.default
    return try manager.contentsOfDirectory(atPath: "/proc/self/fd").filter {
        (try? manager.destinationOfSymbolicLink(atPath: "/proc/self/fd/" + $0)) == database
    }.count
}
func dateFormatter() -> DateFormatter {
    let result = DateFormatter(); result.locale = Locale(identifier: "en_US_POSIX")
    result.timeZone = TimeZone(secondsFromGMT: 0); result.dateFormat = "yyyy-MM-dd"
    return result
}
func snapshot(_ entity: School) throws -> SchoolSnapshot {
    let value = E.school(entity)
    let created = try present(value.createTime().eval(), "create_time")
    let updated = try present(value.updateTime().eval(), "update_time")
    let createMS = created.timeIntervalSince1970 * 1000
    let updateMS = updated.timeIntervalSince1970 * 1000
    try require(createMS == createMS.rounded() && updateMS == updateMS.rounded(), "Native Date must be an exact whole millisecond before formatting")
    let iso = ISO8601DateFormatter(); iso.timeZone = TimeZone(secondsFromGMT: 0)
    iso.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    return try SchoolSnapshot(id: present(value.id().eval(), "id"), version: present(value.version().eval(), "version"),
        name: present(value.name().eval(), "name"), address: present(value.address().eval(), "address"),
        established_date: dateFormatter().string(from: present(value.establishedDate().eval(), "established_date")),
        student_capacity: present(value.studentCapacity().eval(), "student_capacity"), active: present(value.active().eval(), "active"),
        platform_id: present(value.platformId().eval(), "platform"), school_type_id: present(value.schoolTypeId().eval(), "school_type"),
        create_time: iso.string(from: created), update_time: iso.string(from: updated),
        create_time_milliseconds: createMS, update_time_milliseconds: updateMS)
}
func task(_ phase: String, _ database: String, _ fixturePath: String, _ identitiesPath: String) async throws -> Data {
    let fixture = try JSONDecoder().decode(Fixture.self, from: Data(contentsOf: URL(fileURLWithPath: fixturePath)))
    try require(fixture.platforms.count == 2 && fixture.schools.count == 2, "Complete synthetic fixture required")
    var runtime = TeaQLRuntime(); try runtime.install(GeneratedRuntimeModule.module)
    let service = try SQLiteDataService(path: database); let audit = AuditBuffer()
    func context(_ root: Int64) -> UserContext {
        UserContext(runtime: runtime, actor: "case002-swift-local-operator", trustedTenant: "case002-local-fixture",
            activeRoot: ContextEntityRef(entity: "Platform", id: .int(root)), queryExecutor: service, mutationExecutor: service,
            requestPolicy: RequestPolicy { $0 }, auditSink: audit)
    }
    var ids = Identities(platforms: [], schools: []); var bootstrap = 0; var blankAudit: String? = nil
    if phase == "seed" {
        try await context(1).ensureSchema(GeneratedRuntimeModule.module)
        bootstrap = await audit.snapshot().count
        let root = try await Q.platforms().withIdIs(1).limit(2).comment("Load the explicitly bootstrapped default Platform")
            .purpose("Reuse the generated default Data Graph without recreating it").executeForList(context(1)).first
        try require(root != nil, "Default Platform must exist")
        for input in fixture.platforms {
            var entity = try await Q.platforms().comment("Create an additional isolated Platform")
                .purpose("Prepare the two synthetic School owners").newEntity(context(1))
            entity.updateName(input.name); entity.updateBaseUrl(input.base_url)
            let saved = try await entity.auditAs("Create the synthetic School fixture Platform").save(context(1))
            ids.platforms.append(try present(E.platform(saved).id().eval(), "Platform id"))
        }
        for (index, input) in fixture.schools.enumerated() {
            let ctx = context(ids.platforms[index])
            var entity = try await Q.schools().comment("Initialize the complete School fixture")
                .purpose("Create a real School with every required scalar").newEntity(ctx)
            entity.updatePlatform(ids.platforms[index]); entity.updateSchoolTypeToPrimary()
            entity.updateName(input.name); entity.updateAddress(input.address)
            entity.updateEstablishedDate(try present(dateFormatter().date(from: input.established_date), "fixture date"))
            entity.updateStudentCapacity(input.student_capacity); entity.updateActive(input.active)
            let saved = try await entity.auditAs("Create the synthetic complete School fixture").save(ctx)
            ids.schools.append(try present(E.school(saved).id().eval(), "School id"))
            try require(try present(E.school(saved).version().eval(), "saved version") == 1, "Keep the actual saved value and version")
        }
        try JSONEncoder().encode(ids).write(to: URL(fileURLWithPath: identitiesPath), options: .withoutOverwriting)
    } else {
        ids = try JSONDecoder().decode(Identities.self, from: Data(contentsOf: URL(fileURLWithPath: identitiesPath)))
    }
    try require(ids.platforms.count == 2 && ids.schools.count == 2, "Complete actual identities required")
    if phase == "seed" || phase == "update" {
        let ctx = context(ids.platforms[0])
        guard var current = try await Q.schools().withIdIs(ids.schools[0])
            .withPlatformMatching(Q.platforms().withIdIs(ids.platforms[0])).limit(2)
            .comment("Load complete current School state before an attempted correction")
            .purpose("Preserve authoritative fields and original optimistic version").executeForList(ctx).first
        else { throw CaseFailure(description: "Original School must exist") }
        try require(try present(E.school(current).version().eval(), "version") == 1, "Original version must be one")
        if phase == "seed" {
            var attempted = current; attempted.updateAddress("Blank-reason edit must never persist")
            do { _ = try await attempted.auditAs(" ").save(ctx) }
            catch { blankAudit = String(reflecting: type(of: error)) }
            try require(blankAudit != nil, "Actual runtime must reject blank audit reason")
        } else {
            current.updateAddress(fixture.schools[0].updated_address)
            let saved = try await current.auditAs("Correct Riverside School address after operator review").save(ctx)
            try require(try present(E.school(saved).version().eval(), "saved version") == 2, "Keep the returned saved version two")
        }
    }
    var schools: [SchoolSnapshot] = []
    for index in ids.schools.indices {
        let ctx = context(ids.platforms[index])
        guard let entity = try await Q.schools().withIdIs(ids.schools[index])
            .withPlatformMatching(Q.platforms().withIdIs(ids.platforms[index])).limit(2)
            .comment("Read complete persisted School state").purpose("Verify typed fields in a separate native command")
            .executeForList(ctx).first else { throw CaseFailure(description: "Persisted School must exist") }
        schools.append(try snapshot(entity))
    }
    let events = await audit.snapshot(); let eventData = try JSONEncoder().encode(events)
    let before = try handles(database); try require(before == 1, "Actual SQLite handle required inside owned runtime scope")
    guard let symbol = dlsym(nil, "sqlite3_libversion") else { throw CaseFailure(description: "Actual linked SQLite version symbol required") }
    let versionFunction = unsafeBitCast(symbol, to: (@convention(c) () -> UnsafePointer<CChar>).self)
    return try JSONSerialization.data(withJSONObject: ["status": "PASS_NATIVE_ONLY", "phase": phase,
        "schools": JSONSerialization.jsonObject(with: JSONEncoder().encode(schools)), "bootstrap_events": bootstrap,
        "business_events": events.count - bootstrap, "audit_events": JSONSerialization.jsonObject(with: eventData),
        "blank_audit_rejection": blankAudit as Any? ?? NSNull(), "sqlite_fds_before_release": before,
        "sqlite_version": String(cString: versionFunction())], options: [.sortedKeys])
}

do {
    let args = CommandLine.arguments
    try require(args.count == 5 && ["seed", "read", "update"].contains(args[1]), "Expected phase database fixture identities")
    let data = try await task(args[1], args[2], args[3], args[4])
    let after = try handles(args[2]); try require(after == 0, "Owned runtime scope must release every SQLite database handle")
    var result = try present(JSONSerialization.jsonObject(with: data) as? [String: Any], "native result")
    result["sqlite_fds_after_release"] = after
    let output = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
    print("SCHOOL_SWIFT_RESULT " + String(decoding: output, as: UTF8.self))
} catch {
    FileHandle.standardError.write(Data((String(reflecting: error) + "\n").utf8)); exit(1)
}
