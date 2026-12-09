#pragma once
#include "document_support.hpp"
#include <map>

namespace document_demo {
struct State {
    const domain::CustomerOrder* root = nullptr;
    std::vector<const domain::OrderItem*> lines;
};

inline constexpr std::array<std::string_view, 4> root_fields{
    "orderNumber", "currencyCode", "totalMinor", "orderNote"};
inline constexpr std::array<std::string_view, 5> line_fields{
    "skuCode", "productName", "quantity", "unitPriceMinor", "lineTotalMinor"};
inline constexpr std::array<std::string_view, 1> root_writable{"orderNote"},
    line_writable{"quantity"};
inline constexpr std::array<DocumentMutationKind, 1> root_mutations{DocumentMutationKind::Update};
inline constexpr std::array<DocumentMutationKind, 2> line_mutations{
    DocumentMutationKind::Update, DocumentMutationKind::RemoveChild};

template <class Fields, std::size_t N>
bool same_fields(const Fields& fields, const std::array<std::string_view, N>& wanted) {
    return fields.size() == N && std::all_of(wanted.begin(), wanted.end(), [&](auto s) {
               return fields.contains(s);
           });
}

template <std::size_t N>
bool same_mutations(const DocumentMutationKinds& fields,
                    const std::array<DocumentMutationKind, N>& wanted) {
    return fields.size() == N && std::all_of(wanted.begin(), wanted.end(), [&](auto s) {
               return fields.contains(s);
           });
}

class DocumentService final : public ContextBoundDocumentService {
    using BoundScope = TransactionScope<domain::ServiceRuntimeExecutor>;
    UserContext& context_;
    Memory memory_;
    mutable domain::query_factory factory_;
    Ref<SqliteConnection> connection_;
    bool force_rollback_;

    sqlite3* database() const {
        return context_.get(connection_).native_handle();
    }

    void frame(const UserContext& ctx) const {
        if (&ctx != &context_ || ctx.memory_resource() != memory_) {
            throw DocumentRoundTripError::configuration();
        }
    }

    template <class T, class Request>
    const SmartList<T>&
    fetch(Request request, const BoundScope* scope, std::string_view purpose) const {
        if (!scope) {
            return domain::require_value(request.purpose(purpose).executeForList(context_).wait());
        }
        auto selection = std::move(request).intoQuery();
        PurposedSelectQuery query(std::allocator_arg, Allocator(memory_), selection, purpose);
        auto service = scope->entity_data_service(context_.entity_descriptor<T>().name);
        ensure(bool(service));
        return domain::require_value(
            service.value().get().template fetch_entities<T>(query).wait());
    }

    State load(std::string_view business,
               const TrustedReferencePrincipal& principal,
               const BoundScope* scope = nullptr) const {
        const auto buyer = permitted_buyer(context_, database(), principal);
        const auto& roots = fetch<domain::CustomerOrder>(
            factory_.customerOrders()
                .selectSelfFields()
                .withOrderNumberIs(business)
                .withCommercePlatformIs(principal.domain_root_id)
                .withBuyerReferenceIs(buyer)
                .limit(2)
                .comment("Load the complete authorized Order document root"),
            scope,
            "Use authoritative state and version instead of client identifiers");
        if (roots.len() == 0) {
            throw DocumentRoundTripError::not_found();
        }
        validate(roots.len() == 1);
        const auto& found = roots[0];
        const auto id = domain::E::customerOrder(found).getId().unwrap();
        auto parent = factory_.customerOrders()
                          .withIdIs(id)
                          .withCommercePlatformIs(principal.domain_root_id)
                          .withBuyerReferenceIs(buyer);
        const auto& lines = fetch<domain::OrderItem>(
            factory_.orderItems()
                .selectSelfFields()
                .withCustomerOrderIs(id)
                .withCustomerOrder(std::move(parent))
                .orderByIdAsc()
                .limit(11)
                .comment("Load complete authorized Order lines with an overflow sentinel"),
            scope,
            "Protect a complete ten-line document projection without silently truncating rows");
        validate(lines.len() <= 10);
        State state;
        state.root = &found;
        for (std::size_t i = 0; i < lines.len(); ++i) {
            state.lines.push_back(&lines[i]);
        }
        return state;
    }

