using System.Text.Json;
using NuGet.Packaging;

// Use the selected SDK's NuGet implementation, not a raw ZIP digest, for the
// signed package content hash stored in packages.lock.json.
var hashes = new Dictionary<string, string>(StringComparer.Ordinal);
foreach (var filename in args)
{
    using var stream = File.OpenRead(filename);
    using var package = new PackageArchiveReader(stream);
    hashes.Add(Path.GetFileName(filename), package.GetContentHash(CancellationToken.None));
}
Console.WriteLine("NUGET_CONTENT_HASH " + JsonSerializer.Serialize(hashes));
