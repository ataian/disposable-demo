---
name: disposable-demo
description: Install and operate a short-lived, loopback-only review demo from supplied application images.
version: 0.2.3
---

# Disposable Demo

The demo is for the project owner's local review, not a deployment. The demo is ready when the supplied app runs and the owner can open and use it at the loopback URL. If access requires sign-in, check one synthetic login. Stop there: no security hardening, security test suite, or hypothetical failure scenarios for routine demo use.

## Install

When installing or reinstalling a project demo, read the [installation reference](references/install.md) before acting.

## Compose contract

- Keep project, service and resource identities stable until retirement. Keep published ports on loopback.

## Operate

Run the absolute installed `demo.sh` path with one verb. Stop and report a failed operation or native refusal. See [runtime requirements and command behavior](README.md#runtime).

- When application images need building, use the build verb documented for the project's installed development environment; do not require a host toolchain. If no development environment is installed, use the project's documented build procedure. Put the supplied application image refs in Compose. After preparing inputs, run `start`. Run `status` to confirm readiness and compare the actual image IDs with the supplied build's IDs. Open the local URL.
- `stop` preserves state. Resume with `start` using the same inputs and settings.
- `user` when Keycloak is selected and ready. Verify the demo instance, provision missing users and roles, and preserve existing passwords.
- For a demo with user accounts, the completion report MUST include the username, role, and effective provisioned password of each intended demo user. Use `.runtime/accounts.json` for Keycloak or the project's account record for other authentication. If an effective password is unavailable, report the blocked handover rather than guessing from settings. Exclude bootstrap and service credentials and tokens from the report. Keep credentials out of logs, command arguments, and verification evidence.
- `retire` removes verified demo-owned Docker resources and `.runtime/`. Keep installation, settings, and images.
- `purge` also removes the declared owned tags that still identify the recorded images. An empty mapping removes no images.

Only for explicit package acceptance, use the [approved disposable fixture recipe](tests/smoke.md).
