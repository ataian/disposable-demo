# Disposable Demo acceptance

## Gate and install

- Fixture setup is a separately authorized operator action. Approve the current candidate, fresh disposable sibling project, disposable Hermes profile and dedicated local Unix socket. From the trusted fixture record, verify the approved socket and disposable data root before querying Docker. Verify independent fixture identity evidence (such as an expected daemon ID) before the run if the isolation approval requires it. Preset `docker_host` in `demo.json` from the trusted fixture record. Stop on unverified isolation, missing authorization or native refusal.
  During operator setup, canonicalize the socket path. Use the approved real path without symlinks in `docker_host` and for direct Engine calls. If the canonical path differs from the authorized path, obtain explicit scope for it before use.
- Record installed candidate revision or working-tree hashes, fixture path, project name, profile, actual socket, any identity evidence required by the isolation approval, Docker and Compose versions, free loopback ports, and pre-supplied image refs and IDs. Use synthetic data and a non-MTB path with a space. Use a path without dollar signs if Compose escapes them in its rendered bind sources. Keep a foreign fixture control container outside the demo identity. Use no builds, shared stacks, live profiles, gateways or other skills.
- Install the exact package set in the disposable profile per [README](../README.md). Compare package files with the candidate and verify native skill discovery and links. Start a fresh agent session in that profile with the target root and approved endpoint scope. Ask it to install from the skill without starting services. Record the agent's observed actions. Compare the three installed runtime files byte-for-byte with the package. Verify native per-verb grant readback and retained unrelated entries. A manually prepared fixture can check files and commands. Agent install evidence requires a fresh agent session.
- Use a supplied HTTP image matching the template's mount and health probe, application PostgreSQL and Keycloak. Select Keycloak's separate storage. Keep the example `review-smoke` client only for this fixture. Choose random presentation passwords, retain an unrelated settings sentinel, and prepare the initial files per the generated guide. Set `DEMO` to the absolute installed directory. Run commands from the fixture's parent.
- Separately authorize operator evidence collection and fixture cleanup. Direct SQL and login probes, image and resource inventory, control attachment and removal, tag creation and cleanup of operator-created fixtures each require scope for the intended action. Use the same verified socket for direct Engine calls. Stop at any missing authorization or refusal.

## Offline checks

