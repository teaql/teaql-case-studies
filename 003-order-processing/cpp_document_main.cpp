#include "document_service.hpp"
#include <teaql/runtime/event.hpp>
#include <iostream>

namespace demo = document_demo;
namespace domain = order_workflow_service;

void check(bool ok, std::string_view label) {
    demo::ensure(ok);
    std::cout << "PASS " << label << '\n';
}

constexpr std::array<std::string_view, 3> numbers{
    "ORD-2026-1001", "ORD-2026-1002", "ORD-2026-1003"};

// The complete original fixture seeder is supplied from its immutable example.
void seed(teaql::UserContext& user_context) {
    auto Q = user_context.queries<domain::query_factory>();
    const auto& before =
        domain::require_value(Q.customerOrders()
                                  .limit(10)
                                  .comment("Check the clean Order fixture database")
                                  .purpose("Prevent duplicate order seeding")
                                  .executeForList(user_context)
                                  .wait());
    check(before.len() == 0, "clean Order business database");
    for (std::size_t index = 0; index < numbers.size(); ++index) {
        auto& order = Q.customerOrders()
                          .comment("Construct a retained Order fixture root")
                          .purpose("Prepare an audited business order")
                          .newEntity(user_context);
        order.updateCommercePlatformId(1);
        order.updateOrderStatusToDraft();
        order.updateOrderNumber(numbers[index]);
        order.updateBuyerReference("BUYER-A");
        order.updateCurrencyCode("USD");
        order.updateTotalMinor(3850);
        if (index == 1) {
            order.updateOrderNote(std::nullopt);
        } else {
            order.updateOrderNote(
                std::optional<teaql::String>(std::in_place,
                                             index == 0 ? "Leave at reception" : "",
                                             user_context.memory_resource()));
        }
        const auto& saved = domain::require_value(
            domain::AuditedSaveExt<domain::CustomerOrder>::save(
                std::move(order).audit_as("Seed one retained Order root"), user_context)
                .wait());
        const auto id = domain::E::customerOrder(saved).getId().unwrap();
        check(id > 0, "positive Order ID in its own entity scope");
        for (int item_index = 0; item_index < 2; ++item_index) {
            auto& item = Q.orderItems()
                             .comment("Construct the retained notebook or pen line")
                             .purpose("Seed an explicit child under the saved order")
                             .newEntity(user_context);
            item.updateCustomerOrderId(id);
            item.updateSkuCode(item_index == 0 ? "SKU-NOTEBOOK" : "SKU-PEN");
            item.updateProductName(item_index == 0 ? "Notebook" : "Pen");
            item.updateQuantity(item_index == 0 ? 2 : 3);
            item.updateUnitPriceMinor(item_index == 0 ? 1250 : 450);
            item.updateLineTotalMinor(item_index == 0 ? 2500 : 1350);
            domain::require_value(
                domain::AuditedSaveExt<domain::OrderItem>::save(
                    std::move(item).audit_as("Seed one retained Order line"), user_context)
                    .wait());
        }
    }
}

class AuditFailure final : public teaql::SafeAuditEventSink {
public:
    using allocator_type = teaql::Allocator;

    AuditFailure(std::allocator_arg_t, teaql::Allocator) {}

    teaql::RuntimeHookResult on_safe_event(teaql::Memory r,
                                           const teaql::UserContext&,
                                           const teaql::SafeAuditEvent& event) const override {
        if (event.entity == "CustomerOrder") {
            return teaql::RuntimeHookResult::err(
                r, teaql::RuntimeError::event(r, "Synthetic document audit delivery failure"));
        }
        return teaql::RuntimeHookResult::ok(r, {});
    }
};

void keygen(const std::filesystem::path& directory, std::string_view id) {
    demo::ensure(
        !id.empty() && id.size() <= 32 &&
        id.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") ==
            std::string_view::npos);
    std::array<std::uint8_t, 32> bytes{};
    demo::random_bytes(bytes);
    demo::private_write(
        directory / (std::string(id) + ".key"),
        std::string_view(reinterpret_cast<const char*>(bytes.data()), bytes.size()));
    ::explicit_bzero(bytes.data(), bytes.size());
}

