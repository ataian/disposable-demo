# Disposable Demo 0.1.0

Run supplied images for a short local review. The owner walks through the application at a loopback URL.

Start with [SKILL.md](SKILL.md). The installer copies two runtime files into the target `demo/` directory and writes its Compose file, settings exclusions, config, and guide.

## Runtime

Linux, Bash, Python 3.9+ standard library, and a local Docker Engine with Compose v2. The CLI and Engine must see bind sources at the same absolute host paths. Compose must support `config --format json`, `config --no-env-resolution`, and `up --detach --no-build --wait --wait-timeout 180`. Set the intended Docker endpoint before invoking the script. Use Engine 28.0.0 or later when other hosts share its Ethernet segment. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

| Verb | Result |
|---|---|
| `start` | Validate Compose, local-only image refs and bind inputs. Start and wait through Compose. |
| `status` | Show absent, stopped, running but not ready, or ready. Include actual image IDs, health, and the local URL. |
| `stop` | Stop through Compose. Keep Docker data and generated inputs for resume. |
| `retire` | Check ownership and consumers, remove owned containers, networks, and volumes, then verify absence before removing `.runtime/`. Keep images and installation files. |
| `purge` | Retire and additionally remove the explicitly owned image tags. Shared aliases and unlisted tags stay. |

Use `/absolute/project/demo/demo.sh <verb>` from any directory. Read the adjacent guide to prepare inputs and verify synthetic data. Keep Compose definitions and required interpolation values available after retiring generated inputs. Inspect or edit local `settings.json` with an editor while the demo is stopped. Preserve unrelated keys and existing choices.

An inspection failure, a foreign consumer, or changed ownership makes teardown fail. Runtime files remain until Docker absence and tag removal are verified. Some Docker removals may already have succeeded when a later check fails. Resolve the reported conflict and retry with the same project identity. Avoid concurrent Docker or Compose changes to the demo's resources, tags, and host paths during operation. Docker has no conditional remove for volume names or image tags. If startup fails after Compose has acted, use `status` to inspect the resulting state.

See [isolated lifecycle acceptance](tests/smoke.md).
