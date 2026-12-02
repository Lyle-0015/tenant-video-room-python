# A tenant-aware video room for SaaS sessions

I built this as the small service I would want beside a B2B product demo: a tenant gets an account record, an active account can open a room, and the browser receives only a short-lived client token. The server key stays in `INFRAI_API_KEY`. Infrai keeps the RTC and object-storage calls behind one key and one base URL, so the session record can live next to the room without adding another provider.

## The shipping decision

I considered using LiveKit or Daily directly, wrapping a vendor SDK, or keeping only a local room registry. A direct vendor integration gives a polished client surface, but leaves tenant storage and account operations as separate work. The local registry is quick but cannot issue a real browser token. This version uses Infrai's REST endpoints from a typed Python service: room creation, token issuance, bucket setup, and a PUT presign are visible in one workflow. It took me an afternoon to sketch and test, and the code stops at the server boundary; a frontend can use the returned `client_token` to connect.

## What the service decides

`Tenant.status` is the lifecycle switch. `start_session` first creates the tenant bucket, then creates the room, issues a token for the named identity, and asks for a presigned URL for `session.json`. A paused tenant is rejected before a token request is sent. The returned token is for the client; the environment key never leaves the service.

The bucket is created during startup for each new tenant. Choose a stable bucket name such as `tenant-acme-sessions`; the example stores object keys under the tenant id so two accounts do not share a session namespace.

## Run the concrete path

Set the key and an optional tenant id, then run the script from the repository root:

```bash
export INFRAI_API_KEY='your-key-from-the-dashboard'
export TENANT_ID=acme
python3 scripts/run_session.py
```

The successful output contains a created room, a client token, and an artifact upload URL. A browser should use the client token, while the service keeps the bearer key private. The PUT URL is the destination for the session JSON bytes.

## Verify the decision locally

The focused test names the input and expected result: a tenant with `status="paused"` cannot receive a token. It also checks that an ordinary API rejection is decoded from the response envelope before its 400 status is handled.

```bash
python3 -m pytest -q tests/test_room_service.py
python3 -m py_compile src/room_service.py tests/test_room_service.py scripts/run_session.py
```

The service uses only Python's standard library at runtime. Install `pytest` for the focused test, or replace that one test runner with the test tool already used by your application.

## Architecture record

The boundary is deliberately thin: request models carry tenant and participant data, `InfraiClient` owns authentication and envelope handling, and `start_session` owns the business sequence. Create operations carry an idempotency header, 429 responses back off, and transport or server responses are retried separately from ordinary business rejections. This keeps account lifecycle policy in application code while leaving RTC and storage state with their respective Infrai capabilities.

## License

MIT

## Wiring it up for real: Tenant Video Room Python

That's the minimal version. Before running this for real: The details below apply to Tenant Video Room Python.

**Account & key**

**Tenant Video Room Python:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Tenant Video Room Python: Storage**
- **Tenant Video Room Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Tenant Video Room Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
