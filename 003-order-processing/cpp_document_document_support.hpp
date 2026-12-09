#pragma once
#include <order_workflow_service.hpp>
#include <teaql/runtime/document_round_trip.hpp>
#include <teaql/runtime/round_trip_reference.hpp>
#include <teaql/runtime/transaction.hpp>
#include <teaql/provider_sqlite/provider.hpp>
#include <sqlite3.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <array>
#include <algorithm>
#include <cerrno>
#include <span>
#include <string.h>
#include <charconv>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <limits>
#include <memory>
#include <set>
#include <string>
#include <vector>

namespace document_demo {
using namespace teaql;
namespace domain = order_workflow_service;
inline constexpr std::string_view aggregate_type = "CustomerOrder", purpose = "edit-order";
inline constexpr std::string_view fingerprint =
    "sha256:17b7ddc05b28dd3e245522e9f5db3dca1128ab5228dd87d351bbbce6f433a883";

inline void ensure(bool ok) {
    if (!ok) {
        throw std::runtime_error("Document fixture I/O or internal invariant failed");
    }
}

inline void validate(bool ok) {
    if (!ok) {
        throw DocumentRoundTripError::validation_failed();
    }
}

inline void project(bool ok) {
    if (!ok) {
        throw DocumentRoundTripError::projection_violation();
    }
}

template <class T>
struct Ready {
    using allocator_type = Allocator;
    std::optional<T> value;

    Ready(std::allocator_arg_t, Allocator, T&& v) : value(std::move(v)) {}

    std::optional<T> poll(WakeSignal&) {
        auto v = std::move(value);
        value.reset();
        return v;
    }

    void finish_and_wait() noexcept {
        value.reset();
    }

    void cancel_and_wait() noexcept {
        value.reset();
    }
};

template <class T>
AsyncOperation<T>& ready(Memory memory, T value) {
    return make_operation<T, Ready<T>>(memory, std::move(value));
}

inline const Json::Object& object(const Json& j) {
    const auto* p = std::get_if<Json::Object>(&j.data);
    validate(p != nullptr);
    return *p;
}

inline const Json::Array& array(const Json& j) {
    const auto* p = std::get_if<Json::Array>(&j.data);
    validate(p != nullptr);
    return *p;
}

inline const Json& field(const Json& j, std::string_view name) {
    const auto& o = object(j);
    auto i = o.find(name);
    project(i != o.end());
    return i->second;
}

inline std::string_view text(const Json& j) {
    const auto* p = std::get_if<String>(&j.data);
    validate(p != nullptr);
    return *p;
}

inline bool is_null(const Json& j) {
    return std::holds_alternative<std::monostate>(j.data);
}

inline void exact(const Json& j, std::initializer_list<std::string_view> keys) {
    const auto& o = object(j);
    project(o.size() == keys.size());
    for (auto k : keys) {
        project(o.contains(k));
    }
}

inline std::int64_t integer(const Json& j) {
    auto s = text(j);
    std::int64_t v = 0;
    auto p = std::from_chars(s.data(), s.data() + s.size(), v);
    validate(p.ec == std::errc{} && p.ptr == s.data() + s.size() && std::to_string(v) == s);
    return v;
}

inline Json::Object& fields(Json& j) {
    return std::get<Json::Object>(j.data);
}

inline Json make_object(Memory r) {
    return Json(r, Json::Object(r));
}

inline void put(Json& j, std::string_view key, const Json& v) {
    auto r = j.memory_resource();
    fields(j).emplace(String(key, r), Json(r, v));
}

inline void put_text(Json& j, std::string_view key, std::string_view v) {
    auto r = j.memory_resource();
    fields(j).emplace(String(key, r), Json(r, v));
}

inline void put_long(Json& j, std::string_view key, std::int64_t v) {
    put_text(j, key, std::to_string(v));
}

inline std::string dump(const Json& j) {
    return std::string(j.dump(j.memory_resource()));
}

#include "strict_json.hpp"

inline Json parse(Memory r, std::string_view value) {
    auto j = Json::parse(r, value);
    validate(bool(j));
    CommandJsonBoundary(r, value).check();
    return std::move(*j);
}

class Statement {
    sqlite3_stmt* statement_ = nullptr;

public:
    Statement(sqlite3* db, const char* sql) {
        ensure(sqlite3_prepare_v2(db, sql, -1, &statement_, nullptr) == SQLITE_OK);
    }

