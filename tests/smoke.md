# A1–A2 lifecycle smoke

## Fixture gate

Use an approved disposable sibling project, preferably with a space in its path. Verify its dedicated Docker endpoint, daemon identity, and disposable data root from the fixture record before querying it. Explicitly select that endpoint for all Docker and wrapper commands. If it is unavailable or isolation cannot be established, stop and report the gate. Never fall back to the default daemon.

Record the fixture path, project name, daemon ID and endpoint, Docker and Compose versions, local URL, and pre-supplied image references and IDs. Use a free loopback port and synthetic data. Use an unrelated fixture container as a foreign control. Use the Compose example with a supplied HTTP image that matches the mount and probe, a pre-supplied PostgreSQL dependency, and a unique project name and labels. Do not build images. Start with `owned_image_tags` omitted. Save a sentinel in `settings.json`.

Set `DEMO` to the absolute installed directory. Copy the two runtime scripts unchanged. Write the project configuration and guide, then prepare the synthetic index as described there. Run from the project's parent directory.

## Lifecycle

```sh
"$DEMO/demo.sh" status
"$DEMO/demo.sh" start
"$DEMO/demo.sh" status
"$DEMO/demo.sh" stop
"$DEMO/demo.sh" status
"$DEMO/demo.sh" start
"$DEMO/demo.sh" status
"$DEMO/demo.sh" stop
"$DEMO/demo.sh" retire
"$DEMO/demo.sh" status
```

Expect absent, ready, stopped, ready, absent. On each ready state, fetch the configured URL and compare synthetic content. Confirm Docker's actual published bindings and image IDs. Confirm the stopped containers and volumes existed before retire, then verify their absence and the absence of owned networks and `.runtime/`. Verify the control, supplied images, installed files, and settings sentinel survive.

## Restart and purge

1. Regenerate the synthetic inputs with the guide. Omit the database and its dependency, then add an independently healthy service using a supplied image. Start without changing either script. Verify the new service, missing DB, and responding URL.
2. On the fixture endpoint, give the supplied application image two fresh tags, one exclusively demo-owned and one shared control. Record both IDs. Add only the owned tag and its full image ID to `owned_image_tags`. Run `purge`. Verify absent status, absent owned tag through image inventory, unchanged shared and original tags with their expected ID, and intact control and settings.
3. Remove the ownership mapping and rerun `purge` on the empty demo. Confirm images remain. Prepare inputs and change the app ref to a nonexistent fixture tag with `pull_policy: never`. Run `start` and require nonzero, the missing ref in the diagnostic, and no demo containers or substitute image.
