#include <school_management_service.hpp>
#include "file_store.hpp"
#include <algorithm>
#include <iostream>
#include <vector>

using namespace teaql;

namespace {
std::size_t checks = 0;

void check(bool ok, const char* message) {
    if (!ok) {
        throw std::runtime_error(message);
    }
    ++checks;
    std::cout << "PASS " << message << '\n';
}

ObjectKey key(UserContext& context, std::string_view name) {
    auto result = ObjectKey::create(context.memory_resource(), name);
    check(bool(result), "control key validates in its owning Context");
    return std::move(result.value());
}

PutOptions options(UserContext& context, std::size_t size, WriteMode mode = WriteMode::CreateOnly) {
    auto result = PutOptions::create(context.memory_resource(), size, mode);
    check(bool(result), "control byte declaration is a valid core value");
    return std::move(result.value());
}

template <class T>
void error(const Result<T, StorageError>& result, StorageErrorCode expected, const char* message) {
    check(!result && result.error().code == expected, message);
}

struct SourceControl {
    std::size_t polls = 0, closed = 0;
    bool ready = false;
};
enum class Mode { Bytes, Pending, Error };

struct Source {
    using allocator_type = Allocator;
    Memory memory;
    SourceControl& control;
    Mode mode;
    std::vector<std::uint8_t> data;
    bool sent = false, closed = false;

    Source(std::allocator_arg_t,
           Allocator a,
           SourceControl& c,
           Mode m,
           const std::vector<std::uint8_t>& bytes)
        : memory(a.resource()), control(c), mode(m), data(bytes) {}

    std::optional<std::optional<StorageChunk>> poll_next(WakeSignal& wake) {
        ++control.polls;
        if (mode == Mode::Pending && !control.ready) {
            wake.notify();
            return {};
        }
        if (std::exchange(sent, true)) {
            return std::optional<StorageChunk>{};
        }
        if (mode == Mode::Error) {
            return std::optional<StorageChunk>(
                StorageChunk::err(memory, {StorageErrorCode::Unavailable}));
        }
        StorageBytes value(data.begin(), data.end(), memory);
        return std::optional<StorageChunk>(StorageChunk::ok(memory, std::move(value)));
    }

    void finish_and_wait() noexcept {
        close();
    }

    void cancel_and_wait() noexcept {
        close();
    }

    void close() noexcept {
        if (!std::exchange(closed, true)) {
            ++control.closed;
        }
    }
};

ContentStream source(UserContext& context,
                     SourceControl& control,
                     Mode mode,
                     const std::vector<std::uint8_t>& data) {
    auto& stream =
        make_stream<StorageChunk, Source>(context.memory_resource(), control, mode, data);
    return ContentStream(std::allocator_arg, Allocator(context.memory_resource()), stream);
}

std::vector<std::uint8_t> drain(ContentStream& stream) {
    std::vector<std::uint8_t> bytes;
    while (stream.get().wait_next()) {
        auto chunk = stream.take_item();
        check(bool(chunk), "retained open stream returns successful chunk");
        bytes.insert(bytes.end(), chunk.value().begin(), chunk.value().end());
    }
    return bytes;
}

void root_actor(UserContext& context) {
    context.with_active_root("platform", 1).with_user_identifier("fixture-alice");
}
}

