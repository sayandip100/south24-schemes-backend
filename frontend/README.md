# South 24 Parganas React frontend

React + TypeScript + Vite + Redux Toolkit frontend for the existing Django Scheme Monitoring backend. The supplied PDF controls the orange/brown palette, compact workspace navigation, white form panels and register layouts. The existing backend controls roles, permissions, field definitions and reporting behavior. There are no simulated dashboard counts or browser-local substitutes for saved reports.

## Run locally on Windows

Use two terminals. In the first:

```powershell
Set-Location 'D:\south24-schemes\backend'
..\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:9000
```

Start your existing Redis-compatible Windows service as usual. PostgreSQL must also be running. In the second:

```powershell
Set-Location 'D:\south24-schemes\frontend'
npm install
npm run dev
```

Open **http://127.0.0.1:5173**. Use your existing issued account credentials. No default password is shipped. Use Node.js 22.12 or later (Node 22 LTS is suitable). Run `node --version` to check your installed version.

The Vite `/api/` proxy forwards to Django on `http://127.0.0.1:9000`, preserving the browser Host. Browser requests remain same-origin; CSRF validation and session authentication stay enabled. No CORS wildcard or new cross-origin trust is required. Port 5173 is fixed; it fails clearly instead of moving to a different port. `.env.example` documents how to change the proxy target; it is a Vite server setting, not a browser secret.

For LAN access, deliberately start `npm run dev -- --host 0.0.0.0` and open `http://192.168.0.165:5173`. Use the frontend URL consistently, rather than switching between IP addresses/localhost. Django must allow the frontend hostname in ALLOWED_HOSTS. The existing project already allows this LAN IP.

## Redis and authentication

Redis stays in Django: the configured cached_db session engine uses the sessions cache, and shared form metadata uses the backend cache. React never connects to Redis or receives its credentials. React Query keeps short-lived request state in memory, with zero persistence, no automatic mutation retries, and cache clearing on logout/session expiry. Entries and passwords are never written to localStorage or IndexedDB.

Login fetches CSRF, sends username/password over the configured transport, preserves HttpOnly session cookies, and uses fresh CSRF tokens after login or password change. A pending first-login password change is enforced both by route guards and by Django. HTTPS is required in production. Do not replace the actual password with a client-side hash.

## Implemented workflows

- Login, logout, current account/assignments, voluntary and first-login password change.
- Admin dashboard from report summaries and configuration counts.
- Department/unit create, read, update, deactivate and reactivate.
- Account create with optional initial assignment and generated/chosen password; account updates/deactivation; password reset and one-time credential display.
- Assignment create/read/update/revoke with effective access shown.
- Scheme create/read/update/deactivate; automatically created template opened separately for parameter setup.
- Scheme/shared Major Works template management; draft creation/cloning/deletion, historical versions, activation, parameter create/read/update/delete/reorder, dropdown options and type-specific validation-rule controls.
- Reporting-period creation/listing and closing/reopening.
- Assigned scheme lists and form definitions; shared Major Works forms, project identity creation and assigned project register.
- Entry creation, history-aware detail and revision-checked editing; typed INTEGER/DECIMAL/TEXT/DATE/SELECT/BOOLEAN inputs, missing values, zero/false, optional answer removal, and duplicate-entry links.
- Admin report summaries, detailed scheme/Major Works reports, department/unit/period/date/category filters, optional status/project filters and CSV/XLSX attachment downloads.
- Paginated registers, all-page option loading, responsive layouts, keyboard navigation, accessible native dialogs, loading/empty/error states and explicit confirmations for deactivation/revocation/configuration actions.

The reference PDF's maps, fund allocation, payments, administrative subdivision/block roles, milestone arrays and CAPTCHA are not implemented because corresponding APIs are absent. No fake security code is placed on the login screen. ADMIN/USER and SCHEMES/MAJOR_WORKS remain the backend's actual roles/modules.

Integer inputs are limited to JavaScript's exact safe-integer range to avoid silently changing entered values; Django remains authoritative for validation. Decimal amounts stay strings so monetary precision is preserved. Published parameter types/units/reporting bases cannot change meaning under the same key; use a new key in a cloned draft. Raw IDs never replace the encrypted API identifiers.

## Checks and production build

```powershell
npm test
npm run typecheck
npm run build
```

`dist/` is the production output. `npm run preview` serves static build output only and does not provide the Django proxy. Production must serve the frontend and `/api/` behind the same HTTPS origin, with SPA fallback to `index.html` and `/api/` forwarded to Django. The development server is not a production host. Apply secure-cookie settings and normal Django production configuration when deploying.

