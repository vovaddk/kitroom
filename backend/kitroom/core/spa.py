from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.http import require_safe

NOT_BUILT = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Kitroom</title>
<h1>The API is running</h1>
<p>The interface is not built yet. Run <code>npm ci</code> and <code>npm run build</code>
in the <code>frontend</code> folder and start the server again.</p></html>"""


@require_safe
def index(request: HttpRequest) -> HttpResponse:
    page = Path(settings.FRONTEND_DIST) / "index.html"
    if "." in request.path.rsplit("/", 1)[-1] and not request.path.startswith("/a/"):
        return HttpResponse(status=404)  # a missing file, not a page of the interface
    body = page.read_text(encoding="utf-8") if page.is_file() else NOT_BUILT
    return HttpResponse(body, headers={"Cache-Control": "no-cache"})


@require_safe
def health(request: HttpRequest) -> JsonResponse:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"ok": True})
