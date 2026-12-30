"""Run the Swift transport against a new, loopback-only firmware simulator."""

from pathlib import Path
import subprocess
import sys
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from preview import make_server

with make_server(port=0, offline=True) as server:
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        subprocess.run([sys.argv[1], str(server.server_port)], check=True, timeout=45)
    finally:
        server.shutdown()
        thread.join()
