"""AWS Lambda adapter (API Gateway HTTP API, payload format 2.0 / Function URL).

All business logic lives in climate_core.py - this file only translates the
Lambda event into a call to climate_core.handle() and back.
"""
import base64
import json
import logging

import climate_core as core

log = logging.getLogger()
log.setLevel(logging.INFO)

SECURITY_HEADERS = {
    "Content-Type": "application/json",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


def lambda_handler(event, context):
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method") or event.get("httpMethod", "GET")
    path = event.get("rawPath") or event.get("path") or "/"
    stage = event.get("requestContext", {}).get("stage")
    if stage and stage != "$default" and path.startswith(f"/{stage}"):
        path = path[len(stage) + 1:]
    body = event.get("body")
    if body and event.get("isBase64Encoded"):
        body = base64.b64decode(body)
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}

    status, payload = core.handle(method, path, event.get("queryStringParameters") or {},
                                  body, headers.get("content-type", ""), provider="aws-lambda")
    if context is not None:
        payload["meta"]["request_id"] = getattr(context, "aws_request_id", None)
        payload["meta"]["memory_mb"] = getattr(context, "memory_limit_in_mb", None)
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if claims:  # OAuth 2.0 access token validated by API Gateway JWT authorizer
        payload["meta"]["oauth_client"] = claims.get("client_id")
    log.info(json.dumps({"path": path, "status": status, **payload["meta"]}))
    return {"statusCode": status,
            "headers": {**SECURITY_HEADERS,
                        "X-Instance-Id": payload["meta"]["instance_id"],
                        "X-Cold-Start": str(payload["meta"]["cold_start"]).lower()},
            "body": json.dumps(payload)}


def scheduled_handler(event, context):
    """Auto-triggered by an EventBridge schedule (see template.yaml)."""
    snap = core.scheduled_snapshot()
    log.info(json.dumps({"type": "scheduled_snapshot", **snap}))
    return snap
