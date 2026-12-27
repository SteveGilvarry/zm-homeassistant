#!/usr/bin/env python3
"""Install the integration in a real Home Assistant container and check it works.

The pytest suite runs on the Home Assistant release its test kit was built
for, which can be months behind. This runs any release: it starts the official
container, adds the integration through its own setup form (so Home Assistant
installs aiozoneminder from PyPI, as it does for users), then checks that every
camera is there and that the integration logged no errors and used nothing Home
Assistant has deprecated.

    pip install aiohttp
    python scripts/smoke_ha.py --image homeassistant/home-assistant:stable

By default it talks to a stand-in zm-api serving the test suite's data. To use
a real server, pass --backend and --url, with the login in ZM_LIVE_USER and
ZM_LIVE_PASSWORD. From inside the container this computer is
host.docker.internal.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types
from typing import Any

import aiohttp
from aiohttp import web

ROOT = Path(__file__).resolve().parent.parent
CLIENT_ID = "http://smoke.test/"
START_TIMEOUT = 180


def load_test_data() -> types.ModuleType:
    """Load tests/const.py without Home Assistant, which it takes names from."""

    class _Names(types.ModuleType):
        def __getattr__(self, name: str) -> str:
            if name.startswith("__"):
                raise AttributeError(name)
            return name.lower()

    for name in (
        "homeassistant",
        "homeassistant.const",
        "custom_components",
        "custom_components.zoneminder",
        "custom_components.zoneminder.const",
    ):
        sys.modules.setdefault(name, _Names(name))
    spec = importlib.util.spec_from_file_location(
        "smoke_data", ROOT / "tests" / "const.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stand_in_zm_api(data: types.ModuleType) -> web.Application:
    """Serve what the integration asks zm-api for during setup, WHEP included."""
    app = web.Application()

    def reply(payload: Any) -> Any:
        async def handler(_request: web.Request) -> web.Response:
            return web.json_response(payload)

        return handler

    async def whep(_request: web.Request) -> web.Response:
        return web.Response(status=415, text="not application/sdp")

    tokens = {
        "access_token": "access-token",
        "refresh_token": "refresh-token",
        "token_type": "Bearer",
        "expire_in": 600,
    }
    app.router.add_post("/api/v3/auth/login", reply(tokens))
    app.router.add_post("/api/v3/auth/refresh", reply(tokens))
    app.router.add_post("/api/v3/live/{id}/webrtc/whep", whep)
    for path, payload in {
        "host/getVersion": data.VERSION_RESPONSE,
        "monitors": data.paginated(data.MONITORS),
        "monitor-status": data.paginated(data.MONITOR_STATUS),
        "events": data.paginated(data.EVENTS),
        "event-summaries/{id}": data.EVENT_SUMMARY,
        "system/status": data.SYSTEM_STATUS,
        "storage": data.paginated(data.STORAGE),
        "configs": data.paginated(data.CONFIGS),
        "states": data.paginated(data.RUN_STATES),
        "control_presets": data.paginated([]),
    }.items():
        app.router.add_get(f"/api/v3/{path}", reply(payload))
    return app


def docker(*args: str) -> str:
    """Run a docker command and return what it printed."""
    done = subprocess.run(["docker", *args], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"docker {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def container_logs(container: str) -> str:
    """Return everything Home Assistant has printed."""
    done = subprocess.run(["docker", "logs", container], capture_output=True, text=True)
    return re.sub(r"\x1b\[[0-9;]*m", "", done.stdout + done.stderr)


def start_home_assistant(image: str, configuration: str) -> tuple[str, str]:
    """Start a container with the integration in it; return its id and address."""
    container = docker(
        "create",
        "-p",
        "127.0.0.1::8123",
        "--add-host",
        "host.docker.internal:host-gateway",
        image,
    )
    try:
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "config"
            config.mkdir()
            (config / "configuration.yaml").write_text(configuration)
            docker("cp", f"{config}/.", f"{container}:/config")
        docker("cp", str(ROOT / "custom_components"), f"{container}:/config/")
        docker("start", container)
        port = docker("port", container, "8123/tcp").splitlines()[0].rsplit(":", 1)[1]
    except BaseException:
        docker("rm", "-f", "-v", container)
        raise
    return container, f"http://127.0.0.1:{port}"


async def sign_in(session: aiohttp.ClientSession, base: str) -> str:
    """Wait for Home Assistant, create its first user, return an access token."""
    user = {
        "client_id": CLIENT_ID,
        "name": "Smoke",
        "username": "smoke",
        "password": "smoke-test-only",
        "language": "en",
    }
    async with asyncio.timeout(START_TIMEOUT):
        while True:
            try:
                async with session.post(
                    f"{base}/api/onboarding/users", json=user
                ) as response:
                    if response.status == 200:
                        code = (await response.json())["auth_code"]
                        break
            except aiohttp.ClientError:
                pass
            await asyncio.sleep(1)
    form = {"client_id": CLIENT_ID, "grant_type": "authorization_code", "code": code}
    async with session.post(f"{base}/auth/token", data=form) as response:
        response.raise_for_status()
        return (await response.json())["access_token"]


async def add_integration(
    session: aiohttp.ClientSession, base: str, answers: dict[str, Any]
) -> None:
    """Fill in the integration's setup form."""
    url = f"{base}/api/config/config_entries/flow"
    async with session.post(url, json={"handler": "zoneminder"}) as response:
        if response.status != 200:
            raise RuntimeError(
                f"the setup form didn't open: {response.status} {await response.text()}"
            )
        flow = await response.json()
    async with session.post(f"{url}/{flow['flow_id']}", json=answers) as response:
        result = await response.json()
    if result.get("type") != "create_entry":
        raise RuntimeError(f"setup was refused: {result.get('errors') or result}")


