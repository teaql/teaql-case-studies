#include <school_management_service.hpp>
#include <teaql/runtime/event.hpp>
#include "file_store.hpp"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <vector>

namespace domain = school_management_service;
namespace fs = std::filesystem;
constexpr std::string_view contract1 = "school/1/alice/contract-v1.pdf";
constexpr std::string_view contract2 = "school/1/alice/contract-v2.pdf";
constexpr std::string_view contract3 = "school/1/alice/contract-v3.pdf";
constexpr std::string_view cover = "school/1/alice/cover.png";
constexpr std::string_view unused = "school/1/alice/stale-unused.pdf";

void check(bool condition, std::string_view message) {
    if (!condition) {
        throw std::runtime_error(std::string(message));
    }
    std::cout << "PASS " << message << '\n';
}

std::vector<std::uint8_t> input_bytes(const fs::path& path) {
    std::ifstream input(path, std::ios::binary);
    check(bool(input), "synthetic input file opens");
    std::vector<std::uint8_t> bytes{std::istreambuf_iterator<char>(input), {}};
    input.close();
    check(!bytes.empty() && bytes.size() <= storage_demo::fixture_limit,
          "bounded real input bytes");
    return bytes;
}

teaql::ObjectKey key(teaql::UserContext& user_context, std::string_view value) {
    auto created = teaql::ObjectKey::create(user_context.memory_resource(), value);
    check(bool(created), "logical storage key is valid");
    return std::move(created).value();
}

void upload(teaql::UserContext& user_context,
            const teaql::ObjectStorage& storage,
            std::string_view logical,
            const fs::path& input,
            std::string_view content_type) {
    auto bytes = input_bytes(input);
    auto object_key = key(user_context, logical);
    auto options = teaql::PutOptions::create(
        user_context.memory_resource(), bytes.size(), teaql::WriteMode::CreateOnly);
    check(bool(options), "typed put options accept exact declared byte count");
    options = options.value().with_content_type(content_type);
    check(bool(options), "explicit content type accepted");
    teaql::StorageMetadata metadata(user_context.memory_resource());
    metadata.emplace(teaql::String("fixture", user_context.memory_resource()),
                     teaql::String("synthetic", user_context.memory_resource()));
    options = options.value().with_metadata(metadata);
    check(bool(options), "explicit storage metadata accepted");
    const auto& result = storage.put_bytes(object_key, bytes, options.value()).wait();
    check(bool(result) && result.value().size == bytes.size() &&
              result.value().key.as_str() == logical,
          "actual uploaded file and returned metadata agree");
}

void retrieve(teaql::UserContext& user_context,
              const teaql::ObjectStorage& storage,
              std::string_view logical,
              const fs::path& input,
              std::string_view content_type) {
    auto expected = input_bytes(input);
    auto object_key = key(user_context, logical);
    const auto& bytes = storage.get_bytes(object_key, storage_demo::fixture_limit).wait();
    check(bool(bytes) && bytes.value().size() == expected.size() &&
              std::equal(
                  bytes.value().begin(), bytes.value().end(), expected.begin(), expected.end()),
          "real storage stream returns complete original bytes");
    const auto& metadata = storage.head(object_key).wait();
    check(bool(metadata) && metadata.value() && metadata.value()->size == expected.size() &&
              metadata.value()->content_type && *metadata.value()->content_type == content_type,
          "persisted type and size survive reopening");
    const auto field = metadata.value()->custom_metadata.find("fixture");
    check(field != metadata.value()->custom_metadata.end() && field->second == "synthetic",
          "custom storage metadata survives reopening");
}

void remove(teaql::UserContext& user_context,
            const teaql::ObjectStorage& storage,
            std::string_view logical) {
    auto object_key = key(user_context, logical);
    check(bool(storage.delete_object(object_key).wait()), "explicit object deletion succeeds");
    const auto& absent = storage.head(object_key).wait();
    check(bool(absent) && !absent.value(), "deleted object has absent metadata");
    const auto& missing = storage.get_bytes(object_key, storage_demo::fixture_limit).wait();
    check(!missing && missing.error().code == teaql::StorageErrorCode::NotFound,
          "deleted object bytes are not found");
}

const domain::School& load(teaql::UserContext& user_context) {
    auto Q = user_context.queries<domain::query_factory>();
    const auto& result = domain::require_value(
        Q.schools()
            .selectSelfFields()
            .withIdIs(1)
            .limit(1)
            .comment("Load the complete current School attachment state")
            .purpose("Preserve authoritative scalar state and original version before an edit")
            .executeForOne(user_context)
            .wait());
    check(bool(result), "persisted School exists");
    return *result;
}