    ContextualDocument
    issue(const State& state, std::string_view business, ReferenceLifetime lifetime) const {
        const auto E = domain::E::customerOrder(*state.root);
        const auto id = E.getId().unwrap();
        const auto revision = E.getVersion().unwrap();
        auto aggregate = ReferenceIdentity::create(memory_, aggregate_type, id, revision);
        ensure(bool(aggregate));
        auto scope = ReferenceDocumentScope::create(
            memory_, random_name(), purpose, aggregate_type, id, revision);
        ensure(bool(scope));
        Vector<DocumentEntitySnapshot> entities(memory_);
        Vector<DocumentRelationSnapshot> relations(memory_);
        auto root = DocumentEntitySnapshot::create(
            memory_, "order", aggregate.value(), root_fields, root_writable, root_mutations);
        ensure(bool(root));
        entities.emplace_back(std::move(root.value()));
        Json body = make_object(memory_);
        put_text(body, "orderNumber", E.getOrderNumber().unwrap());
        put_text(body, "currencyCode", E.getCurrencyCode().unwrap());
        put_long(body, "totalMinor", E.getTotalMinor().unwrap());
        const auto note = E.getOrderNote().eval();
        ensure(bool(note));
        if (note->has_value()) {
            put_text(body, "orderNote", **note);
        } else {
            put(body, "orderNote", Json(memory_));
        }
        Json::Array rows(memory_);
        std::vector<std::string> names;
        names.reserve(state.lines.size());
        for (const auto* line : state.lines) {
            const auto L = domain::E::orderItem(*line);
            names.push_back("item-" + random_name());
            auto identity = ReferenceIdentity::create(
                memory_, "OrderItem", L.getId().unwrap(), L.getVersion().unwrap());
            ensure(bool(identity));
            auto entity = DocumentEntitySnapshot::create(memory_,
                                                         names.back(),
                                                         identity.value(),
                                                         line_fields,
                                                         line_writable,
                                                         line_mutations);
            ensure(bool(entity));
            entities.emplace_back(std::move(entity.value()));
            Json row = make_object(memory_);
            put_text(row, "rowKey", names.back());
            put_text(row, "skuCode", L.getSkuCode().unwrap());
            put_text(row, "productName", L.getProductName().unwrap());
            put_long(row, "quantity", L.getQuantity().unwrap());
            put_long(row, "unitPriceMinor", L.getUnitPriceMinor().unwrap());
            put_long(row, "lineTotalMinor", L.getLineTotalMinor().unwrap());
            rows.emplace_back(std::move(row));
        }
        put(body, "lines", Json(memory_, rows));
        put(body, "removedRowKeys", Json(memory_, Json::Array(memory_)));
        std::vector<std::string_view> keys;
        for (const auto& name : names) {
            keys.emplace_back(name);
        }
        auto relation = DocumentRelationSnapshot::create(
            memory_, "lines", keys, DocumentRelationCompleteness::Complete, true, line_mutations);
        ensure(bool(relation));
        relations.emplace_back(std::move(relation.value()));
        auto snapshot = DocumentSnapshot::create(
            memory_, fingerprint, business, scope.value(), aggregate.value(), entities, relations);
        ensure(bool(snapshot));
        auto token = context_.issue_document_snapshot(snapshot.value(), lifetime);
        if (!token) {
            throw token.error();
        }
        return ContextualDocument(
            std::allocator_arg, Allocator(memory_), business, token.value(), body);
    }

