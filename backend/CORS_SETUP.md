# Browser API CORS setup

The backend permits credentialed browser requests only from explicit frontend origins. CorsMiddleware wraps the API error-envelope middleware so successful responses, preflights, and application error responses receive the applicable CORS headers. CSRF checking and assignment/session permissions remain enabled. Content-Disposition is exposed so React can read export download filenames.

There is no default frontend allowlist. Cross-origin browser access stays disabled until the actual frontend origin is configured. To permit your chosen frontend, set its origin in backend/.env and restart Django:

```dotenv
CORS_ALLOWED_ORIGINS=http://192.168.0.165:5173
```

The value above is an example, not an enabled frontend. Use your actual frontend scheme, host and port. Multiple explicitly trusted origins may be comma-separated. Do not include /api or another path. Wildcards, null, file origins and invalid URLs are rejected. An empty CORS_ALLOWED_ORIGINS disables cross-origin access in both debug and production. The allowed frontend origins are also included in CSRF_TRUSTED_ORIGINS; optional additional CSRF-only origins can be set in CSRF_TRUSTED_ORIGINS. CORS does not waive CSRF, authorization or authentication.

For session-cookie login on local HTTP, use the same host for frontend and API. For example frontend http://192.168.0.165:5173 with API http://192.168.0.165:9000, or frontend http://localhost:5173 with API http://localhost:9000. Mixing localhost/127.0.0.1 with the LAN IP is cross-site, and the existing SameSite=Lax cookies may be blocked even after CORS is correct. Do not set SameSite=None on HTTP as a workaround. Real cross-site production cookies require a separate HTTPS/Secure/SameSite deployment configuration and may still be subject to browser third-party-cookie restrictions.

React must include credentials for CSRF, login and authenticated requests (fetch credentials: include, or Axios withCredentials: true). First GET /api/auth/csrf/, preserve the cookie and returned token, then send X-CSRFToken on login and later POST/PATCH/DELETE requests. Refresh the token from login/password-change responses. CSRF tokens do not substitute for the session cookie.

Use trailing slashes exactly as documented, including /api/auth/login/. A redirect from a malformed URL or an unavailable API server may appear as a browser CORS error. HTTPS pages cannot call HTTP APIs due to mixed-content blocking. Browser CORS settings do not affect the native Postman desktop client's normal HTTP requests.

After updating configuration, restart the server if autoreload has not already done so:

```powershell
Set-Location 'D:\south24-schemes\backend'
python manage.py runserver 0.0.0.0:9000
```

Origins with different ports are different origins. If Vite selects port 5174 because 5173 is busy, add the actual 5174 frontend URL to the allowlist, or configure the frontend to use a fixed port. A network firewall or reverse proxy can also block requests before Django; middleware cannot add headers to a response that never reaches Django.
