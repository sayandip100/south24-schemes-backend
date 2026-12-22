# Assigned forms and data entry API

Base URL for local development: `http://192.168.0.165:9000/api/`.
Authenticate through the existing `/api/auth/` endpoints. Keep the session cookie;
send the latest `X-CSRFToken` on POST and PATCH. Every response uses
`status_code`, `message`, and `data`. No approval or submit action exists.

## Initial configuration

The imported forms are DRAFT and there are initially no reporting periods.
Nothing is automatically activated and no reporting dates are invented.

As the application admin:

1. GET `admin/form-versions/` to review IDs, fields, status, and validation rules.
2. POST `admin/form-versions/{form_version_id}/activate/` with `{}` to activate a
   reviewed configuration. This retires the previous active version, preserving
   existing entries. This is configuration management, not approval of user data.
3. POST `admin/reporting-periods/`, for example:

```json
{
  "name": "December 2026",
  "start_date": "2026-12-01",
  "end_date": "2026-12-31",
  "is_open": true
}
```

Use your actual reporting dates. GET the same endpoint to list periods. PATCH
`admin/reporting-periods/{id}/` with `{"is_open": false}` closes a period.
Users cannot activate configurations or create/close reporting periods.

## Scheme account workflow

1. GET `my/schemes/` (optional `?category=CENTRAL` or `STATE`, and `unit_id`).
   Returns only schemes in the user's assigned departments and eligible unit IDs.
2. GET `my/schemes/{scheme_id}/form/`. It returns field IDs, keys, types, labels,
   units, options, rules, required flags, measurement basis, and version ID.
   Drafts can be previewed, with `can_create_entries: false`.
3. GET `my/reporting-periods/` and choose an open period.
4. POST `my/entries/` with the IDs returned by those APIs:

```json
{
  "scheme_id": "<encrypted-scheme-id>",
  "form_version_id": "<encrypted-form-version-id>",
  "period_id": "<encrypted-period-id>",
  "as_of_date": "2026-12-15",
  "values": [{"field_id": "<encrypted-field-id>", "value": 250}]
}
```

Example IDs are placeholders. The server resolves unit ownership from the
account. If multiple matching units are assigned, include `unit_id` explicitly.
Do not send `created_by`, role, approval status, or a department ID.

## Major Works account workflow

1. GET `my/major-works/form/` for the shared form.
2. POST `my/major-works/projects/` with `{"name": "Canal renovation"}` to create a named project. A nonblank name (maximum 255 characters) is required. Include `unit_id` when the account has multiple Major Works unit assignments. Project list/create/detail responses include `name` alongside encrypted `id`. Existing projects retain their IDs and reporting history.
   Include `unit_id` only if the account has multiple eligible unit assignments.
3. POST `my/entries/` with `project_id` instead of `scheme_id`, the shared
   `form_version_id`, an open `period_id`, `as_of_date`, and dynamic field values.
   Project description, estimated amount, dates, DLP, and status are form values.

```json
{
  "project_id": "<encrypted-project-id>",
  "form_version_id": "<encrypted-form-version-id>",
  "period_id": "<encrypted-period-id>",
  "as_of_date": "2026-12-15",
  "values": [
    {"field_id": "<encrypted-field-id>", "value": "Road improvement"},
    {"field_id": "<encrypted-field-id>", "value": "125000.00"},
    {"field_id": "<encrypted-field-id>", "value": "ONGOING"}
  ]
}
```

Replace every example ID with API-returned IDs. SELECT values must use the
configured option `value`, not the display label.
GET `my/major-works/projects/` lists only the account's assigned-unit projects;
GET `my/major-works/projects/{id}/` retrieves a single permitted project.

## Reading and editing saved entries

- GET `my/entries/`: paginated saved entries for assigned modules and units.
  Filters: `scheme_id`, `project_id`, `period_id`, `unit_id`; pagination: `page`.
