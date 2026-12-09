#pragma once
#include <teaql/runtime/context.hpp>
#include <teaql/runtime/object_storage.hpp>
#include <teaql/core/json.hpp>
#include <sqlite3.h>
#include <cerrno>
#include <filesystem>
#include <fcntl.h>
#include <optional>
#include <stdexcept>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>

namespace storage_demo {
namespace fs = std::filesystem;
using namespace teaql;
inline constexpr std::uint64_t fixture_limit = 1024 * 1024;

struct Counts {
    std::size_t sql = 0, opened = 0, closed = 0, active = 0;
    std::size_t temporary_created = 0, temporary_removed = 0, cleanup_failures = 0;
};

inline void io_require(bool condition) {
    if (!condition) {
        throw std::runtime_error("Synthetic file-store I/O failed");
    }
}

class Sqlite final {
    sqlite3* handle_ = nullptr;

public:
    explicit Sqlite(const fs::path& file, bool create = false) {
        const int flags =
            SQLITE_OPEN_READWRITE | SQLITE_OPEN_FULLMUTEX | (create ? SQLITE_OPEN_CREATE : 0);
        if (sqlite3_open_v2(file.c_str(), &handle_, flags, nullptr) != SQLITE_OK) {
            if (handle_) {
                sqlite3_close(handle_);
            }
            handle_ = nullptr;
            throw std::runtime_error("Synthetic catalog could not open");
        }
        sqlite3_busy_timeout(handle_, 2000);
    }

    ~Sqlite() {
        if (handle_) {
            sqlite3_close(handle_);
        }
    }

    Sqlite(const Sqlite&) = delete;
    Sqlite& operator=(const Sqlite&) = delete;

    sqlite3* get() const {
        return handle_;
    }

    void execute(const char* sql) const {
        io_require(sqlite3_exec(handle_, sql, nullptr, nullptr, nullptr) == SQLITE_OK);
    }
};

class Statement final {
    sqlite3_stmt* handle_ = nullptr;

public:
    Statement(sqlite3* database, const char* sql) {
        io_require(sqlite3_prepare_v2(database, sql, -1, &handle_, nullptr) == SQLITE_OK);
    }

    ~Statement() {
        if (handle_) {
            sqlite3_finalize(handle_);
        }
    }

    Statement(const Statement&) = delete;

    void text(int slot, std::string_view value) {
        io_require(
            sqlite3_bind_text(handle_, slot, value.data(), int(value.size()), SQLITE_TRANSIENT) ==
            SQLITE_OK);
    }

    void nullable(int slot, std::optional<std::string_view> value) {
        if (value) {
            text(slot, *value);
        } else {
            io_require(sqlite3_bind_null(handle_, slot) == SQLITE_OK);
        }
    }

    void integer(int slot, std::uint64_t value) {
        io_require(value <= fixture_limit);
        io_require(sqlite3_bind_int64(handle_, slot, sqlite3_int64(value)) == SQLITE_OK);
    }

    int step() {
        return sqlite3_step(handle_);
    }

    std::string text(int column) const {
        io_require(sqlite3_column_type(handle_, column) == SQLITE_TEXT);
        const auto* data = sqlite3_column_text(handle_, column);
        return std::string(reinterpret_cast<const char*>(data),
                           std::size_t(sqlite3_column_bytes(handle_, column)));
    }

    bool null(int column) const {
        return sqlite3_column_type(handle_, column) == SQLITE_NULL;
    }

    std::uint64_t integer(int column) const {
        io_require(sqlite3_column_type(handle_, column) == SQLITE_INTEGER);
        const auto value = sqlite3_column_int64(handle_, column);
        io_require(value >= 0 && std::uint64_t(value) <= fixture_limit);
        return std::uint64_t(value);
    }
};

class Transaction final {
    const Sqlite& database_;
    bool finished_ = false;

public:
    explicit Transaction(const Sqlite& database) : database_(database) {
        database_.execute("BEGIN IMMEDIATE");
    }

    ~Transaction() {
        if (!finished_) {
            sqlite3_exec(database_.get(), "ROLLBACK", nullptr, nullptr, nullptr);
        }
    }

    void commit() {
        database_.execute("COMMIT");
        finished_ = true;
    }
};

class Descriptor final {
    int file_ = -1;
    Counts* counts_ = nullptr;

public:
    Descriptor() = default;

