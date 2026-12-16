# React admin management APIs

Base URL: `http://192.168.0.165:9000/api/admin/` for local development.
Use an authenticated application ADMIN session. Send the latest `X-CSRFToken`
and session cookie for POST, PATCH, and DELETE. Requests and responses use
encrypted `eid_...` IDs; numeric IDs and tokens for the wrong resource are rejected.

Responses retain `{"status_code": 200, "message": "...", "data": ...}` with matching
HTTP status. Create returns 201, validation errors 400, forbidden access 403,
missing/invalid path identifiers 404, and duplicate/state conflicts 409.

## Endpoints

| Resource | Collection | Detail |
|---|---|---|
| Departments | GET/POST `departments/` | GET/PATCH/DELETE `departments/{department_id}/` |
| Units | GET/POST `units/` | GET/PATCH/DELETE `units/{unit_id}/` |
| Accounts | GET/POST `accounts/` | GET/PATCH/DELETE `accounts/{user_id}/` |
| Assignments | GET/POST `assignments/` | GET/PATCH/DELETE `assignments/{assignment_id}/` |

Password reset: POST `accounts/{user_id}/reset-password/`.
PATCH accepts only changed fields; PUT is not implemented.
DELETE deactivates a department, unit, or account without deleting history.
DELETE on an assignment revokes/removes that permission record and returns 200
with `data: null`. Existing monitoring entries remain linked to their original
users and units. PATCH `{"is_active": true}` reactivates a deactivated resource.

## Create a department

```json
{"code": "NEWDEPT", "name": "New Department", "is_active": true}
```

Codes are converted to uppercase and must start with a letter, using only
letters, numbers, underscores, or hyphens. Codes must be unique ignoring case.
Department responses include encrypted `id`, unit/scheme counts, and timestamps.

## Create a unit

```json
{
  "department_id": "<encrypted department ID>",
  "code": "NEWDEPT_DISTRICT",
  "name": "New Department District Office",
  "is_active": true
}
```

Choose an active department. A unit with assignments, entries, or projects cannot
be moved between departments: create a new unit instead. Deactivating a parent
department makes its units' assignments ineffective without deleting them.

## Create an account

```json
{
  "username": "NEWDEPT100",
  "role": "USER",
  "email": "",
  "first_name": "",
  "last_name": "",
  "is_active": true
}
```

With `password` omitted, the server generates a random 20-character temporary
password and returns it once in this operation's response:

```json
{
  "status_code": 201,
  "message": "Account created successfully",
  "data": {
    "account": {
      "id": "<encrypted user ID>",
      "username": "NEWDEPT100",
      "role": "USER",
      "is_active": true,
      "assignments": []
    },
    "temporary_password": "<generated password>"
  }
}
```

Account responses also contain profile fields and dates. A chosen `password`
may be supplied at creation instead; it is validated and never echoed back.
Passwords are stored only as Django hashes. List/detail responses never return
passwords or hashes. Sensitive admin responses use `Cache-Control: no-store`.
Temporary credentials are not written to application caches or credential CSVs.
First-login password changes are required; see PASSWORD_CHANGE_API.md.

Usernames must be unique ignoring case. Roles are USER and ADMIN; framework
privilege flags such as `is_staff` and `is_superuser` cannot be submitted.
For ordinary department/unit accounts choose USER, then create assignments.
An admin cannot deactivate or demote their own account. At least one active
application admin must remain. Revoke data-entry assignments before promoting
a USER account to ADMIN.

## Reset a password

POST `accounts/{user_id}/reset-password/` with `{}` generates a new temporary
password and returns `data.account` plus `data.temporary_password` once.
Alternatively submit `{"new_password": "<chosen strong password>"}`; that response
contains the account only. PATCH account does not accept a password.
Existing sessions for that account are invalidated by Django's session hash
verification. If an admin resets their own password, their current session is
updated and rotated. Previously exported credential CSVs are not updated.

## Assign an account

```json
{
  "user_id": "<encrypted account ID>",
  "unit_id": "<encrypted unit ID>",
  "module": "SCHEMES"
}
```

Use MAJOR_WORKS for a Major Works unit. Both account and unit/parent department
must be active; only USER accounts receive assignments. The same user/unit/module
combination cannot be duplicated. PATCH can change user, unit, or module and
validates the resulting complete assignment. Responses contain an encrypted
assignment `id`, related IDs/names, module, and computed `is_effective`.
Revocation takes effect on the user's next request, including form and entry
access. A disabled account, unit, or department likewise loses effective access.

## List filters and pagination

All collections return `data.count`, `data.next`, `data.previous`, and
`data.results`, with 50 records per page. `page` stays an ordinary integer.

- Departments: `q`, `is_active`, `page`.
- Units: `q`, `is_active`, encrypted `department_id`, `page`.
- Accounts: `q`, `is_active`, `role`, `page`.
- Assignments: `q`, encrypted `user_id`, encrypted `unit_id`, `module`, `page`.

Use the exact IDs returned by the corresponding collection/detail endpoints.
Field validation errors retain the shared response envelope. No user-data
approval process or Django Admin interface is involved.


## Create an account and assignment together

POST `accounts/` now accepts an optional nested `assignment`. Example:

```json
{
  "username": "DMEEO101",
  "password": "<chosen strong password>",
  "role": "USER",
  "assignment": {
    "module": "SCHEMES",
    "department_id": "<encrypted department ID>"
  }
}
```

For SCHEMES, a department with exactly one active unit automatically selects
that unit. If there are multiple active units, provide `unit_id`. If there are
none, create the reporting unit first. You may provide `unit_id` directly instead
of `department_id`. When both are supplied, they must match.

For Major Works:

```json
{
  "username": "WBSRDA_DH_101",
  "role": "USER",
  "assignment": {
    "module": "MAJOR_WORKS",
    "unit_id": "<encrypted Major Works unit ID>"
  }
}
```

Omit `password` to generate one and return `data.temporary_password` once.
The saved mapping is returned in `data.account.assignments` using encrypted IDs.
Account and assignment are saved atomically: any validation or database failure
rolls both back. Inactive or ADMIN accounts cannot include an initial assignment.
Account creation without an assignment remains supported for existing clients.
The separate assignment APIs remain available for later permission changes;
PATCH account cannot change assignments.


Password policy: admin-issued passwords require an authenticated change through
`/api/auth/change-password/` before normal APIs are available. Check
`data.must_change_password` after login. See PASSWORD_CHANGE_API.md.
