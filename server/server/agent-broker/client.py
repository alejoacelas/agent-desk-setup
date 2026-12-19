#!/usr/bin/env python3
"""gh, gog, tg and svc for the agent user: forwards the command to the credential broker (see
broker.py). Install as ~/.local/bin/gh, gog, tg and svc for agent; the file name picks the command.

Stdin is forwarded only when it already has data or is a file: an agent's shell often leaves
stdin as a pipe that never closes, and reading it to the end hung every call. Every call gives
up after AGENT_BROKER_TIMEOUT seconds (default 120) and says so, instead of hanging."""
import json
import os
import select
import socket
import stat
import sys

TIMEOUT = float(os.environ.get("AGENT_BROKER_TIMEOUT", "120"))


def read_stdin():
    """Stdin's contents if it is a file, or a pipe with data within 0.2 s; otherwise ""."""
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError):
        return ""
    if sys.stdin.isatty() or not (stat.S_ISREG(mode) or stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)):
        return ""
    if not stat.S_ISREG(mode) and not select.select([sys.stdin], [], [], 0.2)[0]:
        return ""
    return sys.stdin.read()


argv = [os.path.basename(sys.argv[0]), *sys.argv[1:]]
stdin = read_stdin()
try:
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(TIMEOUT)
        s.connect("/srv/agent-broker/broker.sock")
        s.sendall((json.dumps({"argv": argv, "stdin": stdin}) + "\n").encode())
        data = b""
        while not data.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
except socket.timeout:
    sys.stderr.write(f"agent-broker: `{' '.join(argv[:3])}` got no reply in {TIMEOUT:g} s and was abandoned "
                     "(the broker may still finish it); set AGENT_BROKER_TIMEOUT for longer calls\n")
    sys.exit(124)
except OSError as e:
    sys.stderr.write(f"agent-broker: can't reach the broker at /srv/agent-broker/broker.sock: {e}\n")
    sys.exit(1)
if not data:
    sys.stderr.write("agent-broker: the broker closed the connection without a reply\n")
    sys.exit(1)
reply = json.loads(data)
sys.stdout.write(reply["stdout"])
sys.stderr.write(reply["stderr"])
sys.exit(reply["code"])