    void metadata(const State& state,
                  const DocumentSnapshot& snapshot,
                  std::string_view business) const {
        project(snapshot.model_fingerprint == fingerprint && snapshot.business_id == business &&
                snapshot.scope.purpose == purpose &&
                snapshot.scope.aggregate_type == aggregate_type);
        const auto R = domain::E::customerOrder(*state.root);
        if (snapshot.aggregate.id != R.getId().unwrap() ||
            snapshot.aggregate.version != R.getVersion().unwrap()) {
            throw DocumentRoundTripError::revision_conflict();
        }
        project(snapshot.aggregate.entity_type == aggregate_type &&
                snapshot.scope.aggregate_id == snapshot.aggregate.id &&
                snapshot.scope.aggregate_revision == snapshot.aggregate.version);
        const auto* root = snapshot.entity("order");
        project(root && root->identity == snapshot.aggregate &&
                same_fields(root->loaded_fields, root_fields) &&
                same_fields(root->writable_fields, root_writable) &&
                same_mutations(root->allowed_mutations, root_mutations));
        const auto* relation = snapshot.relation("lines");
        project(snapshot.relations.size() == 1 && relation &&
                relation->completeness == DocumentRelationCompleteness::Complete &&
                relation->writable && same_mutations(relation->allowed_mutations, line_mutations));
        if (relation->row_keys.size() != state.lines.size() ||
            snapshot.entities.size() != state.lines.size() + 1) {
            throw DocumentRoundTripError::revision_conflict();
        }
        std::set<std::uint64_t> unique;
        for (std::size_t i = 0; i < state.lines.size(); ++i) {
            const auto* entity = snapshot.entity(relation->row_keys[i]);
            project(entity && entity->identity.entity_type == "OrderItem" &&
                    same_fields(entity->loaded_fields, line_fields) &&
                    same_fields(entity->writable_fields, line_writable) &&
                    same_mutations(entity->allowed_mutations, line_mutations));
            const auto E = domain::E::orderItem(*state.lines[i]);
            if (entity->identity.id != E.getId().unwrap() ||
                entity->identity.version != E.getVersion().unwrap()) {
                throw DocumentRoundTripError::revision_conflict();
            }
            project(unique.insert(entity->identity.id).second);
        }
    }

    struct Edit {
        const domain::OrderItem* original;
        std::int64_t quantity;
        bool remove;
    };

    struct Plan {
        std::vector<Edit> edits;
        std::optional<std::string> note;
        bool note_changed = false;
        bool changed = false;
        std::int64_t total = 0;
    };