void assign_contract(teaql::UserContext& user_context,
                     domain::School& school,
                     std::string_view value) {
    const std::optional<teaql::String> text{std::in_place, value, user_context.memory_resource()};
    school.updateContractKey(text);
}

void verify(const domain::School& school, std::string_view state) {
    auto E = domain::E::school(school);
    const auto version = state == "seed" ? 1 : state == "replace" ? 2 : state == "clear" ? 3 : 4;
    const auto wanted = state == "seed"                          ? contract1
                        : state == "replace" || state == "clear" ? contract2
                                                                 : contract3;
    check(E.getId().unwrap() == 1 && E.getVersion().unwrap() == version,
          "exact School identity and optimistic version");
    const auto contract = E.getContractKey().eval();
    check(contract && contract->has_value() && **contract == wanted,
          "only the stable logical contract key is persisted");
    if (version < 3) {
        const auto image = E.getCoverKey().eval();
        check(image && image->has_value() && **image == cover, "other attachment key is preserved");
    } else {
        check(E.getCoverKey().isNull(), "removed cover is loaded SQL NULL");
    }
    check(E.getName().unwrap() == "School attachment fixture" &&
              E.getAddress().unwrap() == "12 River Road, Springfield" &&
              E.getStudentCapacity().unwrap() == 800 && E.getActive().unwrap(),
          "original modeled business state remains intact");
}

class DeliveryFailure final : public teaql::SafeAuditEventSink {
public:
    using allocator_type = teaql::Allocator;

    DeliveryFailure(std::allocator_arg_t, teaql::Allocator) {}

    teaql::RuntimeHookResult on_safe_event(teaql::Memory memory,
                                           const teaql::UserContext&,
                                           const teaql::SafeAuditEvent& event) const override {
        if (event.entity == "School") {
            return teaql::RuntimeHookResult::err(
                memory,
                teaql::RuntimeError::event(memory, "Synthetic attachment audit delivery failure"));
        }
        return teaql::RuntimeHookResult::ok(memory, {});
    }
};

