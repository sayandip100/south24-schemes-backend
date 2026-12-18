"""End-to-end API/proxy check against qa_django_server.py's disposable database."""
import csv
import http.cookiejar
import io
import json
import secrets
import string
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:5173"
checks = 0


class Session:
    def __init__(self):
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf = ""

    def request(self, path, method="GET", body=None, status=200, binary=False):
        global checks
        headers = {"Origin": BASE, "Accept": "*/*" if binary else "application/json"}
        if method != "GET":
            if not self.csrf:
                self.request("/api/auth/csrf/")
            headers["X-CSRFToken"] = self.csrf
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(), headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        data = response.read()
        assert response.status == status, f"{method} {path}: HTTP {response.status}, expected {status}"
        checks += 1
        if binary:
            assert "attachment" in response.headers["Content-Disposition"]
            return data
        envelope = json.loads(data)
        assert set(envelope) == {"status_code", "message", "data"}
        assert envelope["status_code"] == status
        if isinstance(envelope["data"], dict) and "csrfToken" in envelope["data"]:
            self.csrf = envelope["data"]["csrfToken"]
        return envelope["data"]


admin = Session()
admin.request("/api/auth/login/", "POST", {"username": "admin", "password": "test-only-password"})
assert admin.request("/api/auth/about/")["role"] == "ADMIN"
for path in ("departments", "units", "accounts", "assignments", "schemes", "form-templates", "form-versions", "entries"):
    data = admin.request(f"/api/admin/{path}/")
    assert "results" in data

suffix = secrets.token_hex(4)
department = admin.request("/api/admin/departments/", "POST", {"code": "QA_" + suffix, "name": "QA department"}, 201)
unit = admin.request("/api/admin/units/", "POST", {"department_id": department["id"], "code": "QA_UNIT_" + suffix, "name": "QA reporting unit"}, 201)
fields = [
    {"key": "count", "label": "Count", "data_type": "INTEGER", "validation_rules": {"min": 0}},
    {"key": "amount", "label": "Amount", "data_type": "DECIMAL", "validation_rules": {"decimal_places": 4}},
    {"key": "completed", "label": "Completed", "data_type": "BOOLEAN"},
]
scheme = admin.request("/api/admin/schemes/", "POST", {"department_id": department["id"], "code": "QA_SCHEME", "name": "QA Scheme", "category": "STATE", "fields": fields}, 201)
admin.request(f"/api/admin/form-versions/{scheme['draft_form_version_id']}/activate/", "POST", {})
period = admin.request("/api/admin/reporting-periods/", "POST", {"name": "QA period " + suffix, "start_date": "2026-12-01", "end_date": "2026-12-31"}, 201)
username = "qa_" + suffix
account = admin.request("/api/admin/accounts/", "POST", {"username": username, "role": "USER", "assignment": {"module": "SCHEMES", "department_id": department["id"]}}, 201)
assert account["account"]["assignments"][0]["unit_id"] == unit["id"]
user = Session()
user.request("/api/auth/login/", "POST", {"username": username, "password": account["temporary_password"]})
assert user.request("/api/auth/about/")["must_change_password"]
assert user.request("/api/my/entries/", status=403)["code"] == "password_change_required"
new_password = "Aa7!" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20))
user.request("/api/auth/change-password/", "POST", {"current_password": account["temporary_password"], "new_password": new_password, "confirm_password": new_password})
assert not user.request("/api/auth/about/")["must_change_password"]
assert len(user.request("/api/my/schemes/")) == 1
form = user.request(f"/api/my/schemes/{scheme['id']}/form/")
ids = {field["key"]: field["id"] for field in form["fields"]}
payload = {"scheme_id": scheme["id"], "unit_id": unit["id"], "form_version_id": form["form_version_id"], "period_id": period["id"], "as_of_date": "2026-12-15", "values": [{"field_id": ids["count"], "value": 0}, {"field_id": ids["amount"], "value": "12.2500"}, {"field_id": ids["completed"], "value": False}]}
saved = user.request("/api/my/entries/", "POST", payload, 201)
detail = user.request(f"/api/my/entries/{saved['id']}/")
assert any(item["value"] is False for item in detail["values"])
user.request("/api/my/entries/", "POST", payload, 409)
updated = user.request(f"/api/my/entries/{saved['id']}/", "PATCH", {"revision": 1, "values": [{"field_id": ids["count"], "value": 7}]})
assert updated["revision"] == 2
user.request(f"/api/my/entries/{saved['id']}/", "PATCH", {"revision": 1, "values": []}, 409)
user.request("/api/admin/accounts/", status=403)
admin.request("/api/admin/assignments/", "POST", {"user_id": account["account"]["id"], "unit_id": unit["id"], "module": "MAJOR_WORKS"}, 201)
project = user.request("/api/my/major-works/projects/", "POST", {"unit_id": unit["id"], "name": "QA named works project"}, 201)
assert user.request(f"/api/my/major-works/projects/{project['id']}/")["id"] == project["id"]
work_form = user.request("/api/my/major-works/form/")
work_fields = {field["key"]: field["id"] for field in work_form["fields"]}
user.request("/api/my/entries/", "POST", {"project_id": project["id"], "unit_id": unit["id"], "form_version_id": work_form["form_version_id"], "period_id": period["id"], "as_of_date": "2026-12-15", "values": [{"field_id": work_fields["description"], "value": "QA road improvement"}, {"field_id": work_fields["status"], "value": "ONGOING"}]}, 201)
scope = "?department_id=" + department["id"]
assert admin.request("/api/admin/reports/summary/" + scope)["totals"]["entry_count"] == 2
assert admin.request("/api/admin/reports/schemes/" + scope)["count"] == 1
assert admin.request("/api/admin/reports/major-works/" + scope)["count"] == 1
for export_path in ("export/", "schemes/export/", "major-works/export/"):
    csv_data = admin.request("/api/admin/reports/" + export_path + scope + "&file_type=csv", binary=True)
    assert list(csv.DictReader(io.StringIO(csv_data.decode("utf-8-sig"))))
    excel_data = admin.request("/api/admin/reports/" + export_path + scope + "&file_type=xlsx", binary=True)
    assert excel_data.startswith(b"PK")
admin.request(f"/api/admin/reporting-periods/{period['id']}/", "PATCH", {"is_open": False})
user.request(f"/api/my/entries/{saved['id']}/", "PATCH", {"revision": 2, "values": []}, 400)
user.request("/api/auth/logout/", "POST", {})
user.request("/api/auth/about/", status=403)
print(f"Passed {checks} HTTP checks through the React proxy: login/CSRF, first-login change, role access, assignments, typed entries, revisions, closed periods, Major Works and six real CSV/XLSX downloads. Production data was not used.")
