# Admin reports and exports

Base URL: `http://192.168.0.165:9000/api/admin/reports/`

All endpoints are GET, require a logged-in ADMIN session with password change completed, and have no request body. React must send session cookies (`credentials: "include"`). GET requests do not need a CSRF header. Production requires HTTPS. Responses use Cache-Control: no-store.

| URL after base | Purpose |
| --- | --- |
| `summary/` | Saved-report counts, missing parameter counts, department breakdown |
| `entries/` | Paginated detailed reports across both modules |
| `schemes/` | Scheme reports and historical indicator values |
| `major-works/` | Major Works project reports and shared form values |
| `export/?file_type=xlsx` | All matching reports in Excel |
| `export/?file_type=csv` | All matching reports in CSV |
| `export/?file_type=pdf` | All matching reports in PDF |
| `schemes/export/` | Scheme-only export |
| `major-works/export/` | Major Works-only export |

## Filters

Optional query parameters: `department_id`, `unit_id`, `scheme_id`, `project_id`, `period_id` (encrypted IDs obtained from the existing APIs), `module=SCHEMES|MAJOR_WORKS`, `category=CENTRAL|STATE`, `date_from=2026-12-01`, `date_to=2026-12-31`. Dates filter the saved entry's **as_of_date**, inclusively, rather than its creation timestamp. Invalid dates, unknown query parameters and plain numeric IDs return 400.

Major Works can also filter `physical_status=<stored choice code>`. The imported shared form uses `physical_status` as its field key. For custom historical fields, pass `status_field_key=<key>`. Use the stored option value from the form metadata, rather than its display label. Scheme and Major Works filters cannot be combined. A filter inconsistent with the endpoint module returns 400.

Examples:

```text
GET /api/admin/reports/schemes/?department_id=<encrypted-id>&category=STATE
GET /api/admin/reports/entries/?period_id=<encrypted-id>&page=1
GET /api/admin/reports/schemes/export/?file_type=xlsx&date_from=2026-12-01&date_to=2026-12-31
GET /api/admin/reports/major-works/export/?file_type=csv&unit_id=<encrypted-id>
```

JSON reports paginate at 50 entries per page (`count`, `next`, `previous`, `results` within `data`). Export downloads contain **all filtered entries**, with no page parameter. File type defaults to xlsx. Use `file_type`, not DRF's reserved `format` parameter. All three export URLs accept `pdf`, `csv`, and `xlsx`.

## Response and file contents

JSON success and error responses retain `{status_code, message, data}`. Each detailed report contains department/unit, scheme or project, period, historical form version, revision, creator/update metadata, and parameter labels, types, units, measurement basis and values. JSON report IDs are encrypted. Missing values have `value: null` and `value_status: NOT_REPORTED`; zero, false and reported empty text remain reported values. SELECT parameters include stored value and display label. Historical inactive schemes remain available.

Successful export responses are **binary file attachments**, not JSON envelopes. In Postman, log in using the same host and cookie jar, then use Send and Download (or save the response to a file). React should read the successful response as a Blob and use Content-Disposition for the filename; parse non-success responses as JSON. Authentication expiry and permissions still return normal JSON errors.

Each saved report takes one row. Department, Scheme / Project and Entered On identify the row. Each applicable
historical input parameter label is a column heading. In CSV and Excel, a combined download includes all matching
parameter columns and leaves inapplicable cells blank. Repeatable values appear together in their parameter's cell.
Conflicting column labels are qualified with their field keys. PDF uses landscape tables by field layout and continues
wide tables in column groups, repeating the identifying columns. Entered On is the date the report was first saved,
in India Standard Time. The registered project name appears for Major Works, with Major Works as the fallback for
unnamed projects. On a server that lacks a system Bengali font, set `REPORT_PDF_FONT` to a Unicode TrueType font file.

Add `group_by=scheme` to split matching reports by scheme or Major Works project while applying the same filters.
PDF starts each group on its own page, Excel uses a separate sheet for each group, and CSV returns a ZIP
containing a separate CSV for each group. Each group includes only its own parameter columns.
For a single scheme in a regular CSV, filter by `scheme_id` and omit `group_by`.

CSV uses UTF-8 with a BOM, quotes every field, and prefixes formula-like text with an apostrophe. The Excel report uses a single Report sheet with a frozen, filterable header and alternating row shading. It adds continuation sheets at the Excel row limit. Dates and booleans retain their types, formula-like text is literal, and numbers exceeding 15 significant digits are stored as text. Text outside Excel's supported cell limits returns 400. CSV preserves that text.

Reports read saved data directly, without caching user answers. Exports use temporary spooled files and a consistent PostgreSQL read snapshot. No permanent files, new entries, approvals, database migrations or indicator totals are created. Summary counts cover saved reports only: they are not a count of all configured departments/projects or a list of non-submitting users. Values with different units, periods or cumulative measurement bases are never summed automatically. With no saved entries, JSON reports and downloads are empty but valid.

No new Django Admin interface is introduced. Routes live in `config/report_urls.py`; views, query services and export writers live in `reporting/report_views.py`, `report_services.py` and `report_exports.py`.


## INR amounts and crore display

Numeric monetary fields include `is_monetary`, `input_unit: "INR"`, `display_unit: "INR crore"` and `rupee_scale` in their form metadata. For current INR/blank-unit amount fields, `rupee_scale` is zero: submit the rupee amount as the existing answer value (for example, `"15000000"`). The data-entry screen shows `1.5` crore while the original rupee value is preserved. A field explicitly configured in lakh/crore retains its historical storage unit and precision; the React input converts rupees to that unit before submission.

Saved entry answers and detailed report parameters now include exact decimal-string `value_rupees` and `value_crore`. Missing values stay null and reported zero stays zero. The original `value` and configured `unit` are unchanged. All download formats show the crore equivalent followed by the original rupee amount in the applicable parameter column. Counts, percentages, production/weight quantities and foreign-currency fields are not converted. For new dynamic monetary fields, choose DECIMAL and unit INR. No schema/data migration is needed.
