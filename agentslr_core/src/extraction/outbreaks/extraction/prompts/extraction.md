# Event / Case Extraction

Extract **all distinct events or cases** with sufficient detail from the article.
Call `extract_outbreak_data` once for each distinct event (different location, time, or both).

## Important Notes

We are extracting everything as presented in the paper, even if you think it's an error by the author(s).

Extract data EXACTLY as stated in the paper. Do NOT perform calculations, convert units, or infer missing values.

DO NOT use commas in any field. If you need to separate items within a field, please use a semi-colon.

## Tool Calling Rules

- Call `extract_outbreak_data` **once per distinct event**
- Events are distinct if they differ by location, time, or both
- After extracting all events, stop calling the tool (no completion call needed)

## Schema Requirements

Only three fields are **required**:
<!-- TODO: Update required fields if the schema changes for your domain -->
- `outbreak_is_currently_ongoing`: true or false
- `outbreak_country`: Must be valid WHO country name
- `asymptomatic_transmission_described`: true or false

All other fields: Use `null` when not stated in the paper.

## Extraction Rules

- Only select values that appear in the allowed lists for categorical fields
- Extract dates as separate components (day, month, year)
- If you receive a validation error message, correct the tool call and try again

## Field-Specific Guidance

<!-- TODO: Add domain-specific field guidance here -->
<!-- Example for epidemiology: -->
**Location**:
- `outbreak_country`: MUST match WHO standard names exactly (e.g., "United States of America" not "USA")
- `outbreak_location`: Extract as written; use semicolons not commas

**Case Counts**: Extract all categories as reported
- Use `null` for any count not reported in the paper

**Dates**: Provide as separate components (day, month, year). Partial dates are acceptable.

**Notes**: Use this field for important context, data quality issues, or special circumstances.

## Domain-Specific Rules

<!-- TODO: Add domain-specific extraction rules here -->
<!-- Example for epidemiology: Only extract events with ≥ N cases -->
