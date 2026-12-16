# Scheme and parameter management

Base URL: `http://192.168.0.165:9000/api/admin/` for local testing.
Use the application ADMIN session cookie and latest X-CSRFToken for writes.
All IDs are encrypted `eid_...` strings, including related IDs and reorder lists.
Responses retain status_code, message, and data, with matching HTTP status.

## Create a scheme and initial fields

POST `schemes/`:

```json
{
  "department_id": "<encrypted department ID>",
  "code": "NEW_SCHEME",
  "name": "New scheme",
  "category": "STATE",
  "description": "",
  "is_active": true,
  "fields": [
    {
      "key": "farmers_enrolled",
      "label": "Farmers enrolled",
      "data_type": "INTEGER",
      "unit": "farmers",
      "required": true,
      "validation_rules": {"min": 0},
      "measurement_basis": "CUMULATIVE"
    }
  ]
}
```

Creation atomically creates the scheme, its template, version 1 as DRAFT, and
any supplied fields. `fields` is optional. The response includes the encrypted
scheme `id`, `template_id`, `draft_form_version_id`, and active version ID if any.
Invalid fields roll back the entire operation. Codes are uppercase, unique
ignoring case within a department. Choose an active department.

| Operation | Endpoint |
|---|---|
| List/filter schemes | GET `schemes/` |
| Read/update/deactivate | GET/PATCH/DELETE `schemes/{scheme_id}/` |
| List/create templates | GET/POST `form-templates/` |
| Read/update/deactivate template | GET/PATCH/DELETE `form-templates/{template_id}/` |
| List/filter versions | GET `form-versions/` |
| Read/delete unused draft | GET/DELETE `form-versions/{version_id}/` |
| Create blank draft or clone source | POST `form-templates/{template_id}/versions/` |
| Clone a version to a draft | POST `form-versions/{version_id}/clone/` |
| Activate configuration | POST `form-versions/{version_id}/activate/` |
| List/add parameters | GET/POST `form-versions/{version_id}/fields/` |
| Read/update/remove draft parameter | GET/PATCH/DELETE `form-fields/{field_id}/` |
| Reorder draft parameters | POST `form-versions/{version_id}/reorder-fields/` |

Scheme PATCH accepts changed metadata, not nested fields. Department and category
cannot change after entries exist. DELETE deactivates a scheme and retains all
form versions and reports. PATCH `{"is_active": true}` reactivates it.

## Add a parameter

POST `form-versions/{draft_version_id}/fields/` with the same field shape as above.
Fields support INTEGER, DECIMAL, TEXT, DATE, SELECT, and BOOLEAN. The required
creation fields are key, label, and data_type. Keys use lowercase letters,
digits, and underscores, starting with a letter; they are unique within a version.
Without display_order, a field is appended. Optional metadata: unit, required,
display_order, help_text, options, validation_rules, and measurement_basis.
Required defaults to true for new API-created fields.

Example dropdown:

```json
{
  "key": "physical_status",
  "label": "Physical status",
  "data_type": "SELECT",
  "required": true,
  "options": [
    {"value": "ONGOING", "label": "Work going on"},
    {"value": "COMPLETED", "label": "Completed"}
  ]
}
```

SELECT requires nonempty options with unique string values and display labels.
Other types require options to be empty. When changing a field type in a draft,
also clear or replace any incompatible existing options/rules.

Supported rules:

- INTEGER: min, max.
- DECIMAL: min, max, decimal_places (0 to 4); storage is NUMERIC(20,4).
- TEXT: min_length, max_length.
- DATE: min_date, max_date in YYYY-MM-DD format.
- SELECT/BOOLEAN: no extra numeric/text/date rules.

Measurement basis: UNSPECIFIED, PERIOD, CUMULATIVE, or SNAPSHOT.
Unknown or invalid rules are rejected. Existing users automatically receive the
configured fields through their assigned-form APIs after activation.

## Change an active form safely

1. POST `form-versions/{active_version_id}/clone/` with `{}`.
2. Use the returned draft form_version_id and its new field IDs for edits.
3. PATCH `form-fields/{field_id}/` with changed properties, add new fields, or
   DELETE unwanted draft fields.
4. Reorder with:

```json
{"field_ids": ["<first encrypted field ID>", "<second encrypted field ID>"]}
```

Include every field in that draft exactly once. display_order becomes 1..N.

5. POST `form-versions/{draft_version_id}/activate/` with `{}`.

Activating retires the previous active version. Existing entries retain their
original fields and values. Only unused DRAFT versions can be edited or deleted.
For type, unit, or measurement-basis changes to a published indicator, use a new
key to distinguish its meaning in historical reports. Labels can be corrected
in a cloned draft while preserving the same key.

Only one draft is created per template through these APIs. If a draft already
exists, edit it or delete it first. To create an empty draft use POST
`form-templates/{template_id}/versions/` with `{}`; to clone a particular version,
use `{"source_version_id": "<version ID from the same template>"}`.

## Shared Major Works form

GET `form-templates/?kind=MAJOR_WORKS` to find the shared template and versions.
Use the same draft field, cloning, reordering, and activation endpoints. All
assigned Major Works users receive the shared active definition. There is only
one shared Major Works template.

Templates are created automatically for new schemes. To initialise a missing
template, POST `form-templates/` with name, kind=SCHEME, and scheme_id, or with
name and kind=MAJOR_WORKS for the shared form. An existing template returns 409.
Template PATCH accepts name/is_active only. Template DELETE deactivates it.

## Filters and status codes

Scheme filters: q, is_active, department_id, category, page.
Template filters: q, is_active, kind, scheme_id, page.
Version filters: template_id, scheme_id, kind, status, page.
Paginated lists return data.count, data.next, data.previous, and data.results.

Creation returns 201, invalid input 400, forbidden access 403, missing/invalid
path IDs 404, and duplicate/frozen configuration conflicts 409. Draft parameter
and draft version deletion returns 200 with data=null. No data-entry approval
workflow is introduced. Form-field metadata is cached in Redis and invalidated
after successful configuration changes; submitted answer values are not cached.