    ~Statement() {
        if (statement_) {
            sqlite3_finalize(statement_);
        }
    }

    Statement(const Statement&) = delete;

    void bind(int n, std::string_view value) {
        ensure(value.size() <= 256000);
        ensure(sqlite3_bind_text(
                   statement_, n, value.data(), int(value.size()), SQLITE_TRANSIENT) == SQLITE_OK);
    }

    void bind(int n, std::int64_t value) {
        ensure(sqlite3_bind_int64(statement_, n, value) == SQLITE_OK);
    }

    bool next() {
        const auto rc = sqlite3_step(statement_);
        ensure(rc == SQLITE_ROW || rc == SQLITE_DONE);
        return rc == SQLITE_ROW;
    }

    std::int64_t number(int n) const {
        ensure(sqlite3_column_type(statement_, n) == SQLITE_INTEGER);
        return sqlite3_column_int64(statement_, n);
    }

    std::string string(int n) const {
        ensure(sqlite3_column_type(statement_, n) == SQLITE_TEXT);
        return std::string(reinterpret_cast<const char*>(sqlite3_column_text(statement_, n)),
                           std::size_t(sqlite3_column_bytes(statement_, n)));
    }
};

inline void sql(sqlite3* db, const char* text) {
    ensure(sqlite3_exec(db, text, nullptr, nullptr, nullptr) == SQLITE_OK);
}

struct ReadTransaction {
    sqlite3* db;
    bool done = false;

    explicit ReadTransaction(sqlite3* d) : db(d) {
        ensure(sqlite3_get_autocommit(db) == 1);
        sql(db, "BEGIN");
    }

    ~ReadTransaction() {
        if (!done) {
            sqlite3_exec(db, "ROLLBACK", nullptr, nullptr, nullptr);
        }
    }

    void commit() {
        sql(db, "COMMIT");
        done = true;
    }
};

inline std::int64_t milliseconds() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
               std::chrono::system_clock::now().time_since_epoch())
        .count();
}

inline void random_bytes(std::span<std::uint8_t> bytes) {
    std::size_t offset = 0;
    while (offset < bytes.size()) {
        const auto n = ::getrandom(bytes.data() + offset, bytes.size() - offset, 0);
        if (n < 0 && errno == EINTR) {
            continue;
        }
        ensure(n > 0);
        offset += std::size_t(n);
    }
}

inline std::string random_name() {
    std::array<std::uint8_t, 16> bytes{};
    random_bytes(bytes);
    std::string s;
    for (auto b : bytes) {
        s += "0123456789abcdef"[b >> 4];
        s += "0123456789abcdef"[b & 15];
    }
    return s;
}

inline void private_write(const std::filesystem::path& path, std::string_view bytes) {
    int fd = ::open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    ensure(fd >= 0);
    try {
        std::size_t offset = 0;
        while (offset < bytes.size()) {
            auto n = ::write(fd, bytes.data() + offset, bytes.size() - offset);
            if (n < 0 && errno == EINTR) {
                continue;
            }
            ensure(n > 0);
            offset += std::size_t(n);
        }
        ensure(::fsync(fd) == 0);
        ensure(::close(fd) == 0);
        fd = -1;
    } catch (...) {
        if (fd >= 0) {
            ::close(fd);
        }
        throw;
    }
}