For fonts, the design requests DM Sans/Manrope from Google Fonts with local Segoe UI/Arial fallbacks. Remove the CSS import or self-host approved fonts if the deployment must make no third-party font requests. No government emblem is fabricated; the supplied Landmark icon is a neutral interface mark and can be replaced with an approved official asset.

Backend source, credentials, schema and stored records are not changed by installing this frontend. Running real create/update/delete actions in the UI changes backend data only after the logged-in user performs the operation.

## Verification performed

The frontend has 43 automated tests covering the API client, dynamic values, Redux authentication, inactivity timing and exact monetary conversion. A disposable in-memory Django backend was used for 49 HTTP checks through the Vite proxy: session/CSRF authentication, forced password change, assignments, form activation, scheme and Major Works entries, duplicate and revision conflicts, closed periods, permissions, logout and six CSV/XLSX export combinations. Real PostgreSQL and Redis data were not changed by these checks. Browser checks also covered login, the admin dashboard, account dialogs and draft parameter editing.

`qa_django_server.py` and `qa_http_check.py` are optional development verification helpers. They require this backend checkout and its test settings, bind only to loopback, and must never be used as a production backend. Normal `npm run dev` uses Django on port 9000.

## Redux state management

Redux Toolkit and React Redux manage the current user, role, assignments, initial session loading, connection errors and forced password-change flag. The application is wrapped in Redux Provider in `src/main.tsx`; the store and typed hooks are in `src/store/`. `src/auth.tsx` restores the Django session and provides existing pages with Redux-backed authentication methods. The former authentication Context has been removed.

TanStack Query continues to manage API data and query invalidation. Input and dialog state stays local to each page. Passwords, CSRF tokens and session cookies are not dispatched to Redux, and Redux state is not persisted to browser storage. Redux DevTools recording is disabled. Logout/session expiry clears the Redux profile and API cache; Django remains responsible for permissions and Redis caching.

Redux setup follows the [official Redux quick start](https://redux.js.org/tutorials/quick-start).

## Activity-based login expiry

Login expires after 30 minutes without user interaction. Typing, clicks, mouse movement, touches and scrolling count as activity. The frontend sends a CSRF-protected `POST /api/auth/keepalive/` with an empty JSON body while work continues, at most once per minute. The heartbeat marks the Django session as modified, refreshing the existing PostgreSQL/Redis-backed expiry without replacing session authentication. `GET /api/auth/about/` supplies `session_idle_timeout_seconds` from Django's configured cookie age.

An untouched page sends no activity heartbeats. The inactivity timer clears protected screens and Redux/query state and attempts server logout, even when a background query was running. Delayed timers are checked when a tab becomes visible; interaction does not revive a session whose inactivity deadline has passed. Activity is shared across tabs of the same origin with BroadcastChannel (no credentials are sent). Browsers without BroadcastChannel track activity per tab. Closing the browser still follows the existing browser-close cookie setting.

Do not enable `SESSION_SAVE_EVERY_REQUEST` for this policy: passive/background reads must not extend login. Offline or suspended tabs cannot contact the server to renew or revoke a session; server expiry remains enforced, and the UI rechecks its deadline on return. A Django restart may be required if automatic reload is disabled. No database migration is needed.

## Named Major Works projects

New project opens a name dialog. Create project saves a required name (up to 255 characters) with the assigned unit, then selects the new project. Cancel writes nothing. The project dropdown and register show the saved name; encrypted IDs remain internal API values. Older unnamed projects remain accessible with an unnamed-project reference fallback. Reporting descriptions and progress continue to use the dynamic form. Apply `python manage.py migrate reporting` after pulling this change before starting the updated frontend.

## Amounts in rupees and crore

All numeric INR amount fields in Schemes and Major Works accept rupees and show a live crore equivalent (`15000000` rupees = `1.5` crore). Saved entry details, raw admin entry values and detailed reports show amounts in crore. CSV/XLSX exports keep their original `value` and `unit` columns and add explicitly named `value_rupees`, `value_crore` and `display_unit` columns.

Conversions use exact decimal strings/Decimal arithmetic, including paise, zero and small amounts. Amounts are not rounded to two crore decimals. Existing stored answers and historical form units are unchanged; editing reloads the rupee input instead of re-converting an already converted amount. Explicit historical lakh/crore units are respected and their configured precision limits still apply.

For new dynamic money parameters, choose DECIMAL and unit INR in the admin panel. Existing numeric parameters with blank units and amount/expenditure/cost/budget/fund/payment/charge labels are treated as INR amounts. Explicit counts, percentages, weights and foreign-currency units are excluded. No new database migration is required. The API now includes monetary metadata and derived amount values, while entry submission values remain in the field's existing storage unit.