int main(int argc, char** argv) {
    try {
        check(argc == 5, "usage: attachment PHASE DATABASE STORE INPUT_DIRECTORY");
        const std::string phase = argv[1];
        const fs::path database = argv[2], store = argv[3], inputs = argv[4];
        const bool read = phase.starts_with("read-");
        const std::string state = read ? phase.substr(5) : phase;
        check(state == "seed" || state == "replace" || state == "clear" ||
                  state == "audit-failure" || state == "cleanup-old",
              "known attachment phase");
        if (phase == "seed") {
            storage_demo::FileStore::prepare(store);
        }
        storage_demo::Counts counts;
        teaql::GlobalContext global;
        auto& provider = global.make<storage_demo::FileStore>(store, counts);
        auto owner = global.make_user_context();
        auto& user_context = *owner;
        domain::configureRuntime(user_context, database.string());
        user_context.set_user_identifier("fixture-alice");
        if (phase == "seed") {
            domain::require_value(user_context.ensure_schema().wait());
        } else {
            user_context.with_active_root("platform", 1);
        }
        user_context.set_object_storage(global, provider);
        auto storage_result =
            user_context.object_storage("Transfer the authorized synthetic School attachments");
        check(bool(storage_result), "application supplies its explicit file-storage provider");
        const auto& storage = storage_result.value();
        if (phase == "seed") {
            upload(user_context, storage, contract1, inputs / "contract-v1.pdf", "application/pdf");
            upload(user_context, storage, cover, inputs / "cover.png", "image/png");
            auto Q = user_context.queries<domain::query_factory>();
            const auto& rows =
                domain::require_value(Q.schools()
                                          .limit(1)
                                          .comment("Check a fresh complete attachment fixture")
                                          .purpose("Preserve earlier attachment evidence")
                                          .executeForList(user_context)
                                          .wait());
            check(rows.len() == 0, "fresh business fixture");
            auto& school =
                Q.schools()
                    .comment("Create a complete School with two uploaded logical keys")
                    .purpose(
                        "Bind explicitly managed attachments to a real audited business record")
                    .newEntity(user_context);
            school.updatePlatformId(1);
            school.updateSchoolTypeToPrimary();
            school.updateName("School attachment fixture");
            school.updateAddress("12 River Road, Springfield");
            school.updateEstablishedDate(teaql::Date::parse("1995-09-01").value());
            school.updateStudentCapacity(800);
            school.updateActive(true);
            assign_contract(user_context, school, contract1);
            const std::optional<teaql::String> image{
                std::in_place, cover, user_context.memory_resource()};
            school.updateCoverKey(image);
            const auto& saved = domain::require_value(
                domain::AuditedSaveExt<domain::School>::save(
                    std::move(school).audit_as("Bind the two completed synthetic uploads"),
                    user_context)
                    .wait());
            verify(saved, "seed");
        } else if (read) {
            verify(load(user_context), state);
        } else if (phase == "cleanup-old") {
            verify(load(user_context), "audit-failure");
            remove(user_context, storage, contract1);
            remove(user_context, storage, contract2);
        } else {
            const auto& existing = load(user_context);
            verify(existing, phase == "replace" ? "seed" : phase == "clear" ? "replace" : "clear");
            auto& edited = user_context.make<domain::School>(existing);
            if (phase == "replace") {
                upload(user_context,
                       storage,
                       contract2,
                       inputs / "contract-v2.pdf",
                       "application/pdf");
                assign_contract(user_context, edited, contract2);
                // Same-Context model copies share a pending ledger. A genuinely
                // independent stale request must use its own Context and load.
                auto stale_owner = global.make_user_context();
                auto& stale_context = *stale_owner;
                domain::configureRuntime(stale_context, database.string());
                stale_context.with_active_root("platform", 1).with_user_identifier("fixture-alice");
                auto& stale = stale_context.make<domain::School>(load(stale_context));
                upload(
                    user_context, storage, unused, inputs / "contract-v3.pdf", "application/pdf");
                assign_contract(stale_context, stale, unused);
                const auto& saved =
                    domain::require_value(domain::AuditedSaveExt<domain::School>::save(
                                              std::move(edited).audit_as(
                                                  "Replace only the synthetic contract attachment"),
                                              user_context)
                                              .wait());
                verify(saved, "replace");
                const auto& conflict =
                    domain::AuditedSaveExt<domain::School>::save(
                        std::move(stale).audit_as("Reject the stale synthetic attachment edit"),
                        stale_context)
                        .wait();
                check(!conflict && conflict.error().kind() ==
                                       teaql::RuntimeError::Kind::OptimisticLockConflict,
                      "stale business save conflicts without changing the committed key");
                verify(load(user_context), "replace");
                remove(user_context, storage, unused);
            } else if (phase == "clear") {
                edited.updateCoverKey(std::nullopt);
                const auto& saved = domain::require_value(
                    domain::AuditedSaveExt<domain::School>::save(
                        std::move(edited).audit_as(
                            "Remove the synthetic cover reference before deleting bytes"),
                        user_context)
                        .wait());
                verify(saved, "clear");
                remove(user_context, storage, cover);
            } else {
                upload(user_context,
                       storage,
                       contract3,
                       inputs / "contract-v3.pdf",
                       "application/pdf");
                assign_contract(user_context, edited, contract3);
                auto& sink = user_context.make<DeliveryFailure>();
                user_context.set_custom_event_sink(user_context, sink);
                const auto& committed =
                    domain::AuditedSaveExt<domain::School>::save(
                        std::move(edited).audit_as(
                            "Preserve a referenced upload after committed delivery failure"),
                        user_context)
                        .wait();
                check(!committed &&
                          committed.error().kind() == teaql::RuntimeError::Kind::AuditAfterCommit,
                      "audit delivery failure is explicitly after business commit");
                // Retain the upload and reconcile by a new read; do not delete or
                // blindly repeat a mutation which has already committed.
                verify(load(user_context), "audit-failure");
            }
        }
        const auto current = state == "seed"                          ? contract1
                             : state == "replace" || state == "clear" ? contract2
                                                                      : contract3;
        retrieve(user_context,
                 storage,
                 current,
                 inputs / (state == "seed"                          ? "contract-v1.pdf"
                           : state == "replace" || state == "clear" ? "contract-v2.pdf"
                                                                    : "contract-v3.pdf"),
                 "application/pdf");
        if (state == "seed" || state == "replace") {
            retrieve(user_context, storage, cover, inputs / "cover.png", "image/png");
        }
        check(counts.active == 0 && counts.opened == counts.closed && counts.cleanup_failures == 0,
              "all adapter streaming/staging handles close and cleanup succeeds");
        std::cout << "ATTACHMENT_WORKFLOW_OK " << phase << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "ATTACHMENT_WORKFLOW_FAILED " << error.what() << '\n';
        return 1;
    }
}
