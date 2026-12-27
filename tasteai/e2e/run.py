"""Boot an isolated loopback server and run all browser journeys."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler


def main():
    root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as folder:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith("TASTEAI_")}
        env.update(DEMO_URL=f"http://127.0.0.1:{port}", TASTEAI_ENV="test",
                   TASTEAI_DATABASE_URL="sqlite:///" + (Path(folder) / "browser.db").as_posix(),
                   TASTEAI_SECRET_KEY=secrets.token_urlsafe(48), TASTEAI_AUTO_CREATE_SCHEMA="true",
                   TASTEAI_ALLOW_LLM="false", TASTEAI_ALLOW_EXTERNAL_EMBEDDINGS="false",
                   TASTEAI_ALLOW_EXTERNAL_OCR="false", TASTEAI_RESTAURANT_PROVIDER="demo",
                   TASTEAI_ALLOW_PAID_PLACES_LOOKUPS="false")
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "tasteai.app:app",
                                   "--host", "127.0.0.1", "--port", str(port)], cwd=root, env=env)
        try:
            opener = build_opener(ProxyHandler({}))
            for _ in range(120):
                if server.poll() is not None:
                    raise RuntimeError("Test server stopped during startup")
                try:
                    with opener.open(env["DEMO_URL"] + "/api/v1/ready", timeout=2):
                        break
                except OSError:
                    time.sleep(.25)
            else:
                raise RuntimeError("Catalog never became ready")
            scripts = ["smoke", "setup_flow", "discovery", "account"]
            if env.get("AXE_PATH"):
                scripts.append("accessibility")
            for script in scripts:
                subprocess.run([sys.executable, f"tasteai/e2e/{script}.py"], env=env, cwd=root,
                               check=True, timeout=120)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