    Descriptor(int file, Counts& counts) : file_(file), counts_(&counts) {
        io_require(file >= 0);
        ++counts.opened;
        ++counts.active;
    }

    Descriptor(const Descriptor&) = delete;
    Descriptor& operator=(const Descriptor&) = delete;

    Descriptor(Descriptor&& other) noexcept
        : file_(std::exchange(other.file_, -1)), counts_(other.counts_) {}

    Descriptor& operator=(Descriptor&& other) noexcept {
        if (this != &other) {
            reset();
            file_ = std::exchange(other.file_, -1);
            counts_ = other.counts_;
        }
        return *this;
    }

    ~Descriptor() {
        reset();
    }

    int get() const {
        return file_;
    }

    void reset() noexcept {
        if (file_ >= 0) {
            ::close(std::exchange(file_, -1));
            ++counts_->closed;
            --counts_->active;
        }
    }
};

struct Temporary final {
    fs::path path;
    Descriptor file;
    Counts* counts;
    bool keep = false;

    Temporary(const fs::path& directory, Counts& counters) : counts(&counters) {
        std::string pattern = (directory / "upload-XXXXXX").string();
        const int fd = ::mkstemp(pattern.data());
        io_require(fd >= 0);
        file = Descriptor(fd, counters);
        try {
            path = pattern;
        } catch (...) {
            ::unlink(pattern.c_str());
            throw;
        }
        ::fcntl(fd, F_SETFD, FD_CLOEXEC);
        ++counts->temporary_created;
    }

    ~Temporary() {
        file.reset();
        if (!keep && !path.empty()) {
            if (::unlink(path.c_str()) == 0) {
                ++counts->temporary_removed;
            } else if (errno != ENOENT) {
                ++counts->cleanup_failures;
            }
        }
    }

    Temporary(const Temporary&) = delete;
};

template <class T>
struct Ready final {
    using allocator_type = Allocator;
    using Output = Result<T, StorageError>;
    std::optional<Output> value;

    Ready(std::allocator_arg_t, Allocator, Output&& output) : value(std::move(output)) {}

    std::optional<Output> poll(WakeSignal&) {
        auto output = std::move(value);
        value.reset();
        return output;
    }

    void finish_and_wait() noexcept {
        value.reset();
    }

    void cancel_and_wait() noexcept {
        value.reset();
    }
};

template <class T>
StorageOperation<T>& ready(Memory memory, Result<T, StorageError> output) {
    return make_operation<Result<T, StorageError>, Ready<T>>(memory, std::move(output));
}

struct FileRead final {
    using allocator_type = Allocator;
    Memory memory;
    Descriptor file;

    FileRead(std::allocator_arg_t, Allocator a, Descriptor&& input)
        : memory(a.resource()), file(std::move(input)) {}

    std::optional<std::optional<StorageChunk>> poll_next(WakeSignal&) {
        StorageBytes bytes(memory);
        bytes.resize(16 * 1024);
        ssize_t count;
        do {
            count = ::read(file.get(), bytes.data(), bytes.size());
        } while (count < 0 && errno == EINTR);
        if (count < 0) {
            file.reset();
            return std::optional<StorageChunk>(StorageChunk::err(memory, {StorageErrorCode::Io}));
        }
        if (count == 0) {
            file.reset();
            return std::optional<StorageChunk>{};
        }
        bytes.resize(std::size_t(count));
        return std::optional<StorageChunk>(StorageChunk::ok(memory, std::move(bytes)));
    }

    void finish_and_wait() noexcept {
        file.reset();
    }

    void cancel_and_wait() noexcept {
        file.reset();
    }
};

class FileStore;

struct PutWork final {
    using allocator_type = Allocator;
    using Output = Result<ObjectMetadata, StorageError>;
    Memory memory;
    const FileStore& store;
    const StorageInvocation& invocation;
    ObjectKey key;
    PutOptions options;
    ContentStream input;
    std::optional<Temporary> temporary;
    WakeSignal::Forward forwarding;
    std::uint64_t received = 0;
    bool started = false, closed = false;