int main(int argc, char** argv) {
    try {
        check(argc == 2, "usage: storage_controls NEW_STORE");
        const std::filesystem::path root = argv[1];
        storage_demo::FileStore::prepare(root);
        storage_demo::Counts counts;
        GlobalContext global;
        auto& provider = global.make<storage_demo::FileStore>(root, counts);
        auto owner = global.make_user_context();
        auto& context = *owner;
        root_actor(context);
        error(context.object_storage(" "),
              StorageErrorCode::InvalidInput,
              "blank comment rejected before absent-provider lookup");
        error(context.object_storage("Inspect default registration"),
              StorageErrorCode::NotConfigured,
              "default provider is absent");
        context.set_object_storage(global, provider);
        auto facade = context.object_storage("Exercise application-owned storage boundaries");
        check(bool(facade), "checked storage facade configured");
        const auto& storage = facade.value();
        auto object = key(context, "school/1/alice/control.bin");
        const std::vector<std::uint8_t> original = {0, 1, 2, 3, 255}, replacement = {9, 8, 0, 7};
        check(bool(storage.put_bytes(object, original, options(context, original.size())).wait()),
              "CreateOnly persists original bytes");
        error(storage.put_bytes(object, replacement, options(context, replacement.size())).wait(),
              StorageErrorCode::Conflict,
              "CreateOnly conflict does not replace existing object");
        auto& read_operation = storage.get(object);
        check(bool(read_operation.wait()), "open old physical object before replacement");
        auto old_content = read_operation.take_result();
        check(counts.active == 1, "old file stream owns one live descriptor");
        check(bool(storage
                       .put_bytes(object,
                                  replacement,
                                  options(context, replacement.size(), WriteMode::Replace))
                       .wait()),
              "explicit Replace commits a new physical object");
        check(drain(old_content.value().stream) == original,
              "already-open old stream survives replacement unlink");
        const auto& current = storage.get_bytes(object, 100).wait();
        check(bool(current) && std::equal(current.value().begin(),
                                          current.value().end(),
                                          replacement.begin(),
                                          replacement.end()),
              "new lookup returns replacement bytes");
        error(storage.get_bytes(object, 1).wait(),
              StorageErrorCode::TooLarge,
              "bounded get rejects body exceeding caller limit");
        check(counts.active == 0, "bounded read rejection closes its physical stream");
        auto empty = key(context, "school/1/alice/empty.bin");
        check(bool(storage.put_bytes(empty, std::span<const std::uint8_t>{}, options(context, 0))
                       .wait()),
              "zero-byte object can be committed");
        const auto& zero = storage.get_bytes(empty, 1).wait();
        check(bool(zero) && zero.value().empty(),
              "zero-byte object reads as successful empty body");
        auto missing = key(context, "school/1/alice/never-written.bin");
        const auto& head = storage.head(missing).wait();
        check(bool(head) && !head.value(), "head reports absent object without invented metadata");
        check(bool(storage.delete_object(missing).wait()),
              "deleting an absent logical object is idempotent");
        auto read_options = ReadUrlOptions::create(context.memory_resource(), {30, 0});
        error(storage.get_read_url(object, read_options.value()).wait(),
              StorageErrorCode::Unsupported,
              "local file adapter explicitly cannot issue HTTP read URLs");
        for (int profile = 0; profile < 4; ++profile) {
            auto denied_owner = global.make_user_context();
            auto& denied = *denied_owner;
            if (profile != 0) {
                denied.with_active_root(profile == 1 ? "other" : "platform", profile == 2 ? 2 : 1);
            }
            denied.with_user_identifier(profile == 3 ? "fixture-bob" : "fixture-alice");
            denied.set_object_storage(global, provider);
            auto view =
                denied.object_storage("Check trusted native actor and root before catalog access");
            auto target = key(denied, "school/1/alice/control.bin");
            const auto before = counts.sql;
            error(view.value().get_bytes(target, 100).wait(),
                  StorageErrorCode::AccessDenied,
                  "missing/wrong root or actor denied");
            check(counts.sql == before, "authorization denial precedes catalog I/O");
        }
        auto foreign_key = key(context, "other/1/alice/wrong-prefix.bin");
        const auto before_scope = counts.sql;
        error(storage.head(foreign_key).wait(),
              StorageErrorCode::AccessDenied,
              "logical key prefix is checked independently of current actor");
        check(counts.sql == before_scope, "wrong logical key scope rejected before catalog lookup");
        for (int profile = 0; profile < 3; ++profile) {
            SourceControl control;
            auto target = key(context, "school/1/alice/rejected-input.bin");
            auto settings = options(context,
                                    profile == 0   ? original.size() + 1
                                    : profile == 1 ? original.size() - 1
                                                   : original.size());
            auto& operation = storage.put(
                target,
                source(context, control, profile == 2 ? Mode::Error : Mode::Bytes, original),
                settings);
            error(operation.wait(),
                  profile == 2 ? StorageErrorCode::Unavailable : StorageErrorCode::InvalidInput,
                  "wrong declared length or upstream failure cannot commit a catalog row");
            const auto& absent = storage.head(target).wait();
            check(bool(absent) && !absent.value(), "rejected input has no catalog entry");
            check(control.closed == 1 && counts.active == 0,
                  "rejected input closes source and staging descriptor exactly once");
        }
        std::vector<std::uint8_t> too_big(storage_demo::fixture_limit + 1, 0x51);
        auto oversized = key(context, "school/1/alice/oversized.bin");
        error(storage.put_bytes(oversized, too_big, options(context, too_big.size())).wait(),
              StorageErrorCode::TooLarge,
              "application 1 MiB limit rejects actual larger body below core 5 GiB limit");
        for (int profile = 0; profile < 4; ++profile) {
            SourceControl control;
            auto target = key(context, "school/1/alice/pending.bin");
            const auto created = counts.temporary_created, removed = counts.temporary_removed;
            auto& operation = storage.put(target,
                                          source(context, control, Mode::Pending, original),
                                          options(context, original.size()));
            if (profile == 0) {
                operation.cancel();
                check(control.polls == 0 && counts.temporary_created == created,
                      "lazy cancellation starts neither input polling nor physical staging");
            } else {
                check(operation.poll() == nullptr && counts.active == 1,
                      "Pending input retains one tracked staging descriptor");
                if (profile == 1) {
                    operation.cancel();
                } else if (profile == 2) {
                    provider.set_permission(false);
                    error(operation.wait(),
                          StorageErrorCode::AccessDenied,
                          "revocation is rechecked on resume before committing pending bytes");
                    provider.set_permission(true);
                } else {
                    control.ready = true;
                    check(bool(operation.wait()),
                          "Pending stream resumes and commits after source wake notification");
                    check(bool(storage.delete_object(target).wait()),
                          "completed pending control object explicitly deleted");
                }
                if (profile != 3) {
                    check(counts.temporary_removed == removed + 1,
                          "cancelled/revoked pending staging file removed");
                }
            }
            check(control.closed == 1 && counts.active == 0,
                  "pending terminal path quiesces source and staging resources");
        }
        SourceControl close_control;
        {
            auto closing_owner = global.make_user_context();
            auto& closing = *closing_owner;
            root_actor(closing);
            closing.set_object_storage(global, provider);
            auto closing_facade =
                closing.object_storage("Close Context with a pending synthetic upload");
            auto target = key(closing, "school/1/alice/close-pending.bin");
            auto& operation =
                closing_facade.value().put(target,
                                           source(closing, close_control, Mode::Pending, original),
                                           options(closing, original.size()));
            check(operation.poll() == nullptr && counts.active == 1,
                  "Context close control starts a pending physical upload");
        }
        check(
            close_control.closed == 1 && counts.active == 0,
            "Context destruction cancels pending source and closes staging before reclaiming memory");
        {
            auto closing_owner = global.make_user_context();
            auto& closing = *closing_owner;
            root_actor(closing);
            closing.set_object_storage(global, provider);
            auto closing_facade =
                closing.object_storage("Close Context with an unconsumed synthetic read");
            auto target = key(closing, "school/1/alice/control.bin");
            check(bool(closing_facade.value().get(target).wait()) && counts.active == 1,
                  "unconsumed content keeps a tracked read descriptor until Context close");
        }
        check(
            counts.active == 0,
            "Context destruction releases unconsumed read stream without dereferencing expired borrows");
        check(bool(storage.delete_object(object).wait()) &&
                  bool(storage.delete_object(empty).wait()),
              "explicit cleanup removes only owned successful control uploads");
        check(std::filesystem::is_empty(root / "objects"),
              "no orphan physical data or staging file remains after controls");
        check(counts.active == 0 && counts.opened == counts.closed && counts.cleanup_failures == 0,
              "all adapter descriptors close and all terminal cleanup operations succeed");
        std::cout << "PROVIDER_CONTROLS_OK checks=" << checks << " opened=" << counts.opened
                  << " closed=" << counts.closed << '\n';
        return 0;
    } catch (const std::exception& exception) {
        std::cerr << "PROVIDER_CONTROLS_FAILED " << exception.what() << '\n';
        return 1;
    }
}