    Plan plan(const State& state, const DocumentSnapshot& snapshot, const Json& body) const {
        exact(
            body,
            {"orderNumber", "currencyCode", "totalMinor", "orderNote", "lines", "removedRowKeys"});
        const auto E = domain::E::customerOrder(*state.root);
        project(text(field(body, "orderNumber")) == E.getOrderNumber().unwrap() &&
                text(field(body, "currencyCode")) == E.getCurrencyCode().unwrap() &&
                integer(field(body, "totalMinor")) == E.getTotalMinor().unwrap());
        Plan result;
        const auto& note = field(body, "orderNote");
        if (!is_null(note)) {
            result.note = std::string(text(note));
        }
        const auto current_note = E.getOrderNote().eval();
        ensure(bool(current_note));
        result.note_changed =
            result.note.has_value() != current_note->has_value() ||
            (result.note && std::string_view(*result.note) != std::string_view(**current_note));
        result.changed = result.note_changed;
        std::set<std::string> removed;
        for (const auto& value : array(field(body, "removedRowKeys"))) {
            project(removed.insert(std::string(text(value))).second);
        }
        std::map<std::string, const Json*> rows;
        std::vector<std::string> input_order;
        for (const auto& row : array(field(body, "lines"))) {
            exact(row,
                  {"rowKey",
                   "skuCode",
                   "productName",
                   "quantity",
                   "unitPriceMinor",
                   "lineTotalMinor"});
            auto name = std::string(text(field(row, "rowKey")));
            project(rows.emplace(name, &row).second);
            input_order.push_back(name);
        }
        const auto* relation = snapshot.relation("lines");
        ensure(relation != nullptr);
        project(rows.size() + removed.size() == relation->row_keys.size());
        std::vector<std::string> expected_order;
        for (std::size_t i = 0; i < state.lines.size(); ++i) {
            const auto name = std::string(relation->row_keys[i]);
            const auto L = domain::E::orderItem(*state.lines[i]);
            if (removed.contains(name)) {
                project(!rows.contains(name));
                result.edits.push_back({state.lines[i], 0, true});
                result.changed = true;
                continue;
            }
            auto found = rows.find(name);
            project(found != rows.end());
            expected_order.push_back(name);
            const auto& row = *found->second;
            project(text(field(row, "skuCode")) == L.getSkuCode().unwrap() &&
                    text(field(row, "productName")) == L.getProductName().unwrap() &&
                    integer(field(row, "unitPriceMinor")) == L.getUnitPriceMinor().unwrap() &&
                    integer(field(row, "lineTotalMinor")) == L.getLineTotalMinor().unwrap());
            const auto quantity = integer(field(row, "quantity")),
                       price = L.getUnitPriceMinor().unwrap();
            validate(quantity > 0 && price >= 0 &&
                     (price == 0 || quantity <= std::numeric_limits<std::int64_t>::max() / price));
            const auto amount = quantity * price;
            validate(result.total <= std::numeric_limits<std::int64_t>::max() - amount);
            result.total += amount;
            if (quantity != L.getQuantity().unwrap()) {
                result.edits.push_back({state.lines[i], quantity, false});
                result.changed = true;
            }
        }
        project(input_order == expected_order);
        return result;
    }

    std::optional<AcceptedContextualDocument> replay(const TrustedReferencePrincipal& principal,
                                                     const SubmittedContextualDocument& submission,
                                                     std::string_view request,
                                                     const State& state) const {
        Statement q(
            database(),
            "SELECT request_json,result_json FROM document_commands WHERE subject=? AND root_id=? AND business_id=? AND command_id=? LIMIT 1");
        q.bind(1, principal.subject);
        q.bind(2, std::int64_t(principal.domain_root_id));
        q.bind(3, submission.business_id);
        q.bind(4, submission.command_id);
        if (!q.next()) {
            return {};
        }
        validate(q.string(0) == request);
        auto saved = parse(memory_, q.string(1));
        exact(saved, {"businessId", "documentToken", "body", "previousRevision", "newRevision"});
        ensure(text(field(saved, "businessId")) == submission.business_id);
        const auto previous = integer(field(saved, "previousRevision")),
                   next = integer(field(saved, "newRevision"));
        ensure(previous > 0 && next >= previous && next <= previous + 1 &&
               domain::E::customerOrder(*state.root).getVersion().unwrap() >= next);
        auto doc = document(memory_, saved);
        auto identity = ReferenceIdentity::create(
            memory_, aggregate_type, domain::E::customerOrder(*state.root).getId().unwrap(), next);
        ensure(bool(identity));
        Vector<ReferenceIdentity> changed(memory_);
        if (next != previous) {
            changed.emplace_back(std::move(identity.value()));
        }
        return AcceptedContextualDocument(std::allocator_arg,
                                          Allocator(memory_),
                                          doc,
                                          previous,
                                          next,
                                          std::span<const ReferenceIdentity>(changed));
    }

    void journal(const TrustedReferencePrincipal& principal,
                 const SubmittedContextualDocument& request,
                 std::string_view canonical,
                 const AcceptedContextualDocument& result) const {
        ensure(sqlite3_get_autocommit(database()) == 0);
        Statement q(database(), "INSERT INTO document_commands VALUES(?,?,?,?,?,?,?,?)");
        q.bind(1, principal.subject);
        q.bind(2, std::int64_t(principal.domain_root_id));
        q.bind(3, request.business_id);
        q.bind(4, request.command_id);
        q.bind(5, canonical);
        const auto encoded = dump(wire(memory_, result));
        q.bind(6, encoded);
        q.bind(7, "Apply or confirm an authorized Order document command");
        q.bind(8, milliseconds());
        ensure(!q.next());
    }

public:
    using allocator_type = Allocator;
    mutable bool replayed = false;
    mutable bool committed_audit_failed = false;

