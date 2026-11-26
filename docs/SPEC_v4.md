# disposable-demo — specification v4

Revision: clarify the local review purpose and drop route filtering. Supersedes v3. Standalone Hermes skill for a short-lived, loopback-only demo that lets the project owner try and assess the implementation. Public deployment is out of scope. No Maker, dev skill or source checkout needed at runtime.

## Install and configure

- Ask for the project root. Inspect the application's services and browser entrypoint. Ship a valid `SKILL.md`, generalized MTB `demo.sh`, its required helpers, MTB-derived Compose and input examples. Copy the packaged script unchanged into `<project>/demo/`; install its helpers there and resolve them from the script's directory, not the caller's working directory. Write a short adjacent `AGENTS.md`.
- Generate `<project>/demo/compose.yaml`: unique project identity, concrete `image:` references, project-local mounts and readiness checks. Use the MTB stack as the default example, not a fixed service list. Select Keycloak and application PostgreSQL independently; include storage required by the selected provider. Add other project modules in Compose. Bind published demo ports to loopback only. The project owner decides which service endpoints to expose locally. Do not add a proxy, route filters or route-denial checks for this purpose.
- The skill documents how to read and change `<project>/demo/settings.json` without starting the demo. Preserve unrelated keys and explicit choices on reinstall, stop, retire and purge. Keep the local file outside version control. For an authenticated standalone install, offer the user shared or per-account passwords once unless already configured. If set during team creation, consume that setting without asking again.

| `settings.json` password policy | Demo user accounts |
|---|---|
| `{"password":{"mode":"shared","value":"<chosen password>"}}` | Use the user-selected value for every demo user. |
| `{"password":{"mode":"random"}}` | Generate one password per account on creation; reuse it on resume or repeated provisioning of that account. |
| File or `password` setting absent | Use `test1234` for every demo user. No prompt during operation. |

A malformed file or an explicitly incomplete mode is a configuration error, not an absent setting. This policy is only for presentation users in this local demo, not infrastructure credentials.

## Prepare inputs and operate

- Before `start`, prepare the selected services' runtime files. For Keycloak, provide a realm import JSON with the application's realm, client IDs, loopback redirect URLs and roles; provision demo users using the saved policy. Identify clients/users by name, not list position. Share the effective account values between import, `user` and handover; do not independently generate a second password. Store generated credentials with this demo's private runtime data, not in the package, source tree or ordinary status output.
- Provide database initialization and synthetic examples in the order the application needs: create the DB before migrations; insert examples once the target schema exists. A resume must not reset data or overwrite accounts. Validate the selected inputs, not their equality to MTB's original dataset or checksums.
- `start`: run the supplied images, never build them. External services may be pulled under the configured Compose policy. Do not substitute another application version for the requested one. Report which image/input/service failed if startup or readiness fails.
- `status`: distinguish absent, stopped, running and not ready; show actual image IDs, service readiness and local URL as applicable. Document a read-only check for the intended seed and roles/accounts without printing passwords.
- `user`: with Keycloak, provision the intended demo accounts under the same policy used to prepare the realm. Make effective usernames, roles and passwords available to the operator for direct user handover. No auth service: skip this step.
- `stop`: stop services, preserve data. `retire`: remove this demo's owned containers, networks, volumes and runtime data (including stopped remnants); verify absence. Leave all images, settings and installation files. Failed inspection or ambiguous ownership is not verified absence.
- `purge`: retire and remove only explicitly demo-owned image tags; merely using an image confers no ownership. With no such tags, remove no images. Never remove shared project or registry tags on the strength of a Compose reference alone.
- Install and read back the target profile's grants for supported project-script invocations. Routine demo operations require no second permission prompt; preserve existing unrelated grants.

## Extraction and acceptance

Start from MTB `docker/demo/` and the helpers actually consumed under `docker/isolated/`. Preserve the lifecycle and ownership checks; replace MTB-specific host, port, paths, service names/counts, fixed accounts and seed assumptions. Bundle required helpers with this package, not through the dev skill. Remove `build` and its clean-checkout, Dockerfile and preinstalled tools-image prerequisites; do not remove runtime input preparation with them.

Anjin implements via Codex; Fujiko reviews. With only this skill installed in a non-MTB sibling layout, demonstrate supplied application images + a Compose dependency, fresh seed/login setup, status, stop/resume, retire/start with the same images and scoped purge. Cover shared, random and absent settings; omitted modules must leave no dangling waits or mounts. Include a missing image or invalid input as a failing smoke probe. Use no application framework suite at installation.
