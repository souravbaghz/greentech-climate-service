"""Azure Functions adapter (Python v2 programming model).

All business logic lives in climate_core.py - this file only maps Azure's
HttpRequest/HttpResponse and TimerRequest types onto climate_core.
"""
import json
import logging

import azure.functions as func

import climate_core as core

app = func.FunctionApp()

SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


def _respond(req: func.HttpRequest, path: str) -> func.HttpResponse:
    status, payload = core.handle(req.method, path, dict(req.params), req.get_body(),
                                  req.headers.get("content-type", ""), provider="azure-functions")
    principal = req.headers.get("x-ms-client-principal-name") or req.headers.get("x-ms-client-principal-id")
    if principal:  # set by App Service Authentication (Entra ID OAuth 2.0) when enabled
        payload["meta"]["oauth_client"] = principal
    payload["meta"]["invocation_id"] = req.headers.get("x-ms-request-id")
    logging.info(json.dumps({"path": path, "status": status, **payload["meta"]}))
    return func.HttpResponse(
        json.dumps(payload), status_code=status, mimetype="application/json",
        headers={**SECURITY_HEADERS, "X-Instance-Id": payload["meta"]["instance_id"],
                 "X-Cold-Start": str(payload["meta"]["cold_start"]).lower()})


# ---- public endpoints -------------------------------------------------------
@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/health")


@app.route(route="compute", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def compute(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/compute")


# ---- protected endpoints (function key and/or Entra ID OAuth 2.0 token) -----
@app.route(route="weather", methods=["GET"], auth_level=func.AuthLevel.FUNCTION)
def weather(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/weather")


@app.route(route="history", methods=["GET"], auth_level=func.AuthLevel.FUNCTION)
def history(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/history")


@app.route(route="countries", methods=["GET"], auth_level=func.AuthLevel.FUNCTION)
def countries(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/countries")


@app.route(route="insights", methods=["GET"], auth_level=func.AuthLevel.FUNCTION)
def insights(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/insights")


@app.route(route="process", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def process(req: func.HttpRequest) -> func.HttpResponse:
    return _respond(req, "/process")


# ---- auto-triggered job (equivalent of the EventBridge schedule on AWS) -----
@app.timer_trigger(schedule="0 0 * * * *", arg_name="timer", run_on_startup=False)
def scheduled_snapshot(timer: func.TimerRequest) -> None:
    snap = core.scheduled_snapshot()
    logging.info(json.dumps({"type": "scheduled_snapshot", **snap}))
