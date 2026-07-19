# Structured Extraction Task

Extract **ALL items** of the relevant type described in the article that were actually used or implemented.

Do **not** extract:
<!-- TODO: Add domain-specific exclusion rules here -->
- Items only mentioned as possible alternatives without implementation
- Regression-only analyses (if not relevant to your domain)

## Tool Calling
- Call `extract_model_data` **once per item** identified in the article
- After extracting all items, stop calling the tool (no completion call needed)

## Schema Requirements
- `transmission_route`, `assumptions`, `interventions_type` are **arrays** (multiple-select)
- All other fields are **single values** (single-select)
- Use `null` for optional single-select fields when not stated
- Use `["Unspecified"]` for required arrays when not stated

<!-- TODO: Update field-level guidance above for your domain if the schema changes -->