    DocumentService(std::allocator_arg_t,
                    Allocator a,
                    UserContext& ctx,
                    Ref<SqliteConnection> connection,
                    bool force_rollback = false)
        : context_(ctx), memory_(a.resource()), factory_(ctx.queries<domain::query_factory>()),
          connection_(connection), force_rollback_(force_rollback) {}

    AsyncOperation<DocumentResult<ContextualDocument>>&
    open_document(const UserContext& ctx,
                  const TrustedReferencePrincipal& principal,
                  DocumentOpenRequest request) const override {
        using Output = DocumentResult<ContextualDocument>;
        try {
            frame(ctx);
            if (request.aggregate_type != aggregate_type || request.purpose != purpose) {
                throw DocumentRoundTripError::scope_mismatch();
            }
            validate(request.lifetime.seconds > 0 && request.lifetime.seconds <= 3600 &&
                     request.lifetime.nanoseconds == 0);
            ReadTransaction tx(database());
            const auto state = load(request.business_id, principal);
            auto doc = issue(state, request.business_id, request.lifetime);
            tx.commit();
            return ready(memory_, Output::ok(memory_, std::move(doc)));
        } catch (const DocumentRoundTripError& e) {
            return ready(memory_, Output::err(memory_, e));
        } catch (...) {
            return ready(memory_, Output::err(memory_, DocumentRoundTripError::configuration()));
        }
    }

