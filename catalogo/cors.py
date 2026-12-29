"""Calls from the web page (cross-origin requests), as in BrainMaster's cors.py.

The page of the site is at another address than the service: the browser lets
it call the service only when the answers say so (Access-Control-* headers).
A call with JSON or with the Authorization header is preceded by an OPTIONS
request (the preflight), which carries no credentials: it is answered here,
before any check.

The pages allowed are in the configuration, ``cors_origins``: a list of
origins such as "https://example.org" (scheme, host and port), or "*" for any
page. Empty: no header, and no page can call the service.
"""
from flask import Flask, Response, request

METODI = "GET, POST, OPTIONS"
INTESTAZIONI = "Content-Type, Authorization"
DURATA = "600"


def origini(valore):
    """The allowed origins as a clean list (a single string is one origin)."""
    if not valore:
        return []
    if isinstance(valore, str):
        valore = [valore]
    return [o.strip().rstrip("/") for o in valore if isinstance(o, str) and o.strip()]


def installa(app: Flask, valore):
    ammesse = origini(valore)
    if not ammesse:
        return ammesse

    def preliminare():
        return request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers

    @app.before_request
    def _preliminare():
        if preliminare():
            return Response(status=204)
        return None

    @app.after_request
    def _intestazioni(risposta: Response) -> Response:
        origine = request.headers.get("Origin", "")
        if not origine or not ("*" in ammesse or origine in ammesse):
            return risposta
        risposta.headers["Access-Control-Allow-Origin"] = origine
        risposta.vary.add("Origin")
        if preliminare():
            risposta.headers["Access-Control-Allow-Methods"] = METODI
            risposta.headers["Access-Control-Allow-Headers"] = INTESTAZIONI
            risposta.headers["Access-Control-Max-Age"] = DURATA
            if request.headers.get("Access-Control-Request-Private-Network") == "true":
                risposta.headers["Access-Control-Allow-Private-Network"] = "true"
        return risposta

    return ammesse
