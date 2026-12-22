# Phase 5B – Bulk import of quality criteria

This update adds an Excel import flow for `Criteria` under the selected quality standard.

## UI

Open **Quality Standards** (`/quality`), select the framework and standard, then use **Import elements from Excel** in the Criteria section. Download the template or upload an `.xlsx` workbook, run Preview, correct any reported errors, and then Commit.

## API

- `GET /api/v1/quality/criteria/import-template?standard_id={id}` – downloads a blank XLSX template.
- `POST /api/v1/quality/criteria/import-preview` – multipart fields `standard_id` and `file`; validates only and writes nothing.
- `POST /api/v1/quality/criteria/import-commit` – revalidates and saves all rows only when there are no errors.

Both endpoints require `framework.manage`. The selected standard must belong to a university assigned to the current user.

## Workbook columns

Required: `Code`, `Name` (or `الاسم العربي`).

Optional: `Description` (also accepts `Description (Original NARS)`), `Weight`.

The importer also accepts Arabic aliases for code, description, and weight. Blank weights remain SQL NULL. It does not create KPIs, targets, evidence requirements, or any other inferred data. It rejects duplicate codes in the same workbook or already present under the selected standard, invalid weights, and missing required fields. Maximum upload size is 5 MB.

The generated `NARS_IS_29_Elements.xlsx` workbook is compatible with this importer: select the relevant Information Systems standard and upload the workbook. Only the first worksheet (`عناصر IS`) is processed; the summary worksheet is ignored.

## Safety and compatibility

- The existing `/api/v1/import/*` workflow for courses, students, sections, and enrollments is unchanged.
- Preview never commits.
- Commit re-runs validation immediately before writing and rolls back on database conflicts.
- No database schema migration is required; existing `standards` and `criteria` tables are used.
