"""Small B2B session service using Infrai's REST surface."""

from __future__ import annotations

import base64
import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class Tenant:
    tenant_id: str
    bucket: str
    status: str = "active"


@dataclass(frozen=True)
class SessionRequest:
    tenant: Tenant
    room_name: str
    identity: str
    display_name: str


class InfraiClient:
    base_url = "https://api.infrai.cc/v1"

    def __init__(self, key: str | None = None, transport: Callable[..., Any] | None = None):
        self.key = key or os.environ.get("INFRAI_API_KEY", "")
        if not self.key:
            raise ValueError("INFRAI_API_KEY is required")
        self.transport = transport or urlopen

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        payload = json.dumps(body).encode() if body is not None else None
        headers = {
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "Idempotency-Key": str(uuid.uuid4()),
        }
        request = Request(self.base_url + path, data=payload, headers=headers, method=method)
        for attempt in range(4):
            try:
                response = self.transport(request, timeout=30)
                status = getattr(response, "status", 200)
                raw = response.read().decode()
            except HTTPError as error:
                status = error.code
                raw = error.read().decode()
            except URLError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
                continue
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            if status == 429:
                if attempt == 3:
                    raise InfraiError("RATE_LIMITED", envelope, status)
                time.sleep(float(getattr(response, "headers", {}).get("Retry-After", 2**attempt)))
                continue
            if status >= 500:
                if attempt == 3:
                    raise InfraiError("SERVICE_UNAVAILABLE", envelope, status)
                time.sleep(2**attempt)
                continue
            return envelope.get("data")
        raise InfraiError("REQUEST_REJECTED", {}, 500)

    def ensure_bucket(self, bucket: str) -> Any:
        return self._request("POST", "/storage/bucket/create", {"name": bucket})

    def create_room(self, request: SessionRequest) -> Any:
        return self._request("POST", "/rtc/room/create", {
            "name": request.room_name,
            "max_participants": 8,
            "empty_timeout_s": 300,
            "region": "auto",
        })

    def issue_token(self, request: SessionRequest) -> Any:
        if request.tenant.status != "active":
            raise ValueError("tenant account is not active")
        return self._request("POST", "/rtc/token/issue", {
            "room": request.room_name,
            "identity": request.identity,
            "display_name": request.display_name,
            "ttl_s": 3600,
            "can_publish": True,
            "can_subscribe": True,
        })

    def session_artifact_url(self, request: SessionRequest, name: str) -> Any:
        key = f"{request.tenant.tenant_id}/{name}"
        return self._request("POST", f"/storage/object/presign/{request.tenant.bucket}/{key}", {
            "op": "put",
            "expires_seconds": 900,
            "content_type": "application/json",
            "max_bytes": 1048576,
            "idempotency_key": str(uuid.uuid4()),
        })


def start_session(client: InfraiClient, request: SessionRequest) -> dict[str, Any]:
    client.ensure_bucket(request.tenant.bucket)
    room = client.create_room(request)
    token = client.issue_token(request)
    artifact = client.session_artifact_url(request, "session.json")
    return {"room": room, "client_token": token, "artifact_put": artifact}


def example_request() -> SessionRequest:
    tenant_id = os.environ.get("TENANT_ID", "acme")
    tenant = Tenant(tenant_id, f"tenant-{tenant_id}-sessions")
    return SessionRequest(tenant, f"demo-{uuid.uuid4().hex[:8]}", "host-1", "Account host")


if __name__ == "__main__":
    result = start_session(InfraiClient(), example_request())
    print(json.dumps(result, indent=2))
