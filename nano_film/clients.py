"""Produce per-installation MCP examples without touching any client's preferences."""

from pathlib import Path
import sys
import subprocess
import json
from .common import BASE, key, clean_text


def launch_config(home, write=False, render=False, project="", exe=None):
    python = Path(exe or sys.executable).resolve()
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    args = ["-B", "-X", "utf8", str(BASE / "agent.py"), "--home", str(home.root)]
    if write:
        args.append("--write")
    if render:
        args.append("--render")
    if project:
        args += ["--project", key(project)]
    args += ["mcp"]
    entry = {"command": str(python), "args": args}

    def dump(obj, indent=None):
        return json.dumps(obj, ensure_ascii=False, indent=indent)

    def ps(s):
        return "'" + s.replace("'", "''") + "'"

    dsh = (
        "- insert:\n  - id: mcp-nano-code2video\n    name: '@deepseek-ai/dsh-mcp-client'\n"
        "    config:\n      serverName: nano-code2video\n      transport: stdio\n"
        "      command: " + dump(str(python)) + "\n      args: " + dump(args) + "\n"
    )
    return dict(
        json=dump({"mcpServers": {"nano-code2video": entry}}, 2),
        claude=dump({"mcpServers": {"nano-code2video": {"type": "stdio", **entry}}}, 2),
        toml="[mcp_servers.nano-code2video]\ncommand = "
        + dump(str(python))
        + "\nargs = "
        + dump(args)
        + "\nstartup_timeout_sec = 30\ntool_timeout_sec = 300\n",
        dsh=dsh,
        cli="& " + " ".join(ps(x) for x in [str(python), *args[:-1], "capabilities"]),
    )