    PutWork(std::allocator_arg_t,
            Allocator a,
            const FileStore& provider,
            const StorageInvocation& call,
            const ObjectKey& object_key,
            ContentStream&& content,
            const PutOptions& settings)
        : memory(a.resource()), store(provider), invocation(call),
          key(std::allocator_arg, a, object_key), options(std::allocator_arg, a, settings),
          input(std::allocator_arg, a, std::move(content)) {}

    std::optional<Output> poll(WakeSignal&);

    void finish_and_wait() noexcept {
        close();
    }

    void cancel_and_wait() noexcept {
        close();
    }

    void close() noexcept {
        if (std::exchange(closed, true)) {
            return;
        }
        forwarding.reset();
        input.reset();
        temporary.reset();
    }
};

class FileStore final : public ObjectStorageProvider {
    Memory memory_;
    fs::path root_;
    mutable Sqlite catalog_;
    Counts& counts_;
    bool permission_ = true;

    struct Row {
        std::string file, metadata;
        std::uint64_t size;
        std::optional<std::string> content_type;
    };

    static bool filename_valid(std::string_view name) {
        return name.starts_with("upload-") && name.size() == 13 &&
               name.substr(7).find_first_not_of(
                   "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789") ==
                   std::string_view::npos;
    }

    std::optional<Row> lookup(std::string_view key) const {
        ++counts_.sql;
        Statement query(
            catalog_.get(),
            "SELECT file_name,size,content_type,metadata FROM objects WHERE object_key=? LIMIT 1");
        query.text(1, key);
        const auto code = query.step();
        if (code == SQLITE_DONE) {
            return {};
        }
        io_require(code == SQLITE_ROW);
        Row row{query.text(0), query.text(3), query.integer(1), {}};
        if (!query.null(2)) {
            row.content_type = query.text(2);
        }
        io_require(filename_valid(row.file));
        return row;
    }

    ObjectMetadata metadata(Memory memory, const ObjectKey& key, const Row& row) const {
        ObjectMetadata output(std::allocator_arg, Allocator(memory), key, row.size);
        if (row.content_type) {
            output.content_type.emplace(*row.content_type, memory);
        }
        output.etag.emplace(row.file, memory);
        auto parsed = Json::parse(memory, row.metadata);
        io_require(bool(parsed));
        const auto* object = std::get_if<Json::Object>(&parsed->data);
        io_require(object != nullptr);
        for (const auto& [name, value] : *object) {
            const auto* text = std::get_if<String>(&value.data);
            io_require(text != nullptr);
            output.custom_metadata.emplace(String(name, memory), String(*text, memory));
        }
        return output;
    }

    static std::string metadata_text(Memory memory, const StorageMetadata& source) {
        Json::Object object(memory);
        for (const auto& [key, value] : source) {
            object.emplace(String(key, memory), Json(memory, value));
        }
        auto text = Json(memory, object).dump(memory);
        return std::string(text);
    }

public:
    using allocator_type = Allocator;

    FileStore(std::allocator_arg_t, Allocator a, const fs::path& directory, Counts& counts)
        : memory_(a.resource()), root_(directory), catalog_(directory / "catalog.sqlite"),
          counts_(counts) {}

    Memory memory_resource() const noexcept override {
        return memory_;
    }

    void set_permission(bool allowed) {
        permission_ = allowed;
    }

    Counts& counts() const {
        return counts_;
    }

    fs::path objects() const {
        return root_ / "objects";
    }

    static void prepare(const fs::path& directory) {
        io_require(!fs::exists(directory));
        fs::create_directories(directory / "objects");
        fs::permissions(directory, fs::perms::owner_all, fs::perm_options::replace);
        fs::permissions(directory / "objects", fs::perms::owner_all, fs::perm_options::replace);
        Sqlite database(directory / "catalog.sqlite", true);
        database.execute(
            "CREATE TABLE objects(object_key TEXT PRIMARY KEY NOT NULL,file_name TEXT UNIQUE NOT NULL,size INTEGER NOT NULL CHECK(size>=0 AND size<=1048576),content_type TEXT,metadata TEXT NOT NULL)");
        fs::permissions(directory / "catalog.sqlite",
                        fs::perms::owner_read | fs::perms::owner_write,
                        fs::perm_options::replace);
    }

    bool authorized(const StorageInvocation& invocation, const ObjectKey& key) const {
        const auto& user_context = invocation.context();
        auto root = user_context.require_active_root("platform");
        return permission_ && user_context.user_identifier() == "fixture-alice" && root &&
               root.value().get().id == 1 && key.as_str().starts_with("school/1/alice/");
    }

