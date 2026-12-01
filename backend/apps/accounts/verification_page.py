"""Public verification form for the Android-only deployment's email links."""

import secrets

from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def verification_page(request):
    nonce = secrets.token_urlsafe(24)
    response = render(request, "accounts/verify.html", {"nonce": nonce})
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["Content-Security-Policy"] = (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    return response
