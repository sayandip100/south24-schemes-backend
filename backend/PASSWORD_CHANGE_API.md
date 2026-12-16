# Password change and first-login enforcement

## Login and routing

POST `/api/auth/login/` still accepts username/password. Its response now includes
`data.must_change_password`. GET `/api/auth/about/` includes the same flag in data.

```json
{
  "status_code": 200,
  "message": "Login successful",
  "data": {
    "user": {"id": "<encrypted user ID>", "username": "HFW100", "role": "USER"},
    "must_change_password": true,
    "csrfToken": "<token>"
  }
}
```

If true, React must show the Change Password screen before the normal dashboard.
The backend enforces this independently of React. Pending accounts may use
CSRF, login, logout, about, and change-password, but data and admin APIs return:

```json
{
  "status_code": 403,
  "message": "Change your temporary password before continuing.",
  "data": {"must_change_password": true, "code": "password_change_required"}
}
```

## Change your own password

POST `http://192.168.0.165:9000/api/auth/change-password/`

Use the current session cookie, Content-Type application/json, and the latest
X-CSRFToken from login or the CSRF endpoint. Body:

```json
{
  "current_password": "<current temporary password>",
  "new_password": "<chosen strong personal password>",
  "confirm_password": "<same new password>"
}
```

The endpoint verifies the current password, checks confirmation, rejects reuse
of the current password, and runs Django password validators. Validation errors
return 400 in the standard envelope. Failed changes retain both the previous
hash and the pending flag. No password is echoed or cached.

Success:

```json
{
  "status_code": 200,
  "message": "Password changed successfully",
  "data": {"must_change_password": false, "csrfToken": "<fresh token>"}
}
```

Use the returned CSRF token for subsequent writes. The current session is rotated
and remains logged in. Other sessions are invalidated by the password hash
change. React can now load the normal dashboard based on role and assignments.
The same endpoint supports later voluntary password changes.

## Administrative behaviour

- Accounts created through the admin API require a password change whether the
  initial password is generated or entered by admin, including new ADMIN accounts.
- Admin password resets set the flag again. If an admin resets their own password,
  their session stays valid but normal APIs remain blocked until they change it.
- Admin account list/detail/create/reset responses expose must_change_password as
  read-only state. Account PATCH cannot clear it. Only a successful authenticated
  password change clears it through the API.
- The provisioning command also marks newly provisioned accounts as pending.
- Migration 0002 marks existing USER accounts as pending without changing their
  passwords, assignments, encrypted IDs, or saved data. Existing ADMIN accounts
  keep normal access. The private credentials CSV continues to contain the
  initial passwords; it is not updated when someone changes their password.

The migration adds one Boolean column. The existing 37 data-entry accounts can
still log in with their issued credentials, then must choose a personal password.
Production must use HTTPS; the HTTP address above is for local testing.