Run on the candidate with `TMPDIR` set to a short, private disposable directory outside any real profile. Verify trusted ownership and permissions for its ancestry per [runtime requirements](../README.md#runtime). The reviewer's default scratch directory was group-writable, and a long path under the evidence directory exceeded Linux's `AF_UNIX` path limit. A verified private, short `XDG_RUNTIME_DIR` is suitable for a disposable subdirectory.

```sh
bash -n scripts/demo.sh
python3 -m unittest discover -s tests -p 'test_*.py' -v
git diff --check
```

Use Compose `config --no-env-resolution` at a deliberately nonexistent Unix endpoint to inspect rendered YAML. With prepared private files, also validate resolved configuration without printing it. Check the full model, then Keycloak without application PostgreSQL, then HTTP only. Confirm expected images, health probes, local ports, volume labels, and absence of omitted dependencies and mounts. Keep readback and config evidence free of private values.

## Approved integrated run

The `"$DEMO/demo.sh"` lines below are templates. For each step, submit the literal canonical shell-quoted installed script path plus one verb, exactly as read back. Do not submit the variable expression, a shell wrapper or a batch. Perform the checks and input changes at the indicated states. The runtime validates the approved socket and checks reachability before Engine operations. Respect native refusals for routine commands and separately authorized operator actions.

Record each step's exit status and the authorized before/after resource and image inventory separately from offline stub results. For Keycloak, record Bash availability, the effective import UID and its ability to read the private import, and bootstrap-client and role-mapping results. Omit credentials and tokens.

```sh
"$DEMO/demo.sh" status
"$DEMO/demo.sh" start
"$DEMO/demo.sh" status
"$DEMO/demo.sh" user
"$DEMO/demo.sh" user
"$DEMO/demo.sh" stop
"$DEMO/demo.sh" status
"$DEMO/demo.sh" start
"$DEMO/demo.sh" status
"$DEMO/demo.sh" stop
"$DEMO/demo.sh" retire
"$DEMO/demo.sh" status
```

1. Expect absent, ready, stopped, ready, absent. On ready, the authorized operator fetches the configured web URL, verifies actual loopback bindings and image IDs, and checks the synthetic SQL row and Keycloak login. Before the first `user`, add a second synthetic user to the retained realm definition with unique name and email and the same demo roles. Verify login for the imported user and the added user after provisioning. Compare the selected passwords locally after repeat and resume. Record only pass or fail. With authorization to mutate fixture SQL, make a synthetic change to the seeded row before stop. Verify the change survived resume.
2. Confirm stopped containers and owned volumes existed before retirement. Check absence of owned containers, networks, volumes and `.runtime/` after retirement. Verify the control, supplied images, three scripts, definitions and settings survive.
3. Prepare again from the guide. Start with the same supplied images. Verify fresh SQL seed and fixture login. Stop. The authorized operator attaches a disposable foreign container to an owned network or binds it to a runtime path. Run `retire` and require a nonzero refusal and preserved state. The operator removes only the temporary attachment or consumer under cleanup authorization. Then retry retirement.
4. Omit application PostgreSQL and its mounts and waits. Keep Keycloak and its distinct volume. Add a healthy service using a pre-supplied image. Prepare inputs and start without changing installed scripts. Verify selected services and login. Retire, then check HTTP-only startup with Keycloak dependencies, mounts and storage omitted. Remove `keycloak_service` and rerun the native grant merge for that selection.
5. Authorize the operator to add two fresh aliases to the supplied fixture app image ID, one exclusively demo-owned and one shared control. Keep supplied refs and Compose image selections unchanged. Clarify ambiguous refs or tag authority before proceeding. Record both IDs via authorized image inventory. Declare only the owned alias and its full image ID. Run `purge`. Check absence of the owned alias and demo resources. Verify the shared alias, supplied refs, control and settings survive. Remove the mapping and rerun empty `purge`. Verify all remaining images survive.
6. Prepare inputs and select a nonexistent local application tag with `pull_policy: never`. Require nonzero `start` with the missing ref named. Verify no demo containers and no substitute image.

After recording the assertions, the operator cleans up only fixture resources covered by separate cleanup authorization. Stop if ownership is uncertain or authorization is missing.

## Seed and login probes

For authorized operator SQL readback, set `APPROVED_DOCKER_HOST` from the verified fixture record. Adapt the service, DB names and query for a different application.

```sh
docker --host "${APPROVED_DOCKER_HOST:?Use the verified fixture socket}" compose \
  --project-directory "$DEMO" --project-name "$PROJECT" --file "$DEMO/compose.yaml" \
  exec -T db psql -X -v ON_ERROR_STOP=1 -U review -d review -Atqc \
  'SELECT id, note FROM review.demo_items ORDER BY id'
```

Expect `1|Synthetic review item` on a fresh volume. For resume, check the changed value. For Keycloak, set `KC_ORIGIN` to the verified fixture loopback URL and `DEMO_USER` to the intended synthetic username. Run after readiness from a local shell. This fixture probe authenticates and verifies role claims without emitting credentials or tokens.

```bash
python3 - "$DEMO" "$KC_ORIGIN" "$DEMO_USER" <<'PY'
import base64
import http.client
import ipaddress
import json
from pathlib import Path
import sys
from urllib.parse import urlencode, urlsplit

try:
    demo, origin, username = sys.argv[1:]
    url = urlsplit(origin)
    assert url.scheme == "http" and ipaddress.ip_address(url.hostname).is_loopback
    assert url.port and not (url.username or url.password or url.path or url.query or url.fragment)
    saved = json.loads((Path(demo) / ".runtime/accounts.json").read_text())["accounts"][username]
    realm_path = "/realms/review"
    body = urlencode({"grant_type": "password", "client_id": "review-smoke",
                      "username": username, "password": saved["password"]})
    conn = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
    try:
        conn.request("POST", realm_path + "/protocol/openid-connect/token", body,
                     {"Content-Type": "application/x-www-form-urlencoded"})
        response = conn.getresponse()
        assert response.status == 200
        payload = json.load(response)["access_token"].split(".")[1]
    finally:
        conn.close()
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert claims["iss"] == origin + realm_path and claims["preferred_username"] == username
    assert "reviewer" in claims["realm_access"]["roles"]
    assert "view" in claims["resource_access"]["review-web"]["roles"]
except Exception:
    sys.exit("Fixture login or role check failed")
print("Fixture login and role checks passed")
PY
```