    Result<ObjectMetadata, StorageError> finish(const StorageInvocation& invocation,
                                                const ObjectKey& key,
                                                const PutOptions& options,
                                                Temporary& temporary) const {
        const auto memory = invocation.context().memory_resource();
        if (!authorized(invocation, key)) {
            return Result<ObjectMetadata, StorageError>::err(memory,
                                                             {StorageErrorCode::AccessDenied});
        }
        io_require(::fsync(temporary.file.get()) == 0);
        temporary.file.reset();
        Transaction transaction(catalog_);
        auto previous = lookup(key.as_str());
        if (previous && options.mode() == WriteMode::CreateOnly) {
            return Result<ObjectMetadata, StorageError>::err(memory, {StorageErrorCode::Conflict});
        }
        const auto filename = temporary.path.filename().string();
        io_require(filename_valid(filename));
        const auto encoded = metadata_text(memory, options.metadata());
        ++counts_.sql;
        Statement update(
            catalog_.get(),
            "INSERT INTO objects(object_key,file_name,size,content_type,metadata) VALUES(?,?,?,?,?) ON CONFLICT(object_key) DO UPDATE SET file_name=excluded.file_name,size=excluded.size,content_type=excluded.content_type,metadata=excluded.metadata");
        update.text(1, key.as_str());
        update.text(2, filename);
        update.integer(3, options.size());
        update.nullable(4,
                        options.content_type().empty()
                            ? std::nullopt
                            : std::optional<std::string_view>(options.content_type()));
        update.text(5, encoded);
        io_require(update.step() == SQLITE_DONE);
        // A COMMIT error can have an uncertain outcome. Preserve bytes rather
        // than delete a file which might already be referenced; reconciliation
        // after storage faults is outside this finite fixture.
        temporary.keep = true;
        transaction.commit();
        if (previous && ::unlink((objects() / previous->file).c_str()) != 0 && errno != ENOENT) {
            ++counts_.cleanup_failures;
        }
        return Result<ObjectMetadata, StorageError>::ok(
            memory,
            metadata(memory,
                     key,
                     Row{filename,
                         encoded,
                         options.size(),
                         options.content_type().empty()
                             ? std::nullopt
                             : std::optional<std::string>(options.content_type())}));
    }

    StorageOperation<ObjectMetadata>& put(const StorageInvocation& invocation,
                                          const ObjectKey& key,
                                          ContentStream content,
                                          const PutOptions& options) const override {
        return make_operation<Result<ObjectMetadata, StorageError>, PutWork>(
            invocation.context().memory_resource(),
            *this,
            invocation,
            key,
            std::move(content),
            options);
    }

    StorageOperation<ObjectContent>& get(const StorageInvocation& invocation,
                                         const ObjectKey& key) const override {
        const auto memory = invocation.context().memory_resource();
        if (!authorized(invocation, key)) {
            return ready<ObjectContent>(
                memory,
                Result<ObjectContent, StorageError>::err(memory, {StorageErrorCode::AccessDenied}));
        }
        try {
            auto row = lookup(key.as_str());
            if (!row) {
                return ready<ObjectContent>(
                    memory,
                    Result<ObjectContent, StorageError>::err(memory, {StorageErrorCode::NotFound}));
            }
            Descriptor file(
                ::open((objects() / row->file).c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW),
                counts_);

            struct stat info {};

            io_require(::fstat(file.get(), &info) == 0 && S_ISREG(info.st_mode) &&
                       std::uint64_t(info.st_size) == row->size);
            auto& stream = make_stream<StorageChunk, FileRead>(memory, std::move(file));
            return ready<ObjectContent>(
                memory,
                Result<ObjectContent, StorageError>::ok(
                    memory,
                    ObjectContent(std::allocator_arg,
                                  Allocator(memory),
                                  metadata(memory, key, *row),
                                  ContentStream(std::allocator_arg, Allocator(memory), stream))));
        } catch (...) {
            return ready<ObjectContent>(
                memory, Result<ObjectContent, StorageError>::err(memory, {StorageErrorCode::Io}));
        }
    }

