model input: model.xml
using https://api.teaql.io/latest/evaluate
<!-- ephemeral -->
# KSML Evaluation Report
## 📊 Summary
- **Errors**: 0
- **Warnings**: 0
- **Suggestions**: 0
- **Solids**: 18

## ✅ Solids

| Rule ID | Target | Source | Message |
|---------|--------|--------|---------|
| `KSML-UPLOAD-001` | `` | — | The upload contains 1 files. |
| `KSML-UPLOAD-005` | `` | `model.xml:2` | Resolved entrypoint: model.xml |
| `KSML-XML-002` | `` | `model.xml:2` | The XML document model.xml was parsed successfully. |
| `KSML-ROOT-003` | `` | `model.xml:2` | Root name 'school-management-service' is well-formed. |
| `KSML-ROOT-008` | `` | `model.xml:2` | External JSON business fields use the default camelCase profile. |
| `KSML-OBJECT-001` | `platform` | `model.xml:3` | Object 'platform' defines display name, module, and module key metadata. |
| `KSML-OBJECT-001` | `school_type` | `model.xml:5` | Object 'school_type' defines display name, module, and module key metadata. |
| `KSML-OBJECT-001` | `school` | `model.xml:10` | Object 'school' defines display name, module, and module key metadata. |
| `KSML-CONSTANT-007` | `school_type.id` | `model.xml:5` | Constant object 'school_type' correctly defines id="id()". |
| `KSML-CONSTANT-001` | `school_type` | `model.xml:5` | Constant object 'school_type' has correctly defined constant properties. |
| `KSML-CONSTANT-002` | `school_type.platform` | `model.xml:5` | Constant object 'school_type' is correctly associated with the root object. |
| `KSML-CONSTANT-004` | `school_type` | `model.xml:5` | Constant object 'school_type' has 2 constant value records. |
| `KSML-CONSTANT-008` | `school_type` | `model.xml:5` | Every value in constant object 'school_type' explicitly provides every declared constant field. |
| `KSML-REFERENCE-003` | `school_type.platform` | `model.xml:5` | Reference 'platform' in 'school_type' successfully resolves to target object 'platform'. |
| `KSML-REFERENCE-003` | `school.platform` | `model.xml:10` | Reference 'platform' in 'school' successfully resolves to target object 'platform'. |
| `KSML-REFERENCE-003` | `school.school_type` | `model.xml:10` | Reference 'school_type' in 'school' successfully resolves to target object 'school_type'. |
| `KSML-MODULE-004` | `school_type` | `model.xml:5` | Constant object 'school_type' is local to business area 'school' and correctly shares its _module_key 'academics'. |
| `KSML-DOMAIN-ROOT-003` | `` | `model.xml:2` | Exactly one domain root candidate 'platform' was found. |