int main(int argc, char** argv) {
    try {
        demo::ensure(argc >= 4);
        const std::string mode = argv[1];
        const std::filesystem::path database = argv[2], directory = argv[3];

        struct stat directory_info {};

        demo::ensure(::lstat(directory.c_str(), &directory_info) == 0 &&
                     S_ISDIR(directory_info.st_mode) && (directory_info.st_mode & 077) == 0);
        if (mode == "keygen") {
            demo::ensure(argc == 5);
            keygen(directory, argv[4]);
            std::cout << "DOCUMENT_KEY_CREATED\n";
            return 0;
        }
        if (mode == "init") {
            demo::private_write(database, {});
        }
        teaql::GlobalContext global;
        auto owner = global.make_user_context();
        auto& user_context = *owner;
        auto connection =
            user_context.make_resource_ref<teaql::SqliteConnection>(database.string());
        domain::require_value(domain::serviceRuntimeFromConnection(user_context, connection));
        auto* native = user_context.get(connection).native_handle();
        demo::ensure(sqlite3_busy_timeout(native, 5000) == SQLITE_OK);
        if (mode == "init") {
            domain::require_value(user_context.ensure_schema().wait());
            user_context.with_user_identifier("fixture-alice");
            seed(user_context);
            demo::create_application_schema(native);
            keygen(directory, "v1");
            std::cout << "DOCUMENT_FIXTURE_INITIALIZED\n";
            return 0;
        }
        if (mode == "permission") {
            demo::ensure(argc == 5 && (std::string_view(argv[4]) == "allow" ||
                                       std::string_view(argv[4]) == "deny"));
            demo::Statement q(
                native,
                "UPDATE document_permissions SET allowed=? WHERE subject='fixture-alice' AND root_id=1");
            q.bind(1, std::string_view(argv[4]) == "allow" ? std::int64_t(1) : std::int64_t(0));
            demo::ensure(!q.next() && sqlite3_changes(native) == 1);
            std::cout << "DOCUMENT_PERMISSION_UPDATED\n";
            return 0;
        }
        demo::ensure((mode == "open" || mode == "accept") && argc >= 6 && argc <= 11);
        const std::string_view actor = argc > 6 ? argv[6] : "fixture-alice";
        const auto root = argc > 7 ? std::stoull(argv[7]) : 1;
        const std::string_view control = argc > 8 ? argv[8] : (mode == "open" ? "300" : "none"),
                               keyset = argc > 9 ? argv[9] : "v1",
                               environment = argc > 10 ? argv[10] : "fixture";
        user_context.with_active_root("commerce_platform", root).with_user_identifier(actor);
        auto principal = teaql::TrustedReferencePrincipal::create(
            user_context.memory_resource(), "fixture-auth", actor, "commerce_platform", root);
        demo::ensure(bool(principal));
        user_context.set_trusted_reference_principal(principal.value());
        std::vector<std::string> key_names;
        std::size_t offset = 0;
        while (offset <= keyset.size()) {
            auto end = keyset.find('+', offset);
            auto name = keyset.substr(
                offset, end == std::string_view::npos ? keyset.size() - offset : end - offset);
            demo::ensure(!name.empty() && name.size() <= 32 &&
                         name.find_first_not_of(
                             "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") ==
                             std::string_view::npos);
            key_names.emplace_back(name);
            if (end == std::string_view::npos) {
                break;
            }
            offset = end + 1;
        }
        std::vector<std::string_view> ids;
        for (const auto& name : key_names) {
            ids.emplace_back(name);
        }
        demo::install_reference_runtime(
            user_context, connection, directory, ids[0], ids, environment);
        auto& service = user_context.make<demo::DocumentService>(
            user_context, connection, control == "rollback");
        user_context.set_context_bound_document_service(user_context, service);
        if (control == "audit") {
            auto& sink = user_context.make<AuditFailure>();
            user_context.set_custom_event_sink(user_context, sink);
        }
        if (mode == "open") {
            auto request = teaql::DocumentOpenRequest::create(
                user_context.memory_resource(),
                demo::aggregate_type,
                argv[4],
                demo::purpose,
                teaql::ReferenceLifetime(std::stoull(std::string(control)), 0));
            demo::ensure(bool(request));
            const auto& result = user_context.open_document(std::move(request.value())).wait();
            if (!result) {
                std::cout << "DOCUMENT_OUTCOME " << result.error().code() << '\n';
                return 2;
            }
            demo::private_write(
                argv[5], demo::dump(demo::wire(user_context.memory_resource(), result.value())));
            std::cout << "DOCUMENT_OUTCOME OPEN_SUCCESS\n";
            return 0;
        }
        const auto request_json =
            demo::parse(user_context.memory_resource(), demo::private_read(argv[4]));
        demo::exact(request_json, {"businessId", "documentToken", "commandId", "body"});
        teaql::SubmittedContextualDocument submitted(
            std::allocator_arg,
            teaql::Allocator(user_context.memory_resource()),
            demo::text(demo::field(request_json, "businessId")),
            demo::text(demo::field(request_json, "documentToken")),
            demo::text(demo::field(request_json, "commandId")),
            demo::field(request_json, "body"));
        auto request = teaql::DocumentAcceptRequest::create(
            user_context.memory_resource(), demo::aggregate_type, demo::purpose, submitted);
        demo::ensure(bool(request));
        const auto& result = user_context.accept_document(std::move(request.value())).wait();
        if (!result) {
            std::cout << "DOCUMENT_OUTCOME " << result.error().code() << '\n';
            if (service.committed_audit_failed) {
                std::cout << "DOCUMENT_UNDERLYING AUDIT_AFTER_COMMIT\n";
            }
            return 2;
        }
        if (control == "drop") {
            std::cout << "DOCUMENT_OUTCOME RESPONSE_LOST_AFTER_COMMIT\n";
            return 10;
        }
        demo::private_write(argv[5],
                            demo::dump(demo::wire(user_context.memory_resource(), result.value())));
        std::cout << "DOCUMENT_OUTCOME " << (service.replayed ? "REPLAY_SUCCESS" : "ACCEPT_SUCCESS")
                  << " revision=" << result.value().new_revision << '\n';
        return 0;
    } catch (const teaql::DocumentRoundTripError& error) {
        std::cout << "DOCUMENT_OUTCOME " << error.code() << '\n';
        return 2;
    } catch (...) {
        std::cerr << "DOCUMENT_OUTCOME ROUND_TRIP_REFERENCE_CONFIGURATION_INVALID\n";
        return 1;
    }
}