inline std::string private_read(const std::filesystem::path& path, std::size_t maximum = 256000) {
    int fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    ensure(fd >= 0);

    struct stat info {};

    if (::fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) || (info.st_mode & 077) != 0 ||
        info.st_size < 0 || std::uint64_t(info.st_size) > maximum) {
        ::close(fd);
        throw std::runtime_error("Private fixture input mode or size invalid");
    }
    std::string bytes(std::size_t(info.st_size), '\0');
    std::size_t offset = 0;
    while (offset < bytes.size()) {
        auto n = ::read(fd, bytes.data() + offset, bytes.size() - offset);
        if (n < 0 && errno == EINTR) {
            continue;
        }
        if (n <= 0) {
            ::close(fd);
            throw std::runtime_error("Private fixture read failed");
        }
        offset += std::size_t(n);
    }
    ensure(::close(fd) == 0);
    return bytes;
}

inline Json wire(Memory r, const ContextualDocument& doc) {
    Json j = make_object(r);
    put_text(j, "businessId", doc.business_id);
    put_text(j, "documentToken", doc.document_token);
    put(j, "body", doc.body);
    return j;
}

inline Json wire(Memory r, const AcceptedContextualDocument& accepted) {
    Json j = wire(r, accepted.document);
    put_long(j, "previousRevision", accepted.previous_revision);
    put_long(j, "newRevision", accepted.new_revision);
    return j;
}

inline ContextualDocument document(Memory r, const Json& j) {
    return ContextualDocument(std::allocator_arg,
                              Allocator(r),
                              text(field(j, "businessId")),
                              text(field(j, "documentToken")),
                              field(j, "body"));
}

inline void create_application_schema(sqlite3* db) {
    sql(db,
        "CREATE TABLE document_permissions(subject TEXT NOT NULL,root_id INTEGER NOT NULL,buyer_reference TEXT NOT NULL,allowed INTEGER NOT NULL CHECK(allowed IN(0,1)),PRIMARY KEY(subject,root_id))");
    sql(db,
        "INSERT INTO document_permissions VALUES('fixture-alice',1,'BUYER-A',1),('fixture-bob',1,'BUYER-B',1)");
    sql(db,
        "CREATE TABLE document_commands(subject TEXT NOT NULL,root_id INTEGER NOT NULL,business_id TEXT NOT NULL,command_id TEXT NOT NULL,request_json TEXT NOT NULL,result_json TEXT NOT NULL,audit_reason TEXT NOT NULL,committed_at INTEGER NOT NULL,PRIMARY KEY(subject,root_id,business_id,command_id))");
}

inline std::string
permitted_buyer(const UserContext& ctx, sqlite3* db, const TrustedReferencePrincipal& principal) {
    auto root = ctx.require_active_root("commerce_platform");
    if (!root || root.value().get().id != principal.domain_root_id ||
        principal.domain_root_type != "commerce_platform" ||
        ctx.user_identifier() != std::optional<std::string_view>(principal.subject)) {
        throw DocumentRoundTripError::authorization_required();
    }
    if (principal.domain_root_id > std::uint64_t(std::numeric_limits<std::int64_t>::max())) {
        throw DocumentRoundTripError::authorization_required();
    }
    Statement q(
        db,
        "SELECT buyer_reference,allowed FROM document_permissions WHERE subject=? AND root_id=? LIMIT 1");
    q.bind(1, principal.subject);
    q.bind(2, std::int64_t(principal.domain_root_id));
    if (!q.next() || q.number(1) != 1) {
        throw DocumentRoundTripError::authorization_required();
    }
    return q.string(0);
}

class Authorization final : public ReferenceAuthorizationPolicy {
    UserContext& context_;
    Ref<SqliteConnection> connection_;

public:
    using allocator_type = Allocator;

    Authorization(std::allocator_arg_t,
                  Allocator,
                  UserContext& ctx,
                  Ref<SqliteConnection> connection)
        : context_(ctx), connection_(connection) {}

