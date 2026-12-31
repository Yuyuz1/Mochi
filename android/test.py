"""Test both transports against a loopback simulator. No phone or Android SDK needed."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.request import urlopen

from build import HERE, WORK, jdk

sys.path.insert(0, str(HERE.parent / 'tools'))
from preview import make_server

JSON_URL = 'https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar'
JSON_SHA = '3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json-jar', type=Path, help='Existing org.json:json:20240303 jar for offline use')
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    jar = args.json_jar or WORK / 'json.jar'
    if not jar.exists() and not args.json_jar:
        with urlopen(JSON_URL, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != JSON_SHA:
            raise SystemExit('Unexpected org.json artifact')
        jar.write_bytes(data)
    if hashlib.sha256(jar.read_bytes()).hexdigest() != JSON_SHA:
        raise SystemExit('Use org.json:json:20240303 with the documented SHA-256')
    sources = HERE / 'src/com/yuyuz1/mochi'
    with tempfile.TemporaryDirectory(dir=WORK) as out, make_server(0) as server:
        subprocess.run([jdk('javac'), '--release', '8', '-encoding', 'UTF-8', '-cp', jar, '-d', out,
                        sources / 'Panel.java', sources / 'Frames.java', sources / 'Spectrum.java',
                        HERE / 'tests/ProtocolTest.java'],
                       check=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run([jdk('java'), '-ea', '-cp', os.pathsep.join((out, str(jar))),
                            'com.yuyuz1.mochi.ProtocolTest', str(server.server_port)],
                           timeout=60, check=True)
            assert server.photos.upload is None and not server.photos.saved
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()
