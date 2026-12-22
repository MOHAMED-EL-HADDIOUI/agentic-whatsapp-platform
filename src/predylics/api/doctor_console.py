"""Zero-dependency FastAPI router serving the authenticated /doctor console shell.

Never exposes medical PDFs, provider access tokens, or AI integrations.
"""

from pathlib import Path

from fastapi import APIRouter, Response

router = APIRouter(tags=["doctor-console"])

_CONSOLE_DIR = Path(__file__).resolve().parent / "console"

_SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "form-action 'self'; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def _read_asset(filename: str) -> bytes:
    path = (_CONSOLE_DIR / filename).resolve(strict=True)
    if path.parent != _CONSOLE_DIR:
        raise ValueError("Invalid console asset path")
    return path.read_bytes()


@router.get("/doctor", include_in_schema=False)
async def doctor_console_page() -> Response:
    return Response(
        content=_read_asset("index.html"),
        media_type="text/html; charset=utf-8",
        headers=_SECURITY_HEADERS,
    )


@router.get("/doctor/styles.css", include_in_schema=False)
async def doctor_console_styles() -> Response:
    return Response(
        content=_read_asset("styles.css"),
        media_type="text/css; charset=utf-8",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/doctor/app.js", include_in_schema=False)
async def doctor_console_script() -> Response:
    return Response(
        content=_read_asset("app.js"),
        media_type="application/javascript; charset=utf-8",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