    AsyncOperation<DocumentResult<AcceptedContextualDocument>>&
    accept_document(const UserContext& ctx,
                    const TrustedReferencePrincipal& principal,
                    DocumentAcceptRequest request) const override {
        using Output = DocumentResult<AcceptedContextualDocument>;
        using RuntimeOutput = Result<AcceptedContextualDocument, RuntimeError>;
        using Scope = TransactionScope<domain::ServiceRuntimeExecutor>;
        try {
            frame(ctx);
            if (request.expected_aggregate_type != aggregate_type || request.purpose != purpose) {
                throw DocumentRoundTripError::scope_mismatch();
            }
            validate(!request.submitted.command_id.empty() &&
                     request.submitted.command_id.size() <= 64 &&
                     request.submitted.command_id.find_first_not_of(
                         "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") ==
                         String::npos);
            auto verified = ctx.consume_document_snapshot(
                request.submitted.document_token, request.expected_aggregate_type, request.purpose);
            if (!verified) {
                throw verified.error();
            }
            project(verified.value().snapshot.business_id == request.submitted.business_id);
            Json canonical = make_object(memory_);
            put_text(canonical, "businessId", request.submitted.business_id);
            put_text(canonical, "documentToken", request.submitted.document_token);
            put(canonical, "body", request.submitted.body);
            const auto request_text = dump(canonical);
            std::optional<DocumentRoundTripError> rejection;
            const auto& result =
                ctx.execute_in_transaction<domain::ServiceRuntimeExecutor,
                                           AcceptedContextualDocument>(
                       [&](const Scope& scope) -> AsyncOperation<RuntimeOutput>& {
                           try {
                               const auto state =
                                   load(request.submitted.business_id, principal, &scope);
                               if (auto prior =
                                       replay(principal, request.submitted, request_text, state)) {
                                   replayed = true;
                                   return ready(memory_,
                                                RuntimeOutput::ok(memory_, std::move(*prior)));
                               }
                               const auto& snapshot = verified.value().snapshot;
                               metadata(state, snapshot, request.submitted.business_id);
                               const auto changes = plan(state, snapshot, request.submitted.body);
                               const auto previous =
                                   domain::E::customerOrder(*state.root).getVersion().unwrap();
                               if (changes.changed) {
                                   auto& root = context_.make<domain::CustomerOrder>(*state.root);
                                   if (changes.note_changed) {
                                       std::optional<String> note;
                                       if (changes.note) {
                                           note.emplace(*changes.note, memory_);
                                       }
                                       root.updateOrderNote(note);
                                   }
                                   for (const auto& edit : changes.edits) {
                                       auto& child =
                                           context_.make<domain::OrderItem>(*edit.original);
                                       if (edit.remove) {
                                           child.markForDeletion();
                                       } else {
                                           child.updateQuantity(edit.quantity);
                                           child.updateLineTotalMinor(
                                               edit.quantity * domain::E::orderItem(*edit.original)
                                                                   .getUnitPriceMinor()
                                                                   .unwrap());
                                       }
                                       domain::require_value(
                                           root.includePendingMutationsFrom(child));
                                   }
                                   root.updateTotalMinor(changes.total);
                                   auto& save = scope.save_audited(std::move(root).audit_as(
                                       "Apply a verified authorized Order document change"));
                                   const auto& saved = save.wait();
                                   if (!saved) {
                                       return ready(
                                           memory_,
                                           RuntimeOutput::err(memory_,
                                                              RuntimeError(std::allocator_arg,
                                                                           Allocator(memory_),
                                                                           saved.error())));
                                   }
                               }
                               const auto after =
                                   load(request.submitted.business_id, principal, &scope);
                               const auto next =
                                   domain::E::customerOrder(*after.root).getVersion().unwrap();
                               ensure(next == previous + (changes.changed ? 1 : 0));
                               auto doc = issue(
                                   after, request.submitted.business_id, ReferenceLifetime(300, 0));
                               auto identity = ReferenceIdentity::create(
                                   memory_,
                                   aggregate_type,
                                   domain::E::customerOrder(*after.root).getId().unwrap(),
                                   next);
                               ensure(bool(identity));
                               Vector<ReferenceIdentity> changed(memory_);
                               if (changes.changed) {
                                   changed.emplace_back(std::move(identity.value()));
                               }
                               AcceptedContextualDocument accepted(
                                   std::allocator_arg,
                                   Allocator(memory_),
                                   doc,
                                   previous,
                                   next,
                                   std::span<const ReferenceIdentity>(changed));
                               journal(principal, request.submitted, request_text, accepted);
                               if (force_rollback_) {
                                   throw DocumentRoundTripError::validation_failed();
                               }
                               return ready(memory_,
                                            RuntimeOutput::ok(memory_, std::move(accepted)));
                           } catch (const DocumentRoundTripError& e) {
                               rejection = e;
                               return ready(
                                   memory_,
                                   RuntimeOutput::err(
                                       memory_,
                                       RuntimeError::event(
                                           memory_, "Document command rejected before commit")));
                           }
                       })
                    .wait();
            if (rejection) {
                throw *rejection;
            }
            if (!result) {
                switch (result.error().kind()) {
                case RuntimeError::Kind::OptimisticLockConflict:
                    throw DocumentRoundTripError::revision_conflict();
                case RuntimeError::Kind::Check:
                case RuntimeError::Kind::Graph:
                    throw DocumentRoundTripError::validation_failed();
                case RuntimeError::Kind::Policy:
                    throw DocumentRoundTripError::authorization_required();
                case RuntimeError::Kind::AuditAfterCommit:
                    committed_audit_failed = true;
                    [[fallthrough]];
                default:
                    throw DocumentRoundTripError::configuration();
                }
            }
            return ready(memory_,
                         Output::ok(memory_,
                                    AcceptedContextualDocument(
                                        std::allocator_arg, Allocator(memory_), result.value())));
        } catch (const DocumentRoundTripError& e) {
            return ready(memory_, Output::err(memory_, e));
        } catch (...) {
            return ready(memory_, Output::err(memory_, DocumentRoundTripError::configuration()));
        }
    }
};
}
