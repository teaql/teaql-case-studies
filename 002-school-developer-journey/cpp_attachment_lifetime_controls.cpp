#include <school_management_service.hpp>
#include <iostream>
#include <optional>
#include <stdexcept>

namespace domain = school_management_service;

void check(bool ok, const char* message) {
    if (!ok) {
        throw std::runtime_error(message);
    }
    std::cout << "PASS " << message << '\n';
}

const domain::School& load(teaql::UserContext& context) {
    auto Q = context.queries<domain::query_factory>();
    const auto& result = domain::require_value(
        Q.schools()
            .selectSelfFields()
            .withIdIs(1)
            .limit(1)
            .comment("Inspect School copy and edit ledger ownership")
            .purpose("Verify explicit Context copies without saving any mutation")
            .executeForOne(context)
            .wait());
    check(bool(result), "existing complete School loaded with bounded explicit intent");
    return *result;
}

void assign(teaql::UserContext& context, domain::School& school, std::string_view key) {
    const std::optional<teaql::String> text{std::in_place, key, context.memory_resource()};
    school.updateContractKey(text);
}

bool has(const domain::School& school, std::string_view key) {
    const auto value = domain::E::school(school).getContractKey().eval();
    return value && value->has_value() && **value == key;
}

bool staged(const domain::School& school, std::string_view expected) {
    const auto value = school.changedContractKey();
    if (!value) {
        return false;
    }
    const auto text = value->try_text();
    return text && *text == expected;
}

int main(int argc, char** argv) {
    try {
        check(argc == 2, "usage: copy_controls EXISTING_DATABASE");
        teaql::GlobalContext global;
        auto source_owner = global.make_user_context();
        auto& source = *source_owner;
        domain::configureRuntime(source, argv[1]);
        source.with_active_root("platform", 1).with_user_identifier("fixture-alice");
        const auto& existing = load(source);
        check(has(existing, "school/1/alice/contract-v3.pdf") &&
                  domain::E::school(existing).getVersion().unwrap() == 4,
              "original committed key and version precede every in-memory edit");
        auto& first = source.make<domain::School>(existing);
        auto& second = source.make<domain::School>(existing);
        assign(source, first, "school/1/alice/copy-first.pdf");
        check(staged(first, "school/1/alice/copy-first.pdf") &&
                  staged(second, "school/1/alice/copy-first.pdf") &&
                  staged(existing, "school/1/alice/copy-first.pdf"),
              "same-Context copies share the pending edit ledger with their source");
        auto target_owner = global.make_user_context();
        auto& target = *target_owner;
        domain::configureRuntime(target, argv[1]);
        target.with_active_root("platform", 1).with_user_identifier("fixture-alice");
        auto& detached = target.make<domain::School>(first);
        check(staged(detached, "school/1/alice/copy-first.pdf"),
              "explicit destination Context copy preserves currently staged scalar state");
        assign(source, second, "school/1/alice/copy-second.pdf");
        check(staged(first, "school/1/alice/copy-second.pdf") &&
                  staged(existing, "school/1/alice/copy-second.pdf"),
              "later same-Context edit is visible through every shared copy");
        check(staged(detached, "school/1/alice/copy-first.pdf"),
              "destination Context ledger is independent of later source edits");
        assign(target, detached, "school/1/alice/copy-detached.pdf");
        check(staged(first, "school/1/alice/copy-second.pdf") &&
                  staged(detached, "school/1/alice/copy-detached.pdf"),
              "destination-owned edit does not modify source Context ledger");
        check(domain::E::school(detached).getVersion().unwrap() == 4 &&
                  domain::E::school(existing).getVersion().unwrap() == 4,
              "staging edits alone does not advance either optimistic version");
        check(
            has(existing, "school/1/alice/contract-v3.pdf") &&
                has(detached, "school/1/alice/copy-detached.pdf") &&
                has(first, "school/1/alice/copy-first.pdf") &&
                has(second, "school/1/alice/copy-second.pdf"),
            "nullable E reads retain per-instance local values while changedContractKey exposes shared pending intent");
        for (const auto& entry :
             {std::pair{"existing", &existing},
              std::pair{"first", static_cast<const domain::School*>(&first)},
              std::pair{"second", static_cast<const domain::School*>(&second)},
              std::pair{"detached", static_cast<const domain::School*>(&detached)}}) {
            const auto local = domain::E::school(*entry.second).getContractKey().eval();
            const auto change = entry.second->changedContractKey();
            std::cout << "COPY_VIEW " << entry.first << " local=" << **local
                      << " pending=" << *change->try_text() << '\n';
        }
        auto independent_owner = global.make_user_context();
        auto& independent = *independent_owner;
        domain::configureRuntime(independent, argv[1]);
        independent.with_active_root("platform", 1).with_user_identifier("fixture-alice");
        check(has(load(independent), "school/1/alice/contract-v3.pdf"),
              "fresh independent request still loads committed key from SQLite");
        std::cout << "COPY_LEDGER_CONTROLS_OK_NO_SAVE\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "COPY_LEDGER_CONTROLS_FAILED " << error.what() << '\n';
        return 1;
    }
}