- GET `my/entries/{id}/`: entry plus its historical form definition and revision.
- PATCH `my/entries/{id}/`: edit using the latest revision, for example:

```json
{
  "revision": 1,
  "values": [{"field_id": "<encrypted-field-id>", "value": 275}]
}
```

PATCH merges supplied answers; omitted answers stay unchanged. Use `value: null`
to remove an optional answer. Required answers cannot be removed. A successful
update increments revision. Stale revisions and duplicate reports return 409.
There is one report per unit/scheme/period, or per project/period. Update an
existing entry instead of creating another for the same scope and period.

Existing entries retain their version after a new form is activated. They can
still be updated while their period, scheme/project, and template permit editing.
Closed periods block both creation and editing. `as_of_date` must fall within
the selected period. Creation requires an ACTIVE form.

## Values and reporting

- INTEGER: JSON integer; booleans, fractions, and numeric strings are rejected.
- DECIMAL: decimal string recommended; stored exactly with up to 4 decimal places.
- TEXT: JSON string; configured length limits apply.
- DATE: `YYYY-MM-DD`.
- SELECT: a configured option code.
- BOOLEAN: JSON `true` or `false`.

Missing optional answers are omitted, not converted to zero. All required fields
are validated together. Supported rules: integer/decimal `min` and `max`, decimal
`decimal_places` (0-4), text `min_length`/`max_length`, date `min_date`/`max_date`.
Unsupported or invalid rules block activation/saving rather than being ignored.
Both record metadata and all answers save atomically.

GET `admin/entries/` provides application-admin read access to saved entries
immediately, using the same filters and pagination. This returns raw records,
not summed totals; cumulative indicators must not be summed across periods.
User answers are never placed in the shared form cache. Shared field metadata
uses Redis with a database fallback and updated-field cache keys. Permission
checks always run before retrieving cached form definitions.

## Verification

```powershell
python manage.py test reporting.test_data_entry_api --settings=config.test_settings
```

Tests use an isolated in-memory SQLite database and local-memory caches. They
do not change the application's PostgreSQL records or Redis session data.

## Encrypted public IDs

All database identifiers returned by these APIs are stable encrypted strings
starting with `eid_`. Use them unchanged in paths, query filters, and JSON bodies.
Raw numeric identifiers are rejected. Metric values, counts, page numbers,
revision numbers, and version numbers remain ordinary numbers. Each identifier
is bound to its resource type: a unit token cannot be used as a scheme token.
Assignment permissions and session authentication are still required.

The backend uses authenticated deterministic AES-SIV encryption and a separate
`API_ID_ENCRYPTION_KEY` in `.env`. Keep that key private and persistent: changing
it invalidates previously issued public IDs. It is never sent to the frontend.
Database primary keys and the credential CSV are unchanged.


Password policy: admin-issued passwords require an authenticated change through
`/api/auth/change-password/` before normal APIs are available. Check
`data.must_change_password` after login. See PASSWORD_CHANGE_API.md.


## INR amounts and crore display

Numeric monetary fields include `is_monetary`, `input_unit: "INR"`, `display_unit: "INR crore"` and `rupee_scale` in their form metadata. For current INR/blank-unit amount fields, `rupee_scale` is zero: submit the rupee amount as the existing answer value (for example, `"15000000"`). The data-entry screen shows `1.5` crore while the original rupee value is preserved. A field explicitly configured in lakh/crore retains its historical storage unit and precision; the React input converts rupees to that unit before submission.

Saved entry answers and detailed report parameters now include exact decimal-string `value_rupees` and `value_crore`. Missing values stay null and reported zero stays zero. The original `value` and configured `unit` are unchanged. CSV/XLSX downloads add `value_rupees`, `value_crore` and `display_unit` columns; their original columns remain available. Counts, percentages, production/weight quantities and foreign-currency fields are not converted. For new dynamic monetary fields, choose DECIMAL and unit INR. No schema/data migration is needed.
