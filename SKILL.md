---
name: disposable-demo
description: Install and operate a short-lived, loopback-only review demo from supplied application images.
version: 0.1.0
---

# Disposable Demo

Use when the project owner wants to review a supplied application locally with synthetic data.

## Install

1. Ask for the target project root. Inspect service dependencies, supplied image references, startup and readiness, persistent paths, initialization order, and the browser entrypoint. Confirm which endpoints the owner wants on loopback.
2. Create `<project>/demo/`. Copy [demo.sh](scripts/demo.sh) and [demo_state.py](scripts/demo_state.py) unchanged into it. Keep `demo.sh` executable. Preserve existing settings and demo identity on reinstall.
3. Write `demo.json` with a unique, stable Compose `project` and a loopback HTTP(S) `url`. Optional `owned_image_tags` maps explicitly demo-owned tags to full Engine image IDs. Omit the mapping unless exact tag ownership is known. Never claim an existing shared, application, or registry tag merely because Compose uses it.
4. Generate concrete `compose.yaml` and adjacent `AGENTS.md` from [the Compose example](templates/compose.yaml) and [operating guide](templates/AGENTS.md). Select only needed services. Put project-specific preparation and read-only seed checks in the guide. Keep Compose definitions and their interpolation inputs available after teardown.
5. Exclude `.runtime/` and `settings.json` from target version control before writing either. Prepare fresh synthetic runtime inputs under `.runtime/` before first start and after retirement. Create application databases before migrations. Seed once the schema exists, and preserve existing state on resume.

## Compose contract

- Use concrete `image:` refs. Use `pull_policy: never` for supplied application refs. Set dependency pull policies per service.
- Give every service and each owned network and named volume the label `io.disposable-demo.owner: <project>`. Declare existing external networks and volumes as external. Declare named volumes for persistent mounts, including paths declared as volumes by the image. Use plain local volumes for demo-owned data.
- Use generated Compose container names. Keep project, service, and resource identity definitions stable until retirement. Keep bind sources project-local and prepare them before start.
- Publish only explicit loopback bindings. Use service healthchecks for readiness and Compose dependencies for ordering.

## Operate

Run the absolute installed `demo.sh` path with one verb. See [runtime requirements and command behavior](README.md).

- `start` after inputs are ready. Confirm readiness, actual image IDs in `status`, and the local URL.
- `stop` preserves state. Resume with `start` using the same inputs and settings.
- `retire` removes verified demo-owned Docker resources and `.runtime/`. Keep installation, settings, and images.
- `purge` also removes the declared owned tags that still identify the recorded images. An empty mapping removes no images.
- On failed inspection, ambiguous ownership, or foreign use, stop and report the affected resource. Preserve runtime state for a checked retry.

Acceptance uses only an approved disposable fixture and isolated Docker endpoint. Use the [lifecycle recipe](tests/smoke.md).
