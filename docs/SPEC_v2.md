# disposable-demo — specification v2

Revision: standalone operating contract. Team workflow and distribution belong to the downstream Maker. This package requires neither the Maker nor a development environment.

## Install

- Ship a valid Hermes `SKILL.md`, generalized MTB `demo.sh`, its helpers, Compose reference, input examples and targeted smoke checks. Copy the script unchanged to `<project>/demo/demo.sh`; put exact operating commands in an adjacent short `AGENTS.md`.
- Ask for the project root. Identify nested application checkouts, modules and Dockerfiles. Ask whether Keycloak and PostgreSQL are needed. Generate `<project>/demo/compose.yaml` for the selected services. Keep Keycloak storage separate from the question of whether the application needs a database: MTB Keycloak uses PostgreSQL. Do not emit references to absent services. Other providers are out of scope.
- Configure project identity and loopback port. Normally only the browser entrypoint is exposed; browser API and auth are reachable through it. For auth, ask once whether to use a shared demo password or generated per-account passwords. Retain the shared choice and value across retirement. Do not embed installation values in the skill.
- Install and verify scoped script-command grants in the supplied target profile. Routine lifecycle operations on the assigned demo need no further permission prompt. Do not change unrelated grants or host resources.

## Operate

| Operation | Inputs and result |
|---|---|
| `build`, then `start` | Build local module images for the selected revision and prepare runtime inputs; start the selected stack and initialize fresh state. Reuse project Dockerfiles/build configuration without relying on the dev skill, its guide or a pre-existing dev tools image. |
| Keycloak input | Before build, supply `realm.json` for the optional realm import. The example shows clients, roles and browser redirect URLs matching the local entrypoint. Keycloak imports the prepared file on fresh start. |
| Application DB input | Before build, supply `init.sql` with the intended synthetic examples. Respect the project schema and its initialization order. Initialize fresh state, not an existing database on resume. |
| `user` | Provision demo accounts and roles in the selected Keycloak realm using the configured password policy. Make the local URL, account names and passwords available to the caller. |
| `status` | Report service readiness, actual image/version and local URL. |
| `stop` | Pause; preserve data for `start`. |
| `retire` | Stop and remove owned containers, volumes, networks and runtime state, including stopped remnants. Verify absence. Preserve images, installation and setup choices. Verified absence is success; inspection or ownership failure is not absence. |
| `purge` | Explicitly retire and remove demo-built image tags. Preserve shared images. |

## Extraction and package acceptance

Use MTB `docker/demo/{demo.sh,compose.yaml,check.jq,ingress.py,nginx.conf,password.py}` and the inputs it consumes under `docker/isolated/`. Reference usage: SG1 `t_c64e7661`. Preserve lifecycle and ownership checks. Generalize concrete project/host bindings and unconditional service assumptions only as required by the supported configurations. Extract technical procedures and grant requirements from the existing Maker sources; do not copy role policy.

Anjin implements via Codex; Fujiko reviews the skill package. In an isolated project root, check the MTB-shaped build/start, seed state, status, stop/resume, retire and scoped purge. Check an omitted module generates no dangling wait, mount, seed or account operation. Confirm the script matches the shipped bytes and runs in a standalone target profile. Supply bounded installation smoke checks, not an application framework suite.
