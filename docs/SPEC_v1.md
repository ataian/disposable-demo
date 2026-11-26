# disposable-demo — specification v1

Outcome: after development, one project-local disposable demo presents the finished application with synthetic examples. An agent can install and operate this skill without the Maker or a development environment.

## Package and installation

- Start from MTB `docker/demo/`, its actual helper dependencies and the build/start/user sequence used for handover. Ship the generalized `demo.sh`, helpers, Compose reference and seed-file examples with a valid Hermes `SKILL.md`. Copy the operating script unchanged to `<project>/demo/demo.sh`; place a short command-oriented `AGENTS.md` beside it. Keep installation and planning material out of daily agent context.
- Ask for the project root, identify nested application checkouts, modules and their Dockerfiles. Ask whether the project needs Keycloak and whether it needs PostgreSQL. Write `<project>/demo/compose.yaml` for the selected application modules and services. No other auth or database provider in this release. Inspect dependencies: MTB Keycloak itself uses PostgreSQL. Make its storage requirement explicit when no application database is requested; never emit a dangling database reference or silently enable an application DB.
- Configure project identity and loopback port at setup. Normally expose only the browser entrypoint; API and browser auth remain reachable through it. With auth, ask once: shared demo password or generated per-account passwords? Retain a chosen shared password in project-local setup state across retirement; apply it to every demo account. Do not place project values in the distributable.
- Install project-bound operating instructions and effective script-command grants for the selected agent/profile(s). The owner operates the assigned demo without further customer permission. Verify in the consuming profile; no host-wide cleanup or global approval changes.

## Operations

- Preserve MTB's division: `build` builds the local module images from the selected source revision and prepares runtime inputs; `start` starts the selected services and initializes fresh state. Build requirements belong to the project/module Dockerfiles and build configuration. The demo must not require an installed dev skill, dev guide or pre-existing dev tools image.
- Coder prepares `realm.json` when Keycloak is selected and `init.sql` when the application DB is selected, using the shipped examples. The card specifies synthetic scenarios, not a generic dataset. Use the project's real schema/initialization order. Where selected, start the demo-local Keycloak with realm import and initialize the fresh demo database. `user` provisions demo accounts/roles using the configured password policy.
- `status`: report service readiness, actual image/version and local URL. `stop`: pause, retain data for `start`. `retire`: stop and remove owned containers, volumes, networks and runtime state, including stopped remnants; verify absence. Keep images, installed files and setup choices. Verified absence is success; ambiguous ownership or inspection failure is not absence. `purge`: explicit removal of demo-built image tags as well as retirement; preserve shared images. Ordinary replacement uses `retire`.
- Keep the existing lifecycle and ownership checks. Replace fixed project names, paths, port, identities and unconditional assumptions about four containers only where the supported setup needs it. Do not build extension mechanisms for other stacks.

## Team workflow

At planning for a new development cycle, Planner announces removal of the prior project demo, asks whether a new demo is wanted and retires the old one without a second permission request. No new demo: demo work ends. New demo: Planner specifies required module images and synthetic examples in the final card, dependent on development completion. Coder executes the playbook. Reviewer independently checks the resulting services, image/version, URL and planned data/accounts; no repeated Cypress or user journey. At Done, Planner gives the user the URL, roles, usernames and passwords directly and says what to try. Mention a user-managed SSH tunnel if needed; do not create it.

## Extraction and acceptance

- Source: MTB `de.uke.iam.mtb`, `docker/demo/{demo.sh,compose.yaml,check.jq,ingress.py,nginx.conf,password.py}` plus inputs actually consumed under `docker/isolated/`. Reference handover: SG1 `t_c64e7661`. Use the existing scripts, not a new controller.
- Map Maker `skills/demo-handover/`, `skills/dev-environment/references/requested-demo.md`, role templates, installer/grant settings and their callers to the new package. Replace prior no-demo and credential-handover behavior as specified above. Inventory for later upstream adoption; no edits to the Maker now.
- Anjin implements via Codex; Fujiko reviews. Qualify in an isolated project root, not the live MTB demo. Check the full MTB-shaped build/start, seeded state, status, stop/resume, retire with images retained and scoped purge. Include a small omitted-module check: no missing-service wait, mount, seed or account operation. Check that script bytes match the shipped copy and approved commands run in their intended profile. Reuse supplied smoke checks at installation; no application framework suite.
