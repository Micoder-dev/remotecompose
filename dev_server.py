#!/usr/bin/env python3
"""
Local dev server for the Remote Compose web editor.

What it does on top of `python3 -m http.server`:
  - Handles POST /deploy with a JSON body { screen, config }
  - Writes the JSON to config.json (or config_<screen>.json) on disk
  - Runs the JVM converter (./gradlew :server:run --args="--dir . .")
    to regenerate config.rc
  - Returns { ok: true, file } so the editor's Deploy button can show success

Run:
    python3 dev_server.py            # serves on http://localhost:8000
    python3 dev_server.py 9000       # custom port

When the editor is loaded from localhost, its Deploy button calls /deploy
here instead of the GitHub API — no token needed.
"""
import http.server
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
SERVER_DIR = ROOT / "server"


class DevHandler(http.server.SimpleHTTPRequestHandler):
    # GET inherited from SimpleHTTPRequestHandler (static file serving)

    def do_POST(self):
        if self.path != "/deploy":
            self.send_error(404, "Only POST /deploy is supported")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
        except Exception as e:
            return self._json(400, {"ok": False, "error": f"Bad JSON: {e}"})

        screen = payload.get("screen", "home")
        cfg = payload.get("config", payload)
        filename = "config.json" if screen == "home" else f"config_{screen}.json"
        target = ROOT / filename
        try:
            target.write_text(json.dumps(cfg, indent=2) + "\n")
            print(f"  · wrote {filename}")
        except Exception as e:
            return self._json(500, {"ok": False, "error": f"Write failed: {e}"})

        # Run the JVM converter via gradle. The first call is slow (Gradle init); subsequent ones are ~1-2s.
        print("  · running converter…")
        try:
            result = subprocess.run(
                ["./gradlew", "-q", "run", f"--args=--dir {ROOT} {ROOT}"],
                cwd=str(SERVER_DIR),
                capture_output=True,
                text=True,
                timeout=180,
            )
        except FileNotFoundError:
            return self._json(500, {"ok": False, "error": "./gradlew not found in server/ — is this the right project root?"})
        except subprocess.TimeoutExpired:
            return self._json(500, {"ok": False, "error": "Gradle build timed out after 180s"})

        if result.returncode != 0:
            err = (result.stderr or result.stdout or "").strip()
            print(f"  · gradle failed (rc={result.returncode})")
            if err:
                print(err[:1000])
            return self._json(500, {"ok": False, "error": err.splitlines()[-1] if err else f"gradle rc={result.returncode}"})

        print(f"  · ok ({filename} → {filename.replace('.json', '.rc')})")
        self._json(200, {"ok": True, "file": filename})

    def _json(self, code, body):
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(encoded)

    def end_headers(self):
        # Always send no-store so the browser picks up edits immediately
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        # Quieter than the default: skip 200 GETs for asset noise
        msg = fmt % args
        if " 200 " in msg and msg.startswith("\"GET "):
            return
        sys.stderr.write(f"[{self.log_date_time_string()}] {msg}\n")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    os.chdir(ROOT)
    with http.server.ThreadingHTTPServer(("", port), DevHandler) as httpd:
        print(f"Remote Compose dev server")
        print(f"  Root:    {ROOT}")
        print(f"  URL:     http://localhost:{port}")
        print(f"  Deploy:  POST /deploy  → writes config.json + runs server gradle to rebuild config.rc")
        print(f"Ctrl+C to stop.\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nBye.")


if __name__ == "__main__":
    main()
