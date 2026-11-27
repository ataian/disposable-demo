---
name: disposable-demo
description: Install and operate a short-lived, loopback-only review demo from supplied application images.
version: 0.1.0
---

# Disposable Demo

Use when the project owner wants to review a supplied application locally with synthetic data.

## Install

1. Ask for the target project root. Inspect service dependencies, supplied image references, startup and readiness, persistent paths, initialization order, and the browser entrypoint. Confirm which endpoints the owner wants on loopback.
2. Create `<project>/demo/`. Copy [demo.sh](scripts/demo.sh), [demo_state.py](scripts/demo_state.py), and [demo_accounts.py](scripts/demo_accounts.py) unchanged into it. Keep `demo.sh` executable. Preserve existing settings and demo identity on reinstall.
3. Write `demo.json` with a unique, stable Compose `project` and a loopback HTTP(S) `url`. Set `keycloak_service` to the Compose service name only when selecting Keycloak. Optional `owned_image_tags` maps explicitly demo-owned tags to full Engine image IDs. Omit the mapping unless exact tag ownership is known. Never claim an existing shared, application, or registry tag merely because Compose uses it.
   - Set `docker_host` and `docker_daemon_id` from trusted operator-approved install or fixture configuration. Use the real absolute Unix socket path per [runtime requirements](README.md#runtime). Keep the expected ID independent of the runtime preflight. Obtain operator confirmation before changing the binding.
4. Generate concrete `compose.yaml` and adjacent `AGENTS.md` from [the Compose example](templates/compose.yaml) and [operating guide](templates/AGENTS.md). Select only needed services. Put project-specific preparation and read-only seed checks in the guide. Keep Compose definitions and their interpolation inputs available after teardown.
5. Exclude `.runtime/` and `settings.json` from target version control before writing either. Select application PostgreSQL independently of Keycloak and its storage. Delete omitted modules' dependencies, mounts and unused volumes. Prepare fresh synthetic inputs before first start and after retirement. Create the application database before migrations. Seed after the schema exists. Preserve populated data on resume. Adapt [init SQL](templates/init.example.sql) and [seed SQL](templates/seed.example.sql) to the actual schema order.
6. For authenticated setup, read local `settings.json` privately. If a password policy already exists, use it. Otherwise offer shared or per-account passwords once and save the owner's choice privately with mode `0600`. Preserve unrelated keys. An absent policy uses `test1234` without prompting during operation. Stop on malformed settings. See [settings and grants](README.md).
7. For Keycloak, author a nonsecret `realm.json` from the [realm example](templates/realm.example.json). Use the application's realm, client IDs, loopback redirect URLs, roles and synthetic users. Drop the example's `review-smoke` client outside the acceptance fixture. Run `python3 -I "$DEMO/demo_accounts.py" prepare` before first start and after retirement. Preserve the prepared files on resume.
8. Install exact project command grants in the intended profile using the [native merge and readback](README.md#profile-grants). Stop and report any native refusal. Confirm installation without starting services.

## Compose contract

- Use concrete `image:` refs. Use `pull_policy: never` for supplied application refs. Set dependency pull policies per service.
- Give every service and each owned network and named volume the label `io.disposable-demo.owner: <project>`. Declare existing external networks and volumes as external. Declare named volumes for persistent mounts, including paths declared as volumes by the image. Use plain local volumes for demo-owned data.
- Use generated Compose container names. Keep project, service, and resource identity definitions stable until retirement. Keep bind sources project-local and prepare them before start.
- Publish only explicit loopback bindings. Use service healthchecks for readiness and Compose dependencies for ordering.
- Keycloak uses an owned network, a read-only private realm import and private bootstrap env file. Keep its Admin API at container loopback HTTP port `8080` and disable request-body and credential logging. Use an image with Bash and native bootstrap service account support. Publish the browser endpoint only when the owner selects it.

## Operate

Run the absolute installed `demo.sh` path with one verb. Engine operations check the approved socket and daemon ID first. Stop on mismatch or a native refusal. See [runtime requirements and command behavior](README.md).

- `start` after inputs are ready. Confirm readiness, actual image IDs in `status`, and the local URL.
- `stop` preserves state. Resume with `start` using the same inputs and settings.
- `user` when Keycloak is selected and ready. Verify the demo instance, provision missing users and roles, and preserve existing passwords. Use the private `.runtime/accounts.json` for direct operator handover. Keep credentials out of chat, logs, command arguments, and verification evidence.
- `retire` removes verified demo-owned Docker resources and `.runtime/`. Keep installation, settings, and images.
- `purge` also removes the declared owned tags that still identify the recorded images. An empty mapping removes no images.
- On failed inspection, ambiguous ownership, or foreign use, stop and report the affected resource. Preserve runtime state for a checked retry.

Acceptance uses only an approved disposable fixture and isolated Docker endpoint. Use the [lifecycle recipe](tests/smoke.md).
