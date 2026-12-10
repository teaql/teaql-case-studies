using System.Globalization;
using System.Text.Json;
using Generated;
using Generated.Models;
using Microsoft.Data.Sqlite;
using TeaQL.Core;
using TeaQL.Provider.Sqlite;
using TeaQL.Runtime;
using TeaQL.Sql;

internal sealed class AuditBuffer : IAppAuditEventSink
{
    public List<JsonElement> Events { get; } = new();
    public Task RecordAsync(IReadOnlyDictionary<string, object?> safeEvent, CancellationToken cancellationToken = default)
    {
        Events.Add(JsonSerializer.SerializeToElement(safeEvent));
        return Task.CompletedTask;
    }
}

internal static class Program
{
    private static void Require(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }
    private static T Present<T>(T? value, string field) where T : struct =>
        value ?? throw new InvalidOperationException("Required loaded value is absent: " + field);
    private static string Text(string? value, string field) =>
        value ?? throw new InvalidOperationException("Required loaded text is absent: " + field);
    private static int Handles(string database)
    {
        var expected = Path.GetFullPath(database);
        return Directory.EnumerateFileSystemEntries("/proc/self/fd").Count(name =>
        {
            try { return new FileInfo(name).LinkTarget == expected; }
            catch (FileNotFoundException) { return false; }
        });
    }
    private static object Snapshot(School entity)
    {
        var value = E.School(entity);
        var created = Present(value.CreateTime().Eval(), "create_time");
        var updated = Present(value.UpdateTime().Eval(), "update_time");
        return new
        {
            id = Present(value.Id().Eval(), "id"), version = Present(value.Version().Eval(), "version"),
            name = Text(value.Name().Eval(), "name"), address = Text(value.Address().Eval(), "address"),
            established_date = Present(value.EstablishedDate().Eval(), "established_date").ToString("yyyy-MM-dd", CultureInfo.InvariantCulture),
            student_capacity = Present(value.StudentCapacity().Eval(), "student_capacity"),
            active = Present(value.Active().Eval(), "active"),
            platform_id = Present(value.PlatformId().Eval(), "platform"), school_type_id = Present(value.SchoolTypeId().Eval(), "school_type"),
            create_time = created.ToString("O", CultureInfo.InvariantCulture), update_time = updated.ToString("O", CultureInfo.InvariantCulture),
            create_time_kind = created.Kind.ToString(), update_time_kind = updated.Kind.ToString()
        };
    }
    private static async Task<int> Main(string[] args)
    {
        try
        {
            Require(args.Length == 4, "Expected phase database fixture identities");
            var (phase, database, fixturePath, identitiesPath) = (args[0], args[1], args[2], args[3]);
            Require(phase is "seed" or "read" or "update", "Exact native phase required");
            using var fixture = JsonDocument.Parse(await File.ReadAllTextAsync(fixturePath));
            var platforms = fixture.RootElement.GetProperty("platforms").EnumerateArray().ToArray();
            var inputs = fixture.RootElement.GetProperty("schools").EnumerateArray().ToArray();
            Require(platforms.Length == 2 && inputs.Length == 2, "Complete synthetic fixture required");
            var module = GeneratedRuntimeModule.Module;
            var context = module.IntoContext();
            var audit = new AuditBuffer();
            context.WithAppAuditEventSink(audit);
            context.UserIdentifier = "case002-dotnet-local-operator";
            var settings = new SqliteConnectionStringBuilder { DataSource = database, Pooling = false };
            await using var connection = new SqliteConnection(settings.ToString());
            await connection.OpenAsync();
            context.WithDataService(new SqlDataServiceExecutor(new SqliteDialect(), new SqliteTransport(connection),
                new MetadataSchemaProvider(module.Metadata.GetEntity)));
            var platformIds = new List<long>(); var schoolIds = new List<long>();
            var bootstrapEvents = 0; string? blankAuditRejection = null;
            if (phase == "seed")
            {
                await context.EnsureSchemaAsync(); bootstrapEvents = audit.Events.Count;
                var root = await Q.Platforms().WithIdIs(1).Limit(2)
                    .Comment("Load the explicitly bootstrapped default Platform")
                    .Purpose("Reuse the generated default Data Graph without recreating it").ExecuteForOneAsync(context);
                Require(root is not null, "Default Platform must exist");
                context.WithActiveRoot("Platform", Present(E.Platform(root!).Id().Eval(), "default root"));
                foreach (var input in platforms)
                {
                    var entity = await Q.Platforms().Comment("Create an additional isolated Platform")
                        .Purpose("Prepare the two synthetic School owners").NewEntityAsync(context);
                    entity.UpdateName(input.GetProperty("name").GetString()!);
                    entity.UpdateBaseUrl(input.GetProperty("base_url").GetString()!);
                    await entity.AuditAs("Create the synthetic School fixture Platform").SaveAsync(context);
                    platformIds.Add(Present(E.Platform(entity).Id().Eval(), "Platform id"));
                }
                for (var index = 0; index < inputs.Length; index++)
                {
                    var input = inputs[index]; context.WithActiveRoot("Platform", platformIds[index]);
                    var entity = await Q.Schools().Comment("Initialize the complete School fixture")
                        .Purpose("Create a real School with every required scalar").NewEntityAsync(context);
                    entity.UpdatePlatform(platformIds[index]); entity.UpdateSchoolTypeToPrimary();
                    entity.UpdateName(input.GetProperty("name").GetString()!); entity.UpdateAddress(input.GetProperty("address").GetString()!);
                    entity.UpdateEstablishedDate(DateTime.ParseExact(input.GetProperty("established_date").GetString()!, "yyyy-MM-dd", CultureInfo.InvariantCulture));
                    entity.UpdateStudentCapacity(input.GetProperty("student_capacity").GetInt64()); entity.UpdateActive(input.GetProperty("active").GetBoolean());
                    await entity.AuditAs("Create the synthetic complete School fixture").SaveAsync(context);
                    schoolIds.Add(Present(E.School(entity).Id().Eval(), "School id"));
                }
                await using (var file = new FileStream(identitiesPath, FileMode.CreateNew, FileAccess.Write))
                    await JsonSerializer.SerializeAsync(file, new { platforms = platformIds, schools = schoolIds });
            }
            else
            {
                using var identities = JsonDocument.Parse(await File.ReadAllTextAsync(identitiesPath));
                platformIds.AddRange(identities.RootElement.GetProperty("platforms").EnumerateArray().Select(v => v.GetInt64()));
                schoolIds.AddRange(identities.RootElement.GetProperty("schools").EnumerateArray().Select(v => v.GetInt64()));
            }
            Require(platformIds.Count == 2 && schoolIds.Count == 2, "Complete actual identities required");
            if (phase is "seed" or "update")
            {
                context.WithActiveRoot("Platform", platformIds[0]);
                var current = await Q.Schools().WithIdIs(schoolIds[0]).WithPlatformMatching(Q.Platforms().WithIdIs(platformIds[0])).Limit(2)
                    .Comment("Load complete current School state before an attempted correction")
                    .Purpose("Preserve authoritative fields and original optimistic version").ExecuteForOneAsync(context);
                Require(current is not null && Present(E.School(current!).Version().Eval(), "version") == 1, "Original version must be one");
                if (phase == "seed")
                {
                    current!.UpdateAddress("Must not persist without an audit reason");
                    try { await current.AuditAs("").SaveAsync(context); }
                    catch (ArgumentException error) { blankAuditRejection = error.GetType().FullName; }
                    catch (InvalidOperationException error) when (error.Message.Contains("audit", StringComparison.OrdinalIgnoreCase)
                        || error.Message.Contains("reason", StringComparison.OrdinalIgnoreCase)) { blankAuditRejection = error.GetType().FullName; }
                    Require(blankAuditRejection is not null, "Blank audit reason must be rejected before write");
                }
                else
                {
                    current!.UpdateAddress(inputs[0].GetProperty("updated_address").GetString()!);
                    await current.AuditAs("Correct Riverside School address after operator review").SaveAsync(context);
                    Require(Present(E.School(current).Version().Eval(), "saved version") == 2, "Saved version must become two");
                }
            }
            var schools = new List<object>();
            for (var index = 0; index < schoolIds.Count; index++)
            {
                context.WithActiveRoot("Platform", platformIds[index]);
                var entity = await Q.Schools().WithIdIs(schoolIds[index]).WithPlatformMatching(Q.Platforms().WithIdIs(platformIds[index])).Limit(2)
                    .Comment("Read complete persisted School state").Purpose("Verify typed fields in a separate native command").ExecuteForOneAsync(context);
                Require(entity is not null, "Persisted School must exist"); schools.Add(Snapshot(entity!));
            }
            var before = Handles(database); Require(before > 0, "Actual SQLite handle required before dispose");
            var providerVersion = connection.ServerVersion;
            await connection.DisposeAsync(); var after = Handles(database); Require(after == 0, "Unpooled owned SQLite connection must release every database handle");
            Console.WriteLine("SCHOOL_DOTNET_RESULT " + JsonSerializer.Serialize(new
            {
                status = "PASS_NATIVE_ONLY", phase, schools, bootstrap_events = bootstrapEvents,
                business_events = audit.Events.Count - bootstrapEvents, audit_events = audit.Events,
                blank_audit_rejection = blankAuditRejection, sqlite_fds_before_close = before, sqlite_fds_after_close = after,
                sqlite_version = providerVersion, connection_pooling = false
            }));
            return 0;
        }
        catch (Exception error) { Console.Error.WriteLine(error); return 1; }
    }
}
