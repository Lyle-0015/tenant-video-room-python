import json

import pytest

from src.room_service import InfraiClient, InfraiError, SessionRequest, Tenant


class Reply:
    status = 200
    headers = {}

    def __init__(self, value):
        self.value = value

    def read(self):
        return json.dumps(self.value).encode()


def test_paused_tenant_cannot_receive_a_client_token():
    tenant = Tenant("northwind", "tenant-northwind-sessions", status="paused")
    request = SessionRequest(tenant, "renewal", "person-7", "A. Builder")
    client = InfraiClient(key="test-key", transport=lambda *_args, **_kwargs: Reply({"ok": True, "data": {}}))

    with pytest.raises(ValueError, match="not active"):
        client.issue_token(request)


def test_business_error_is_decoded_before_http_status():
    def transport(*_args, **_kwargs):
        raise __import__("urllib.error", fromlist=["HTTPError"]).HTTPError(
            "https://api.infrai.cc/v1/rtc/token/issue", 400, "bad request", {},
            __import__("io").BytesIO(b'{"ok":false,"error":{"code":"INVALID_ARGUMENT"}}'),
        )

    client = InfraiClient(key="test-key", transport=transport)
    with pytest.raises(InfraiError) as caught:
        client._request("POST", "/rtc/token/issue", {})
    assert caught.value.code == "INVALID_ARGUMENT"
    assert caught.value.status == 400
