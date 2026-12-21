#!/usr/bin/env python3
"""Stage 17 deployment verification against a running URL.

Checks a deployed (or local production-mode) API end to end:

    health -> readiness -> login -> system/status -> upload -> analysis job
    -> WebSocket progress -> job status -> session/tracks/anomalies/movement
    -> persistence -> logout

Also checks a frontend URL when given (root, login and a nested route).

Usage:
    .venv/bin/python scripts/verify_deployment.py \\
        --base-url https://neural-command.onrender.com \\
        --username admin --password "$NEURAL_ADMIN_PASSWORD" \\
        --sample samples/anomaly_clip.mp4 \\
        --frontend-url https://neural-command.vercel.app

After a service restart, verify stored results still load:
    .venv/bin/python scripts/verify_deployment.py \\
        --base-url https://neural-command.onrender.com \\
        --username admin --password "$NEURAL_ADMIN_PASSWORD" \\
        --session <session_id>

The password can also come from NEURAL_VERIFY_PASSWORD. It is never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

RESULTS: list[dict] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append({"check": name, "ok": bool(ok), "detail": detail})
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def check(name: str, ok: bool, detail: str = "") -> bool:
    record(name, ok, detail)
    return bool(ok)


def error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
        error = body.get("error", {})
        return f"HTTP {response.status_code} {error.get('code', '')} {error.get('message', '')}".strip()
    except Exception:                                  # noqa: BLE001
        return f"HTTP {response.status_code}"


def _api_root(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/api/v1"):
        base = base[: -len("/api/v1")]
    return base


def _ws_root(api_root: str) -> str:
    parts = urlsplit(api_root)
    scheme = "wss" if parts.scheme == "https" else "ws"
    return urlunsplit((scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def _cookie_header(client: httpx.Client) -> str:
    return "; ".join(f"{cookie.name}={cookie.value}"
                     for cookie in client.cookies.jar)


def _headers(client: httpx.Client, csrf: str | None) -> dict:
    headers = {}
    if csrf:
        headers["X-CSRF-Token"] = csrf
    return headers


def check_frontend(frontend_url: str) -> None:
    base = frontend_url.rstrip("/")
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        try:
            root = client.get(base + "/", headers={"Accept": "text/html"})
            ok = root.status_code == 200 and "<html" in root.text.lower()
            check("frontend root loads", ok,
                  f"HTTP {root.status_code}, {len(root.text)} bytes")
            nested = client.get(base + "/evaluation",
                                headers={"Accept": "text/html"})
            nested_ok = (nested.status_code == 200
                         and "<html" in nested.text.lower())
            check("frontend nested route refresh (/evaluation)", nested_ok,
                  f"HTTP {nested.status_code}")
            login = client.get(base + "/login", headers={"Accept": "text/html"})
            check("frontend /login route", login.status_code == 200,
                  f"HTTP {login.status_code}")
        except Exception as exc:                       # noqa: BLE001
            check("frontend reachable", False, f"{type(exc).__name__}: {exc}")


def check_session(client: httpx.Client) -> str | None:
    """Authenticated session checks; returns the session id for persistence."""
    root = _api_root(str(client.base_url))
    status = client.get("/api/v1/status")
    if check("operator status", status.status_code == 200, error_text(status)):
        body = status.json()
        check("status: backend online", body.get("backend", {}).get("ok") is True)
        check("status: database reachable",
              body.get("database", {}).get("ok") is True,
              f"schema {body.get('database', {}).get('schema')}")
        check("status: model ready",
              body.get("model", {}).get("available") is True)

    system = client.get("/api/v1/system")
    check("system endpoint", system.status_code == 200, error_text(system))

    listing = client.get("/api/v1/sessions", params={"limit": 50})
    if listing.status_code != 200:
        check("session list", False, error_text(listing))
        return None
    sessions = [item["session"] for item in listing.json().get("sessions", [])]
    if not sessions:
        check("session persistence", False, "no session is stored")
        return None
    session = sessions[0]
    check("session persistence", True, f"{len(sessions)} stored, newest {session}")

    detail = client.get(f"/api/v1/sessions/{session}")
    check("session detail", detail.status_code == 200, error_text(detail))
    summary = client.get(f"/api/v1/sessions/{session}/summary")
    check("session summary", summary.status_code == 200, error_text(summary))

    tracks = client.get(f"/api/v1/sessions/{session}/tracks")
    track_items = tracks.json().get("tracks", []) if tracks.status_code == 200 else []
    check("tracking results", tracks.status_code == 200,
          error_text(tracks) if tracks.status_code != 200
          else f"{len(track_items)} tracks")

    anomalies = client.get(f"/api/v1/sessions/{session}/anomalies")
    anomaly_items = (anomalies.json().get("events", anomalies.json().get("anomalies", []))
                     if anomalies.status_code == 200 else [])
    check("anomaly results", anomalies.status_code == 200,
          error_text(anomalies) if anomalies.status_code != 200
          else f"{len(anomaly_items)} events")

    if track_items:
        track_id = track_items[0].get("track_id", track_items[0].get("id"))
        movement = client.get(
            f"/api/v1/sessions/{session}/tracks/{track_id}/movement")
        ok = movement.status_code == 200
        detail_text = error_text(movement) if not ok else f"track {track_id}"
        if ok:
            payload = movement.json()
            detail_text += f", available={payload.get('available')}"
            ok = payload.get("available") is not False
        check("movement analysis", ok, detail_text)
        trajectory = client.get(
            f"/api/v1/sessions/{session}/tracks/{track_id}/trajectory")
        check("trajectory results", trajectory.status_code == 200,
              error_text(trajectory))
    else:
        check("movement analysis", False, "no track to inspect")

    if anomaly_items:
        first = anomaly_items[0]
        event_key = (first.get("event_id") or first.get("id")
                     or first.get("event"))
        if event_key is None:
            return session
        event_detail = client.get(
            f"/api/v1/sessions/{session}/anomalies/{event_key}")
        ok = event_detail.status_code == 200
        text = error_text(event_detail) if not ok else ""
        if ok:
            payload = event_detail.json()
            why = payload.get("why") or payload.get("explanation")
            evidence = payload.get("structured_evidence")
            ok = bool(why or evidence or payload.get("alert"))
            text = "explanation present" if ok else "no explanation/evidence"
        check("anomaly explanation", ok, text)
    return session


def verify(args: argparse.Namespace) -> int:
    api_root = _api_root(args.base_url)
    username = args.username or os.environ.get("NEURAL_VERIFY_USERNAME", "admin")
    password = args.password or os.environ.get("NEURAL_VERIFY_PASSWORD", "")
    if not password:
        print("No password. Set --password or NEURAL_VERIFY_PASSWORD.",
              file=sys.stderr)
        return 2

    with httpx.Client(base_url=api_root, timeout=120.0,
                      follow_redirects=True) as client:
        try:
            health = client.get("/health")
            body = health.json() if health.status_code == 200 else {}
            check("health endpoint", health.status_code == 200
                  and body.get("status") == "ok",
                  f"HTTP {health.status_code} version {body.get('version')}")

            ready = client.get("/ready")
            ready_body = ready.json() if ready.content else {}
            check("readiness endpoint", ready.status_code == 200
                  and ready_body.get("status") == "ready",
                  f"HTTP {ready.status_code} status {ready_body.get('status')}")
        except Exception as exc:                       # noqa: BLE001
            check("API reachable", False, f"{type(exc).__name__}: {exc}")
            return 1

        auth_status = client.get("/api/v1/auth/status")
        check("auth status", auth_status.status_code == 200,
              error_text(auth_status))

        login = client.post("/api/v1/auth/login",
                            json={"username": username, "password": password})
        if not check("login", login.status_code == 200, error_text(login)):
            return 1
        login_body = login.json()
        csrf = login_body.get("csrf_token") or client.cookies.get("nc_csrf")
        check("csrf token issued", bool(csrf))

        me = client.get("/api/v1/auth/me")
        check("authenticated identity", me.status_code == 200, error_text(me))

        if args.session:
            found = client.get(f"/api/v1/sessions/{args.session}")
            check("stored session after restart",
                  found.status_code == 200, error_text(found))
            if found.status_code == 200:
                tracks = client.get(f"/api/v1/sessions/{args.session}/tracks")
                sessions = client.get("/api/v1/sessions", params={"limit": 200})
                listed = any(item["session"] == args.session
                             for item in sessions.json().get("sessions", []))
                check("stored session still listed", listed)
                check("stored tracks still readable",
                      tracks.status_code == 200, error_text(tracks))
            _logout(client, csrf)
            return _finish(args)

        if args.skip_analysis:
            check_session(client)
            _logout(client, csrf)
            return _finish(args)

        sample = Path(args.sample)
        if not sample.is_file():
            check("sample clip exists", False, str(sample))
            return _finish(args)
        with sample.open("rb") as handle:
            upload = client.post(
                "/api/v1/videos/upload",
                files={"file": (sample.name, handle, "video/mp4")},
                headers=_headers(client, csrf))
        if not check("video upload", upload.status_code in (200, 201),
                     error_text(upload)):
            return _finish(args)
        upload_id = upload.json().get("upload_id")
        check("upload id returned", bool(upload_id), str(upload_id))

        job_body: dict = {"source": {"kind": "upload", "ref": upload_id}}
        if args.max_frames:
            job_body["max_frames"] = args.max_frames
        job_response = client.post("/api/v1/jobs", json=job_body,
                                   headers=_headers(client, csrf))
        if not check("analysis job created",
                     job_response.status_code in (200, 201, 202),
                     error_text(job_response)):
            return _finish(args)
        created = job_response.json()
        job = created.get("job", created)
        job_id = job.get("job_id")
        session_id = job.get("session_id")
        check("job id returned", bool(job_id), str(job_id))

        ws_ok, ws_detail = _check_websocket(api_root, client, job_id, args)
        check("websocket progress", ws_ok, ws_detail)

        final = _wait_job(client, job_id, timeout_s=args.timeout)
        state = final.get("state") if final else None
        check("analysis job status", state == "completed",
              f"state {state}" + (
                  f" error {final.get('error')}" if final and final.get("error") else ""))
        result = final.get("result") if final else None
        if result:
            check("object results", (result.get("observations") or 0) > 0,
                  f"observations {result.get('observations')}")
            check("tracking result count", (result.get("tracks") or 0) > 0,
                  f"tracks {result.get('tracks')}")
            levels = result.get("levels") or {}
            check("anomaly levels reported", bool(levels),
                  ", ".join(f"{key} {value}" for key, value in levels.items())
                  if levels else "no levels reported")

        session = session_id or (result or {}).get("session_id")
        if session:
            detail = client.get(f"/api/v1/sessions/{session}")
            check("session detail", detail.status_code == 200,
                  error_text(detail))
            tracks = client.get(f"/api/v1/sessions/{session}/tracks")
            track_items = (tracks.json().get("tracks", [])
                           if tracks.status_code == 200 else [])
            check("tracking results readable", tracks.status_code == 200
                  and len(track_items) > 0,
                  f"{len(track_items)} tracks" if tracks.status_code == 200
                  else error_text(tracks))
            anomalies = client.get(f"/api/v1/sessions/{session}/anomalies")
            anomaly_items = (anomalies.json().get(
                "events", anomalies.json().get("anomalies", []))
                if anomalies.status_code == 200 else [])
            check("anomaly results readable", anomalies.status_code == 200,
                  f"{len(anomaly_items)} events" if anomalies.status_code == 200
                  else error_text(anomalies))
            if track_items:
                track_id = track_items[0].get("track_id",
                                              track_items[0].get("id"))
                movement = client.get(
                    f"/api/v1/sessions/{session}/tracks/{track_id}/movement")
                ok = movement.status_code == 200 and \
                    movement.json().get("available") is not False
                check("movement analysis readable", ok,
                      error_text(movement) if movement.status_code != 200
                      else f"track {track_id}")
            if anomaly_items:
                first = anomaly_items[0]
                event_key = (first.get("event_id") or first.get("id")
                             or first.get("event"))
                if event_key is not None:
                    detail_event = client.get(
                        f"/api/v1/sessions/{session}/anomalies/{event_key}")
                    ok = detail_event.status_code == 200
                    detail_text = (error_text(detail_event) if not ok else "")
                    if ok:
                        payload = detail_event.json()
                        explained = bool(
                            payload.get("why") or payload.get("explanation")
                            or payload.get("structured_evidence")
                            or payload.get("alert"))
                        ok = explained
                        detail_text = ("explanation present" if explained
                                       else "no explanation/evidence")
                    check("anomaly explanation readable", ok, detail_text)
            listing = client.get("/api/v1/sessions", params={"limit": 200})
            listed = (listing.status_code == 200 and any(
                item["session"] == session
                for item in listing.json().get("sessions", [])))
            check("database persistence", listed,
                  f"session {session} is listed")

        _logout(client, csrf)
    return _finish(args)


def _check_websocket(api_root: str, client: httpx.Client, job_id: str,
                     args: argparse.Namespace) -> tuple[bool, str]:
    try:
        from websockets.sync.client import connect
    except Exception:                                  # noqa: BLE001
        return False, "websockets package is not installed"
    url = f"{_ws_root(api_root)}/api/v1/jobs/{job_id}/ws"
    headers = {"Cookie": _cookie_header(client)}
    if args.origin:
        headers["Origin"] = args.origin
    messages = 0
    states: list[str] = []
    try:
        with connect(url, additional_headers=headers,
                     open_timeout=15, close_timeout=5) as socket:
            deadline = time.monotonic() + min(args.timeout, 120)
            while time.monotonic() < deadline:
                try:
                    raw = socket.recv(timeout=max(1.0, deadline - time.monotonic()))
                except TimeoutError:
                    break
                except Exception:                      # noqa: BLE001
                    break
                payload = json.loads(raw)
                messages += 1
                snapshot = payload.get("job", payload)
                if snapshot.get("state"):
                    states.append(snapshot["state"])
                if snapshot.get("state") in ("completed", "failed",
                                             "cancelled"):
                    break
        ok = messages > 0 and ("completed" in states or "failed" in states)
        return ok, f"{messages} messages, states {sorted(set(states))}"
    except Exception as exc:                           # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:160]}"


def _wait_job(client: httpx.Client, job_id: str, *, timeout_s: float) -> dict | None:
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")
        if response.status_code == 200:
            body = response.json()
            last = body.get("job", body)
            if last.get("state") in ("completed", "failed", "cancelled"):
                return last
        time.sleep(1.0)
    return last


def _logout(client: httpx.Client, csrf: str | None) -> None:
    response = client.post("/api/v1/auth/logout",
                           headers=_headers(client, csrf))
    check("logout", response.status_code == 200, error_text(response))


def _finish(args: argparse.Namespace) -> int:
    failed = [item for item in RESULTS if not item["ok"]]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps({
            "base_url": args.base_url,
            "frontend_url": args.frontend_url,
            "passed": len(RESULTS) - len(failed),
            "failed": len(failed),
            "results": RESULTS,
        }, indent=2), encoding="utf-8")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True,
                        help="API base, for example https://api.onrender.com")
    parser.add_argument("--frontend-url",
                        help="Optional console URL, for example Vercel")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default=None)
    parser.add_argument("--sample", default="samples/anomaly_clip.mp4")
    parser.add_argument("--max-frames", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--origin", default=None,
                        help="Browser Origin to send on the WebSocket")
    parser.add_argument("--session", default=None,
                        help="Only verify that this stored session still loads")
    parser.add_argument("--skip-analysis", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()
    if args.frontend_url:
        check_frontend(args.frontend_url)
    return verify(args)


if __name__ == "__main__":
    raise SystemExit(main())
