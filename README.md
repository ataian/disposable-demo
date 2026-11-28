# Disposable Demo 0.1.0

Run supplied images for a short local review. The owner walks through the application at a loopback URL.

Install the package in the target Hermes profile's `skills/disposable-demo/` directory. Package files include `SKILL.md`, `README.md`, the three runtime files under `scripts/`, the five examples under `templates/`, and `tests/smoke.md`. Use `hermes -p "$PROFILE" skills list --source local --enabled-only` to verify discovery. In a fresh session, invoke the skill with the target project root. Follow [SKILL.md](SKILL.md) for the project install.

## Runtime

Linux, Bash, Python 3.9+ standard library, and a local Docker Engine with Compose v2. The CLI and Engine must see bind sources at the same absolute host paths. Compose must support `config --format json`, `config --no-env-resolution`, and `up --detach --no-build --wait --wait-timeout 180`. Use Engine 28.0.0 or later when other hosts share its Ethernet segment. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

Before running Engine operations, set `docker_host` in `demo.json` to the operator-approved `unix:///absolute/socket`. Use the real path without symlinks. The socket and parent directories must be owned by root or the invoking operator. Writable shared parents must be sticky. The script checks reachability on that socket before dispatch and uses it for Docker, Compose and Keycloak exec. It stops on a conflicting `DOCKER_HOST`, a nonempty `DOCKER_CONTEXT` or a failed socket or reachability check. Keep the socket and Engine stable during each invocation. Offline input preparation requires no socket.

`docker_host` is the only Engine-binding field in a fresh `demo.json`. On reinstall, preserve the existing socket, other settings and demo identity. The runtime silently ignores any legacy `docker_daemon_id` value and leaves the file intact.

If a replacement Engine answers at the same socket between invocations, the runtime accepts it without a new identity approval. Resource inventory and ownership checks for `retire` and `purge` apply to the Engine currently answering. Matching project labels, paths or declared image IDs provide evidence only within that Engine. If an existing project plan requires the former Engine ID check, reconcile that requirement before adopting this runtime.

| Verb | Result |
|---|---|
| `start` | Validate Compose, local-only image refs and bind inputs. Start and wait through Compose. |
| `status` | Show absent, stopped, running but not ready, or ready. Include actual image IDs, health, and the local URL. |
| `user` | Verify the running demo Keycloak, provision missing accounts and role assignments, and keep existing passwords. |
| `stop` | Stop through Compose. Keep Docker data and generated inputs for resume. |
| `retire` | Check ownership and consumers, remove owned containers, networks, and volumes, then verify absence before removing `.runtime/`. Keep images and installation files. |
| `purge` | Retire and additionally remove the explicitly owned image tags. Shared aliases and unlisted tags stay. |

Use the shell-quoted absolute `demo.sh` path and one verb from any directory. Read the adjacent guide to prepare inputs and verify synthetic data. Keep Compose definitions and required interpolation values available after retiring generated inputs.

An inspection failure, a foreign consumer, or changed ownership makes teardown fail. Runtime files remain until Docker absence and tag removal are verified. Some Docker removals may already have succeeded when a later check fails. Resolve the reported conflict and retry with the same project identity. Avoid concurrent Docker or Compose changes to the demo's resources, tags, and host paths during operation. Docker has no conditional remove for volume names or image tags. If startup fails after Compose has acted, use `status` to inspect the resulting state.

See [isolated lifecycle acceptance](tests/smoke.md).

## Settings and Keycloak

With the demo stopped, inspect or edit `demo/settings.json` in a private local editor. Create the file with mode `0600` before entering a shared password. Keep it operator-owned, outside Git, and formatted as a JSON object. Preserve unrelated keys and explicit choices across reinstalls and cleanup.

| `password` setting | New demo accounts |
|---|---|
| Absent file or key | Use `test1234`. |
| `{"mode":"shared","value":"<chosen password>"}` | Use the chosen nonempty value. |
| `{"mode":"random"}` | Generate and save a password per account. |

Invalid settings fail before preparation, authenticated startup, or provisioning. Changes apply to newly provisioned accounts. Retained accounts keep saved values until retirement.

Set `DEMO` to the absolute project `demo/` directory. For Keycloak, run `python3 -I "$DEMO/demo_accounts.py" prepare` on initial setup or after retirement. The helper derives the private `.runtime/<realm>-realm.json`, `.runtime/keycloak.env` and `.runtime/accounts.json` from the nonsecret `realm.json` and settings. Keep runtime mode `0700` and generated credential files mode `0600`. Use the Keycloak UID that can read the import under the selected Engine's UID mapping. The example uses Keycloak 26, Bash and its native bootstrap service account. [Keycloak bootstrap configuration](https://www.keycloak.org/server/bootstrap-admin-recovery)

`user` runs native Admin API calls through the verified container's loopback on an owned Compose network. Authenticated operation uses a local Unix Docker endpoint. Disable Keycloak HTTP access logs and admin event details. A realm or existing user identity that disagrees with the private record blocks provisioning. If an interrupted create leaves a user whose ID was never verified, resolve the ambiguity before retry or retire and prepare the disposable instance again. Never reset an ambiguous account to make a retry pass. After successful provisioning, the operator opens `.runtime/accounts.json` in a private local editor and reads only the intended user's entry for handover. Keep passwords and tokens out of output and evidence.

## Profile grants

Use the target profile's local terminal context, one canonical command per verb. Set `PROFILE` and `DEMO` first. Run the merge while the target allowlist is free of concurrent edits. Confirm the named profile is the intended target. Use a disposable profile for acceptance.

```bash
python3 - "$PROFILE" "$DEMO" <<'PY'
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

profile, demo_dir = sys.argv[1:]
directory = Path(demo_dir).resolve(strict=True)
entry = (directory / "demo.sh").resolve(strict=True)
if entry != directory / "demo.sh" or not entry.is_file():
    sys.exit("Expected the installed demo.sh in the target demo directory")
literal = str(entry)
if not literal.isprintable() or any(char in literal for char in "*?["):
    sys.exit("Use a canonical demo path without control characters or allowlist glob syntax")
entrypoint = shlex.quote(literal)
cli = ["hermes", "-p", profile]
config = json.loads((entry.parent / "demo.json").read_text())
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
PY
```

Use the same quoting for operation. If checking a grant separately, set `ENTRYPOINT` to the shell-quoted canonical path and run `hermes -p "$PROFILE" approvals test --json -- "$ENTRYPOINT $VERB"`. This is readback only. Honor execution refusals. Fixture setup, direct evidence checks and operator cleanup require their own authorization.
