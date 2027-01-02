"""
Disposable Trilium instance, used to run tests if there are no connection settings.
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Self

import requests
import yaml

__all__ = [
    "ServerError",
    "TriliumServer",
    "wait_initialized",
]

COMPOSE_PATH = Path(__file__).parents[1] / "docker-compose.yaml"
CONTAINER_DATA_DIR = "/home/node/trilium-data"

START_TIMEOUT = 600
"""
Seconds to wait for docker to start the container, including to pull its image.
"""

READY_TIMEOUT = 60
"""
Seconds to wait for Trilium to respond once its container is started.
"""

REQUEST_TIMEOUT = 30


class ServerError(Exception):
    """
    Raised if the instance can't be started.
    """


class TriliumServer:
    """
    Trilium instance in a docker container with its own compose project, port, and data
    directory, so it can't conflict with any other instance. Uses the same image as
    `docker-compose.yaml`.

    No manual setup or stored secrets are needed: a new instance is set up by the same
    requests as made by its setup pages, using a random password. An ETAPI token is then
    obtained by logging in with this password, as done by `Session` if it's given a
    password rather than a token.
    """

    host: str
    token: str
    password: str
    data_dir: Path

    def __init__(self):
        self._dir = Path(tempfile.mkdtemp(prefix="trilium-alchemy-test-"))
        self._project = f"trilium-alchemy-test-{secrets.token_hex(4)}"
        self._compose_path = self._dir / "docker-compose.yaml"
        self._port = _get_free_port()

        self.host = f"http://127.0.0.1:{self._port}"
        self.password = secrets.token_urlsafe()
        self.data_dir = self._dir / "data"

    @property
    def env(self) -> dict[str, str]:
        """
        Environment variables with connection settings, and those which make
        `docker compose` commands apply to this instance.
        """
        return {
            "TRILIUM_ALCHEMY_HOST": self.host,
            "TRILIUM_ALCHEMY_TOKEN": self.token,
            "TRILIUM_ALCHEMY_PASSWORD": self.password,
            "TRILIUM_ALCHEMY_DATA_DIR": str(self.data_dir),
            "COMPOSE_FILE": str(self._compose_path),
            "COMPOSE_PROJECT_NAME": self._project,
        }

    def start(self) -> Self:
        """
        Start the instance and get a token, removing it again upon failure.
        """
        try:
            self._write_compose()
            self._run_compose("up", "--detach", timeout=START_TIMEOUT)
            self._setup()
        except BaseException:
            self.stop()
            raise
        return self

    def stop(self):
        """
        Remove the container and its data.
        """
        try:
            if self._compose_path.is_file() and shutil.which("docker"):
                self._run_compose("down", "--volumes", timeout=READY_TIMEOUT)
        finally:
            shutil.rmtree(self._dir, ignore_errors=True)

    def _write_compose(self):
        # created here as docker would otherwise create it as root
        self.data_dir.mkdir()

        image = yaml.safe_load(COMPOSE_PATH.read_text())["services"]["trilium"]["image"]
        service = {
            "image": image,
            "environment": {
                "TRILIUM_DATA_DIR": CONTAINER_DATA_DIR,
                # tests need access to the data directory
                "USER_UID": str(os.getuid()),
                "USER_GID": str(os.getgid()),
            },
            "ports": [f"127.0.0.1:{self._port}:8080"],
            "volumes": [f"{self.data_dir}:{CONTAINER_DATA_DIR}"],
        }
        self._compose_path.write_text(
            yaml.safe_dump({"services": {"trilium": service}})
        )

    def _run_compose(self, *args: str, timeout: float):
        if not shutil.which("docker"):
            raise ServerError("docker not found")
        cmd = ["docker", "compose", "--project-name", self._project]
        cmd += ["--file", str(self._compose_path), *args]
        try:
            subprocess.run(
                cmd, check=True, capture_output=True, text=True, timeout=timeout
            )
        except subprocess.CalledProcessError as e:
            raise ServerError(f"'{' '.join(cmd)}' failed:\n{e.stderr}") from e
        except subprocess.TimeoutExpired as e:
            raise ServerError(f"'{' '.join(cmd)}' timed out") from e

    def _setup(self):
        _wait_status(self.host, initialized=False)

        self._request("POST", "/api/setup/new-document")
        wait_initialized(self.host)

        self._request(
            "POST",
            "/set-password",
            data={"password1": self.password, "password2": self.password},
            allow_redirects=False,
        )
        response = self._request(
            "POST", "/etapi/auth/login", json={"password": self.password}
        )
        self.token = response.json()["authToken"]
        self._delete_demo()

    def _delete_demo(self):
        """
        Delete the demo notes of the new database, as tests expect an empty tree.
        """
        headers = {"Authorization": self.token}
        root = self._request("GET", "/etapi/notes/root", headers=headers).json()
        for note_id in root["childNoteIds"]:
            # keep built-in notes, e.g. "_hidden"
            if not note_id.startswith("_"):
                self._request("DELETE", f"/etapi/notes/{note_id}", headers=headers)

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        try:
            response = requests.request(
                method, f"{self.host}{path}", timeout=REQUEST_TIMEOUT, **kwargs
            )
            response.raise_for_status()
        except requests.RequestException as e:
            raise ServerError(f"Failed to set up Trilium: {e}") from e
        return response


def wait_initialized(host: str):
    """
    Wait for an instance to respond and have its database loaded.
    """
    _wait_status(host, initialized=True)


def _wait_status(host: str, *, initialized: bool):
    deadline = time.monotonic() + READY_TIMEOUT
    while time.monotonic() < deadline:
        try:
            response = requests.get(f"{host}/api/setup/status", timeout=5)
            if response.ok and response.json()["isInitialized"] is initialized:
                return
        except requests.RequestException:
            pass  # not listening yet
        time.sleep(0.2)
    raise ServerError(f"Trilium at {host} wasn't ready after {READY_TIMEOUT} seconds")


def _get_free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
