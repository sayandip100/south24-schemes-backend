"""Disposable browser-QA backend. All data lives in isolated in-memory SQLite.

Not part of deployment. Run from the frontend checkout only for UI verification.
"""
import os
from pathlib import Path
import sys

backend = Path(r"D:\south24-schemes\backend")
sys.path.insert(0, str(backend))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"
import django
django.setup()
from django.conf import settings
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.db import connection
from wsgiref.simple_server import make_server, WSGIRequestHandler, WSGIServer

assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
assert settings.DATABASES["default"]["NAME"] == ":memory:"
assert "locmem" in settings.CACHES["sessions"]["BACKEND"]
call_command("migrate", interactive=False, verbosity=0)
from reporting.test_report_api import ReportAPITests
ReportAPITests.setUpTestData()
class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        # Do not print request bodies, session cookies or credentials.
        pass
class QueuedServer(WSGIServer):
    # React can start several independent reads at once; queue them while the
    # single-threaded in-memory QA database serves them safely.
    request_queue_size = 128
print("Disposable QA backend: http://127.0.0.1:18890 (in-memory data only)", flush=True)
with make_server("127.0.0.1", 18890, get_wsgi_application(), handler_class=QuietRequestHandler, server_class=QueuedServer) as server:
    server.serve_forever()
