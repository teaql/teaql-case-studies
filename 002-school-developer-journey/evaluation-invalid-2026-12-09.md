model input: model-invalid-constant.xml
using https://api.teaql.io/latest/evaluate
<!-- ephemeral -->
# KSML Evaluation Report
## 📊 Summary
- **Errors**: 1
- **Warnings**: 1
- **Suggestions**: 0
- **Solids**: 17

## Error Pattern Summary

1 errors total. Fix the largest repeated pattern first, then rerun evaluation.

| Count | Pattern | Explanation | Action |
|-------|---------|-------------|--------|
| 1 | `Incomplete constant value record` (`KSML-CONSTANT-008`) | Constant value 'SECONDARY' in constant object 'school_type' must explicitly provide field 'display_order'. Every <_value> must provide every declared constant field, including nullable fields. | Check agents/ERROR-FIX.md, apply the smallest fix, then rerun evaluation. |


## ❌ Errors (Must Fix)

| Rule ID | Target | Source | Error Message | Action |
|---------|--------|--------|---------------|--------|
| `KSML-CONSTANT-008` | `school_type.display_order` | `model-invalid-constant.xml:7` | Constant value 'SECONDARY' in constant object 'school_type' must explicitly provide field 'display_order'. Every <_value> must provide every declared constant field, including nullable fields. | Add the missing field to the reported <_value>; every constant value must explicitly provide every declared constant field. |


## ⚠️ Warnings

| Rule ID | Target | Source | Warning Message |
|---------|--------|--------|-----------------|
| `KSML-UI-021` | `school_type.display_order` | `model-invalid-constant.xml:6` | Constant value 'SECONDARY' in constant 'school_type' is missing 'display_order' value. |


## ✅ Solids

| Rule ID | Target | Source | Message |
|---------|--------|--------|---------|
| `KSML-UPLOAD-001` | `` | — | The upload contains 1 files. |
| `KSML-UPLOAD-005` | `` | `model-invalid-constant.xml:2` | Resolved entrypoint: model-invalid-constant.xml |
| `KSML-XML-002` | `` | `model-invalid-constant.xml:2` | The XML document model-invalid-constant.xml was parsed successfully. |
| `KSML-ROOT-003` | `` | `model-invalid-constant.xml:2` | Root name 'school-management-service' is well-formed. |
| `KSML-ROOT-008` | `` | `model-invalid-constant.xml:2` | External JSON business fields use the default camelCase profile. |
| `KSML-OBJECT-001` | `platform` | `model-invalid-constant.xml:3` | Object 'platform' defines display name, module, and module key metadata. |
| `KSML-OBJECT-001` | `school_type` | `model-invalid-constant.xml:5` | Object 'school_type' defines display name, module, and module key metadata. |
| `KSML-OBJECT-001` | `school` | `model-invalid-constant.xml:10` | Object 'school' defines display name, module, and module key metadata. |
| `KSML-CONSTANT-007` | `school_type.id` | `model-invalid-constant.xml:5` | Constant object 'school_type' correctly defines id="id()". |
| `KSML-CONSTANT-001` | `school_type` | `model-invalid-constant.xml:5` | Constant object 'school_type' has correctly defined constant properties. |
| `KSML-CONSTANT-002` | `school_type.platform` | `model-invalid-constant.xml:5` | Constant object 'school_type' is correctly associated with the root object. |
| `KSML-CONSTANT-004` | `school_type` | `model-invalid-constant.xml:5` | Constant object 'school_type' has 2 constant value records. |
| `KSML-REFERENCE-003` | `school_type.platform` | `model-invalid-constant.xml:5` | Reference 'platform' in 'school_type' successfully resolves to target object 'platform'. |
| `KSML-REFERENCE-003` | `school.platform` | `model-invalid-constant.xml:10` | Reference 'platform' in 'school' successfully resolves to target object 'platform'. |
| `KSML-REFERENCE-003` | `school.school_type` | `model-invalid-constant.xml:10` | Reference 'school_type' in 'school' successfully resolves to target object 'school_type'. |
| `KSML-MODULE-004` | `school_type` | `model-invalid-constant.xml:5` | Constant object 'school_type' is local to business area 'school' and correctly shares its _module_key 'academics'. |
| `KSML-DOMAIN-ROOT-003` | `` | `model-invalid-constant.xml:2` | Exactly one domain root candidate 'platform' was found. |