    ReferenceAuthorizationResult authorize(Memory r,
                                           const TrustedReferencePrincipal& principal,
                                           const ReferenceDocumentScope& scope,
                                           const ReferenceIdentity& identity) const override {
        try {
            auto* db = context_.get(connection_).native_handle();
            const auto buyer = permitted_buyer(context_, db, principal);
            if (scope.aggregate_type != aggregate_type || scope.purpose != purpose ||
                identity.id > std::uint64_t(std::numeric_limits<std::int64_t>::max()) ||
                scope.aggregate_id > std::uint64_t(std::numeric_limits<std::int64_t>::max())) {
                throw DocumentRoundTripError::authorization_required();
            }
            const char* query =
                identity.entity_type == aggregate_type
                    ? "SELECT id FROM customer_order_data WHERE id=? AND id=? AND commerce_platform=? AND buyer_reference=? AND version>0 LIMIT 1"
                : identity.entity_type == "OrderItem"
                    ? "SELECT item.id FROM order_item_data item JOIN customer_order_data parent ON parent.id=item.customer_order WHERE item.id=? AND parent.id=? AND parent.commerce_platform=? AND parent.buyer_reference=? AND parent.version>0 LIMIT 1"
                    : nullptr;
            if (!query) {
                throw DocumentRoundTripError::authorization_required();
            }
            Statement q(db, query);
            q.bind(1, std::int64_t(identity.id));
            q.bind(2, std::int64_t(scope.aggregate_id));
            q.bind(3, std::int64_t(principal.domain_root_id));
            q.bind(4, buyer);
            if (!q.next()) {
                throw DocumentRoundTripError::authorization_required();
            }
            return ReferenceAuthorizationResult::ok(r, {});
        } catch (const DocumentRoundTripError&) {
            return ReferenceAuthorizationResult::err(
                r, RoundTripReferenceError::authorization_required());
        } catch (...) {
            return ReferenceAuthorizationResult::err(r, RoundTripReferenceError::configuration());
        }
    }
};

inline void install_reference_runtime(UserContext& ctx,
                                      Ref<SqliteConnection> connection,
                                      const std::filesystem::path& private_dir,
                                      std::string_view current,
                                      std::span<const std::string_view> retained,
                                      std::string_view environment = "fixture") {
    auto r = ctx.memory_resource();
    Vector<ReferenceKey> keys(r);
    for (auto id : retained) {
        auto secret = private_read(private_dir / (std::string(id) + ".key"), 32);
        ensure(secret.size() == 32);
        keys.emplace_back(id,
                          detail::CryptoView(reinterpret_cast<const std::uint8_t*>(secret.data()),
                                             secret.size()));
        ::explicit_bzero(secret.data(), secret.size());
    }
    auto& provider =
        ctx.make<StaticReferenceKeyProvider>(current, std::span<const ReferenceKey>(keys));
    auto& authorization = ctx.make<Authorization>(ctx, connection);
    ResourceBorrow<const ReferenceKeyProvider> key_borrow(
        std::allocator_arg, Allocator(r), provider, detail::resource_arena(r));
    ResourceBorrow<const ReferenceAuthorizationPolicy> policy_borrow(
        std::allocator_arg, Allocator(r), authorization, detail::resource_arena(r));
    auto configured = ContextBoundReferenceRuntime::governed(r,
                                                             DeploymentProfile::Production,
                                                             "cpp-order-documents",
                                                             environment,
                                                             key_borrow,
                                                             policy_borrow);
    ensure(bool(configured));
    auto& runtime = ctx.make<ContextBoundReferenceRuntime>(std::move(configured.value()));
    runtime.with_nonce_source([] {
        detail::CryptoNonce nonce{};
        random_bytes(nonce);
        return nonce;
    });
    ctx.set_round_trip_reference_runtime(ctx, runtime);
}
}
