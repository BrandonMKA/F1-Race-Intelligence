"""Serve a new private candidate on loopback for the offline browser harnesses."""

import argparse
import gzip
import io
import subprocess
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pipeline.v2.static_delivery import ROOT, stage


class StaticFiles(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_head(self):
        file = Path(self.translate_path(self.path))
        if file.is_dir():
            file = file / "index.html"
        if not file.is_file() or not file.resolve().is_relative_to(
            Path(self.directory).resolve()
        ):
            self.send_error(404)
            return None
        data = file.read_bytes()
        zipped = file.suffix in {
            ".js",
            ".json",
            ".css",
            ".html",
            ".svg",
        } and "gzip" in self.headers.get("Accept-Encoding", "")
        if zipped:
            data = gzip.compress(data, compresslevel=6, mtime=0)
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(file)))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", "no-cache")
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        return io.BytesIO(data)


class Server(ThreadingHTTPServer):
    request_queue_size = 128

    def finish_request(self, request, client_address):
        try:
            super().finish_request(request, client_address)
        except (ConnectionResetError, BrokenPipeError):
            # Browser navigation can cancel pending response bodies.
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True)
    parser.add_argument("--build", type=Path, default=ROOT / "frontend/dist")
    parser.add_argument(
        "--suite", choices=["browser", "experience", "both"], default="both"
    )
    args = parser.parse_args()
    suites = ["experience", "browser"] if args.suite == "both" else [args.suite]
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp) / "site"
        report = stage(
            args.build,
            ROOT / "frontend/telemetry-packed",
            out,
            [args.event],
            250_000_000,
            True,
            compact=True,
        )
        print("Private review", report["bytes"], "bytes", flush=True)
        failed = []
        with Server(
            ("127.0.0.1", 4174), partial(StaticFiles, directory=str(out))
        ) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for suite in suites:
                    status = subprocess.run(
                        ["node", f"scripts/{suite}-qualification.mjs", "/", args.event],
                        cwd=ROOT / "frontend",
                        check=False,
                        timeout=1200,
                    )
                    if status.returncode:
                        failed.append(suite)
            finally:
                server.shutdown()
        if failed:
            raise SystemExit(f"Failed qualification: {failed}")


if __name__ == "__main__":
    main()
