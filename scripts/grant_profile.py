#!/usr/bin/env python3
"""Merge and verify exact demo command grants in a local Hermes profile."""

import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", help="target Hermes profile name")
    parser.add_argument("demo_dir", type=Path, help="installed demo directory containing demo.sh and demo.json")
    args = parser.parse_args()

    directory = args.demo_dir.resolve(strict=True)
    entry = (directory / "demo.sh").resolve(strict=True)
    if entry != directory / "demo.sh" or not entry.is_file():
        sys.exit("Expected the installed demo.sh in the target demo directory")
    literal = str(entry)
    if not literal.isprintable() or any(char in literal for char in "*?["):
        sys.exit("Use a canonical demo path without control characters or allowlist glob syntax")
    entrypoint = shlex.quote(literal)
    cli = ["hermes", "-p", args.profile]
    config = json.loads((directory / "demo.json").read_text(encoding="utf-8"))
    keycloak = config.get("keycloak_service")
    if "keycloak_service" in config and (
        not isinstance(keycloak, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", keycloak)
    ):
        sys.exit("Invalid keycloak_service in demo.json")
    verbs = ["start", "status", "stop", "retire", "purge"] + (["user"] if keycloak else [])
    commands = [f"{entrypoint} {verb}" for verb in verbs]

    def get(key):
        return json.loads(subprocess.check_output(cli + ["config", "get", key, "--json", "--raw"]))

    def approval(command):
        result = subprocess.run(cli + ["approvals", "test", "--json", "--", command], stdout=subprocess.PIPE)
        verdict = json.loads(result.stdout)
        if verdict["command"] != command or verdict["env_type"] != "local" or result.returncode != verdict["exit_code"]:
            sys.exit(f"Unexpected native approval readback for {command}")
        return verdict

    if get("terminal.backend") != "local":
        sys.exit("Expected the target profile's local terminal backend")
    previous = get("command_allowlist")
    if not isinstance(previous, list) or any(not isinstance(item, str) for item in previous):
        sys.exit("Expected a native command_allowlist list of strings")
    for command in commands:
        verdict = approval(command)
        if verdict["verdict"] not in {"allow", "ask-approval"}:
            sys.exit(f"Native approval refused {command}: {verdict['verdict']}")

    managed = {*commands, f"{entrypoint} user"}
    merged = [item for item in previous if item not in managed] + commands
    if merged != previous:
        subprocess.run(cli + ["config", "set", "command_allowlist", json.dumps(merged)],
                       check=True, stdout=subprocess.DEVNULL)
    subprocess.run(cli + ["config", "get", "command_allowlist"], check=True, stdout=subprocess.DEVNULL)
    if get("command_allowlist") != merged:
        sys.exit("Native command_allowlist readback differs from the requested merge")
    for command in commands:
        verdict = approval(command)
        if verdict["verdict"] != "allow" or "(permanently approved)" not in verdict["detail"]:
            sys.exit(f"Native approval did not recognize the scoped grant for {command}")
        print(f"Verified {command}")


if __name__ == "__main__":
    main()