class HomeAssistantSocket:
    """Just enough of the websocket API."""

    def __init__(self, socket: aiohttp.ClientWebSocketResponse) -> None:
        """Wrap a connected socket."""
        self._socket = socket
        self._id = 0

    async def sign_in(self, token: str) -> None:
        """Answer the server's request for a token."""
        await self._socket.receive_json()
        await self._socket.send_json({"type": "auth", "access_token": token})
        if (await self._socket.receive_json())["type"] != "auth_ok":
            raise RuntimeError("Home Assistant refused the token")

    async def call(self, command: str, **data: Any) -> Any:
        """Send a command and return its result."""
        self._id += 1
        await self._socket.send_json({"id": self._id, "type": command, **data})
        while (message := await self._socket.receive_json()).get("id") != self._id:
            pass
        if not message["success"]:
            raise RuntimeError(f"{command}: {message['error']}")
        return message["result"]


async def check(
    ha: HomeAssistantSocket, expect_cameras: int | None, expect_webrtc: bool
) -> list[str]:
    """Return what is wrong with the installed integration."""
    async with asyncio.timeout(60):
        while True:
            entry = (await ha.call("config_entries/get", domain="zoneminder"))[0]
            if entry["state"] not in ("not_loaded", "setup_in_progress"):
                break
            await asyncio.sleep(1)
    if entry["state"] != "loaded":
        return [f"the entry is {entry['state']}: {entry['reason']}"]

    # Platforms add their entities just after the entry loads.
    await asyncio.sleep(5)
    registry = await ha.call("config/entity_registry/list")
    ours = [e for e in registry if e["platform"] == "zoneminder"]
    states = {s["entity_id"]: s["state"] for s in await ha.call("get_states")}
    kinds = Counter(e["entity_id"].split(".")[0] for e in ours)
    print("entities:", ", ".join(f"{n} {kind}" for kind, n in sorted(kinds.items())))

    problems = []
    cameras = [e["entity_id"] for e in ours if e["entity_id"].startswith("camera.")]
    if not cameras or (expect_cameras is not None and len(cameras) != expect_cameras):
        problems.append(f"{len(cameras)} cameras, expected {expect_cameras or 'some'}")
    for entity_id in cameras:
        state = states.get(entity_id, "missing")
        types_ = (await ha.call("camera/capabilities", entity_id=entity_id))[
            "frontend_stream_types"
        ]
        print(f"{entity_id}: {state}, {sorted(types_)}")
        if state in ("missing", "unavailable"):
            problems.append(f"{entity_id} is {state}")
        if expect_webrtc and "web_rtc" not in types_:
            problems.append(f"{entity_id} doesn't offer WebRTC")
    return problems


async def run(args: argparse.Namespace) -> int:
    """Run the check and return the exit code."""
    runner = None
    if args.url:
        answers = {
            "backend": args.backend,
            "host": args.url,
            "username": os.environ["ZM_LIVE_USER"],
            "password": os.environ["ZM_LIVE_PASSWORD"],
        }
        cameras, webrtc = None, args.expect_webrtc
    else:
        data = load_test_data()
        runner = web.AppRunner(stand_in_zm_api(data), access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", 0)
        await site.start()
        port = runner.addresses[0][1]
        answers = {
            "backend": "v3",
            "host": f"http://host.docker.internal:{port}",
            "username": "admin",
            "password": "hunter2",
        }
        cameras, webrtc = len(data.MONITORS), True
    answers |= {"verify_ssl": True, "mqtt_enabled": False}

    container, base = start_home_assistant(args.image, "default_config:\n")
    try:
        async with aiohttp.ClientSession() as session:
            try:
                token = await sign_in(session, base)
                session.headers["Authorization"] = f"Bearer {token}"
                async with session.get(f"{base}/api/config") as response:
                    print("Home Assistant", (await response.json())["version"])
                await add_integration(session, base, answers)
                async with session.ws_connect(f"{base}/api/websocket") as socket:
                    ha = HomeAssistantSocket(socket)
                    await ha.sign_in(token)
                    problems = await check(ha, cameras, webrtc)
            except (RuntimeError, TimeoutError, aiohttp.ClientError) as err:
                problems = [str(err) or type(err).__name__]
        logs = container_logs(container)
        problems += [
            f"logged: {line}"
            for line in logs.splitlines()
            if (" ERROR " in line and "zoneminder" in line.lower())
            or "Detected that custom integration 'zoneminder'" in line
        ]
    finally:
        docker("rm", "-f", "-v", container)
        if runner:
            await runner.cleanup()

    for problem in problems:
        print("FAIL", problem)
    if problems:
        print("\nLast of the Home Assistant log:", *logs.splitlines()[-40:], sep="\n")
        return 1
    print("PASS")
    return 0


def main() -> int:
    """Read the arguments and run."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", default="homeassistant/home-assistant:stable")
    parser.add_argument("--backend", choices=("v3", "legacy"), default="v3")
    parser.add_argument("--url", help="a real ZoneMinder, instead of the stand-in")
    parser.add_argument("--expect-webrtc", action="store_true")
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
