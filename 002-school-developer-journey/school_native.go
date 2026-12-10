// Application-owned School task; the generated domain library stays read-only.
package main

import (
	"database/sql"
	"encoding/json"
	"fmt"
	"github.com/teaql/teaql-golang/runtime"
	"os"
	"path/filepath"
	lib "school-management-service-core-workspace/lib"
	"school-management-service-core-workspace/lib/school"
	"time"
)

type Fixture struct {
	Platforms []struct {
		Key     string `json:"key"`
		Name    string `json:"name"`
		BaseURL string `json:"base_url"`
	} `json:"platforms"`
	Schools []struct {
		Tenant         string `json:"tenant"`
		Name           string `json:"name"`
		Address        string `json:"address"`
		Established    string `json:"established_date"`
		Capacity       int64  `json:"student_capacity"`
		Active         bool   `json:"active"`
		UpdatedAddress string `json:"updated_address"`
	} `json:"schools"`
}
type Identities struct {
	Platforms []uint64 `json:"platforms"`
	Schools   []uint64 `json:"schools"`
}
type AuditSink struct{ Events []map[string]any }

func (s *AuditSink) OnSafeEvent(context *runtime.UserContext, event *runtime.SafeAuditEvent) error {
	encoded, err := json.Marshal(event)
	if err != nil {
		return err
	}
	var copy map[string]any
	if err = json.Unmarshal(encoded, &copy); err != nil {
		return err
	}
	s.Events = append(s.Events, copy)
	return nil
}
func must[T any](value T, err error) T {
	if err != nil {
		panic(err)
	}
	return value
}
func present[T any](value T, loaded bool) T {
	if !loaded {
		panic("Required loaded value is absent")
	}
	return value
}
func require(ok bool, message string) {
	if !ok {
		panic(message)
	}
}
func readJSON(name string, target any) {
	data := must(os.ReadFile(name))
	if err := json.Unmarshal(data, target); err != nil {
		panic(err)
	}
}
func handles(database string) int {
	target := must(filepath.Abs(database))
	entries := must(os.ReadDir("/proc/self/fd"))
	count := 0
	for _, entry := range entries {
		link, err := os.Readlink("/proc/self/fd/" + entry.Name())
		if os.IsNotExist(err) {
			continue
		}
		if err != nil {
			panic(err)
		}
		if link == target {
			count++
		}
	}
	return count
}
func snapshot(entity *school.School) map[string]any {
	value := lib.E.School(entity)
	return map[string]any{
		"id": present(value.Id().Eval()), "version": present(value.Version().Eval()),
		"name": present(value.Name().Eval()), "address": present(value.Address().Eval()),
		"established_date": present(value.EstablishedDate().Eval()).Format("2006-01-02"),
		"student_capacity": present(value.StudentCapacity().Eval()), "active": present(value.Active().Eval()),
		"platform_id": present(value.PlatformId().Eval()), "school_type_id": present(value.SchoolTypeId().Eval()),
		"create_time": present(value.CreateTime().Eval()).UTC().Format(time.RFC3339Nano),
		"update_time": present(value.UpdateTime().Eval()).UTC().Format(time.RFC3339Nano),
	}
}