    StorageOperation<std::optional<ObjectMetadata>>& head(const StorageInvocation& invocation,
                                                          const ObjectKey& key) const override {
        const auto memory = invocation.context().memory_resource();
        using Output = Result<std::optional<ObjectMetadata>, StorageError>;
        if (!authorized(invocation, key)) {
            return ready<std::optional<ObjectMetadata>>(
                memory, Output::err(memory, {StorageErrorCode::AccessDenied}));
        }
        try {
            auto row = lookup(key.as_str());
            std::optional<ObjectMetadata> value;
            if (row) {
                struct stat info {};

                io_require(::lstat((objects() / row->file).c_str(), &info) == 0 &&
                           S_ISREG(info.st_mode) && std::uint64_t(info.st_size) == row->size);
                value.emplace(metadata(memory, key, *row));
            }
            return ready<std::optional<ObjectMetadata>>(memory,
                                                        Output::ok(memory, std::move(value)));
        } catch (...) {
            return ready<std::optional<ObjectMetadata>>(
                memory, Output::err(memory, {StorageErrorCode::Io}));
        }
    }

    StorageOperation<std::monostate>& delete_object(const StorageInvocation& invocation,
                                                    const ObjectKey& key) const override {
        const auto memory = invocation.context().memory_resource();
        using Output = Result<std::monostate, StorageError>;
        if (!authorized(invocation, key)) {
            return ready<std::monostate>(memory,
                                         Output::err(memory, {StorageErrorCode::AccessDenied}));
        }
        try {
            Transaction transaction(catalog_);
            auto previous = lookup(key.as_str());
            ++counts_.sql;
            Statement erase(catalog_.get(), "DELETE FROM objects WHERE object_key=?");
            erase.text(1, key.as_str());
            io_require(erase.step() == SQLITE_DONE);
            transaction.commit();
            if (previous && ::unlink((objects() / previous->file).c_str()) != 0 &&
                errno != ENOENT) {
                ++counts_.cleanup_failures;
            }
            return ready<std::monostate>(memory, Output::ok(memory, {}));
        } catch (...) {
            return ready<std::monostate>(memory, Output::err(memory, {StorageErrorCode::Io}));
        }
    }

    StorageOperation<ObjectReadUrl>& get_read_url(const StorageInvocation& invocation,
                                                  const ObjectKey& key,
                                                  const ReadUrlOptions&) const override {
        const auto memory = invocation.context().memory_resource();
        return ready<ObjectReadUrl>(
            memory,
            Result<ObjectReadUrl, StorageError>::err(memory,
                                                     {authorized(invocation, key)
                                                          ? StorageErrorCode::Unsupported
                                                          : StorageErrorCode::AccessDenied}));
    }
};

inline std::optional<PutWork::Output> PutWork::poll(WakeSignal& wake) {
    if (!store.authorized(invocation, key)) {
        return Output::err(memory, {StorageErrorCode::AccessDenied});
    }
    if (options.size() > fixture_limit) {
        return Output::err(memory, {StorageErrorCode::TooLarge});
    }
    try {
        if (!std::exchange(started, true)) {
            temporary.emplace(store.objects(), store.counts());
        }
        forwarding.attach(input.get().wake_signal(), wake);
        for (;;) {
            const auto next = input.poll_next();
            if (next.kind == StreamPoll<StorageChunk>::Kind::Pending) {
                return {};
            }
            if (next.kind == StreamPoll<StorageChunk>::Kind::End) {
                break;
            }
            auto chunk = input.take_item();
            if (!chunk) {
                return Output::err(memory, chunk.error());
            }
            if (chunk.value().size() > options.size() - received) {
                return Output::err(memory, {StorageErrorCode::InvalidInput});
            }
            std::size_t offset = 0;
            while (offset < chunk.value().size()) {
                const auto count = ::write(temporary->file.get(),
                                           chunk.value().data() + offset,
                                           chunk.value().size() - offset);
                if (count < 0 && errno == EINTR) {
                    continue;
                }
                io_require(count > 0);
                offset += std::size_t(count);
            }
            received += chunk.value().size();
        }
        if (received != options.size()) {
            return Output::err(memory, {StorageErrorCode::InvalidInput});
        }
        return store.finish(invocation, key, options, *temporary);
    } catch (...) {
        return Output::err(memory, {StorageErrorCode::Io});
    }
}
}
