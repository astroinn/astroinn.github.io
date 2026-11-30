"""Verify a deployment webhook and activate the published static site."""
import fcntl
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path, PurePosixPath
from urllib.request import urlopen


DATA = Path("/opt/astroinn-blog/data")
REPO = "astroinn/astroinn.github.io"


def switch_link(name, destination):
    pending = DATA / (name + ".new")
    pending.unlink(missing_ok=True)
    pending.symlink_to(destination)
    pending.replace(DATA / name)


def unpack(archive, destination):
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not (member.isdir() or member.isfile()):
                raise ValueError(f"Unexpected archive entry: {member.name}")
            parts = path.parts[1:]
            if not parts:
                if member.isdir():
                    continue
                raise ValueError("Unexpected file at archive root")
            target = destination.joinpath(*parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)


def deploy():
    os.umask(0o022)
    releases = DATA / "releases"
    releases.mkdir(exist_ok=True)
    with (DATA / "pull.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        endpoint = f"https://api.github.com/repos/{REPO}/git/ref/heads/server-site"
        with urlopen(endpoint, timeout=12) as response:
            revision = json.load(response)["object"]["sha"]
        if not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("Invalid release revision")
        current = DATA / "current"
        previous_target = os.readlink(current) if current.is_symlink() else None
        target = f"releases/{revision}"
        if previous_target == target:
            return
        release = DATA / target
        if not release.exists():
            with tempfile.TemporaryDirectory(prefix=".staging-", dir=releases) as temporary:
                stage = Path(temporary)
                archive = stage / "site.tar.gz"
                url = f"https://codeload.github.com/{REPO}/tar.gz/{revision}"
                with urlopen(url, timeout=28) as response, archive.open("wb") as output:
                    shutil.copyfileobj(response, output)
                files = stage / "files"
                files.mkdir()
                unpack(archive, files)
                if (files / "index.html").stat().st_size == 0:
                    raise ValueError("Empty index")
                files.rename(release)
        if (release / "index.html").stat().st_size == 0:
            raise ValueError("Empty index")
        if previous_target:
            switch_link("previous", previous_target)
        switch_link("current", target)
        print(f"Activated release {revision}")


def serve():
    secret = Path("/run/secrets/webhook-key").read_bytes().strip()
    if len(secret) < 32:
        raise ValueError("Webhook key must have at least 32 bytes")

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def do_GET(self):
            self.reply(204 if self.path == "/healthz" else 404)

        def do_POST(self):
            if self.path != "/_deploy/blog":
                return self.reply(404)
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0])
                    or self.headers.get("Transfer-Encoding")):
                return self.reply(400)
            size = int(lengths[0])
            if not 0 < size <= 1024:
                return self.reply(413)

            body = self.rfile.read(size)
            expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
            signature = self.headers.get("X-Hub-Signature-256", "")
            if not re.fullmatch(r"sha256=[a-f0-9]{64}", signature):
                return self.reply(403)
            if not hmac.compare_digest(expected, signature):
                return self.reply(403)

            try:
                timestamp = json.loads(body)["timestamp"]
            except (UnicodeDecodeError, ValueError, KeyError, TypeError):
                return self.reply(400)
            if type(timestamp) is not int or abs(time.time() - timestamp) > 300:
                return self.reply(403)

            try:
                subprocess.run(
                    [sys.executable, "-B", "-u", __file__, "sync"],
                    stdin=subprocess.DEVNULL,
                    timeout=70,
                    check=True,
                )
            except (OSError, subprocess.SubprocessError) as error:
                print(f"Deployment failed: {error}", file=sys.stderr, flush=True)
                return self.reply(503)
            return self.reply(204)

        def reply(self, status):
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_request(self, code="-", size="-"):
            if self.path != "/healthz" or code != 204:
                super().log_request(code, size)

    with HTTPServer(("0.0.0.0", 8097), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    if sys.argv[1:] == ["sync"]:
        deploy()
    elif len(sys.argv) == 1:
        serve()
    else:
        raise SystemExit("Usage: deploy.py [sync]")