func run() (result map[string]any, err error) {
	require(len(os.Args) == 5, "Expected phase database fixture identities")
	phase, database, fixturePath, identitiesPath := os.Args[1], os.Args[2], os.Args[3], os.Args[4]
	require(phase == "seed" || phase == "read" || phase == "update", "Exact native phase required")
	var fixture Fixture
	readJSON(fixturePath, &fixture)
	require(len(fixture.Platforms) == 2 && len(fixture.Schools) == 2, "Complete synthetic fixture required")
	if err = os.Setenv("SCHOOL_MANAGEMENT_SERVICE_CORE_DATABASE_URL", database); err != nil {
		return nil, err
	}
	context, err := lib.ServiceRuntimeFromEnv()
	if err != nil {
		return nil, err
	}
	// Public runtime/context.go RuntimeReadiness inspects this same provider resource.
	// Validate the actual type; never search the generated runtime implementation.
	pool, ok := context.GetResource("db").(*sql.DB)
	if !ok {
		return nil, fmt.Errorf("MISSING_ASSIST runtime-custom database close: expected *sql.DB, actual %T", context.GetResource("db"))
	}
	defer func() {
		closeErr := pool.Close()
		if err == nil {
			err = closeErr
		}
	}()
	sink := &AuditSink{}
	context.WithAppAuditEventSink(sink).WithUserIdentifier("case002-go-local-operator")
	bootstrap := 0
	var identities Identities
	if phase == "seed" {
		if err = lib.EnsureSchema(context); err != nil {
			return nil, err
		}
		bootstrap = len(sink.Events)
		root := must(lib.Q.Platforms().WithIdIs(1).Limit(2).
			Comment("Load the explicitly bootstrapped default Platform").
			Purpose("Reuse the generated default Data Graph without recreating it").ExecuteForOne(context))
		require(root != nil, "Default root must exist")
		context.WithActiveRoot(runtime.EntityReference{Entity: "Platform", ID: present(lib.E.Platform(root).Id().Eval())})
		for _, input := range fixture.Platforms {
			entity := must(lib.Q.Platforms().Comment("Create an additional isolated Platform").
				Purpose("Prepare the two synthetic School owners").NewEntity(context))
			entity.UpdateName(input.Name)
			entity.UpdateBaseUrl(input.BaseURL)
			saved := must(entity.AuditAs("Create the synthetic School fixture Platform").Save(context))
			identities.Platforms = append(identities.Platforms, present(lib.E.Platform(saved).Id().Eval()))
		}
		for index, input := range fixture.Schools {
			platform := identities.Platforms[index]
			context.WithActiveRoot(runtime.EntityReference{Entity: "Platform", ID: platform})
			entity := must(lib.Q.Schools().Comment("Initialize the complete School fixture").
				Purpose("Create a real School with every required scalar").NewEntity(context))
			entity.UpdatePlatformId(platform)
			entity.UpdateSchoolTypeToPrimary()
			entity.UpdateName(input.Name)
			entity.UpdateAddress(input.Address)
			entity.UpdateEstablishedDate(must(time.Parse("2006-01-02", input.Established)))
			entity.UpdateStudentCapacity(input.Capacity)
			entity.UpdateActive(input.Active)
			saved := must(entity.AuditAs("Create the synthetic complete School fixture").Save(context))
			identities.Schools = append(identities.Schools, present(lib.E.School(saved).Id().Eval()))
		}
		data := must(json.Marshal(identities))
		file := must(os.OpenFile(identitiesPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600))
		_, writeErr := file.Write(data)
		closeErr := file.Close()
		if writeErr != nil {
			return nil, writeErr
		}
		if closeErr != nil {
			return nil, closeErr
		}
	} else {
		readJSON(identitiesPath, &identities)
	}
	require(len(identities.Platforms) == 2 && len(identities.Schools) == 2, "Complete actual identities required")
	if phase == "update" {
		context.WithActiveRoot(runtime.EntityReference{Entity: "Platform", ID: identities.Platforms[0]})
		entity := must(lib.Q.Schools().WithIdIs(identities.Schools[0]).
			WithPlatformMatching(lib.Q.Platforms().WithIdIs(identities.Platforms[0])).Limit(2).
			Comment("Load the complete current School before correction").
			Purpose("Preserve authoritative state and original optimistic version").ExecuteForOne(context))
		require(entity != nil, "School to correct must exist")
		require(present(lib.E.School(entity).Version().Eval()) == 1, "Original version must be one")
		entity.UpdateAddress(fixture.Schools[0].UpdatedAddress)
		saved := must(entity.AuditAs("Correct Riverside School address after operator review").Save(context))
		require(present(lib.E.School(saved).Version().Eval()) == 2, "Saved version must become two")
	}
	schools := []map[string]any{}
	for index, id := range identities.Schools {
		context.WithActiveRoot(runtime.EntityReference{Entity: "Platform", ID: identities.Platforms[index]})
		entity := must(lib.Q.Schools().WithIdIs(id).
			WithPlatformMatching(lib.Q.Platforms().WithIdIs(identities.Platforms[index])).Limit(2).
			Comment("Read complete persisted School state").Purpose("Check loaded fields in a separate native command").ExecuteForOne(context))
		require(entity != nil, "Persisted School must exist")
		row := snapshot(entity)
		require(row["name"] == fixture.Schools[index].Name && row["platform_id"] == identities.Platforms[index], "Exact School and owner required")
		schools = append(schools, row)
	}
	before := handles(database)
	require(before > 0, "Actual SQLite handle required before close")
	result = map[string]any{"status": "PASS_NATIVE_ONLY", "phase": phase, "schools": schools,
		"bootstrap_events": bootstrap, "business_events": len(sink.Events) - bootstrap,
		"audit_events": sink.Events, "sqlite_fds_before_close": before}
	if err = pool.Close(); err != nil {
		return nil, err
	}
	after := handles(database)
	require(after == 0, "SQLite handles must close")
	result["sqlite_fds_after_close"] = after
	return result, nil
}

func main() {
	result, err := run()
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Println("SCHOOL_GO_RESULT " + string(must(json.Marshal(result))))
}
