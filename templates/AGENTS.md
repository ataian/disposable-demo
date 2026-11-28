# Local demo

Replace example values and preparation checks with the target project's contract.

- Commands. Run the absolute `demo.sh` path with `start`, `status`, `stop`, `retire` or `purge`. Use `user` only for selected Keycloak.
- Identity. Use the URL, stable project and operator-approved absolute local Unix socket (`docker_host`) from `demo.json`. Preserve the binding, ownership labels and resource definitions until retirement. The runtime validates the socket and checks reachability before Engine operations. Stop if it refuses the binding.
- Prepare before first start and after retirement. Keep nonsecret inputs beside Compose. Exclude `.runtime/` and `settings.json` from Git. Set `DEMO` to this directory's absolute path. Create `"$DEMO/.runtime"` with mode `0700`. Write a synthetic `index.html` for the example web service.
- Application DB. Copy the retained example SQL to `.runtime/10-init.sql` and `.runtime/20-seed.sql` when selecting application PostgreSQL. The image creates `POSTGRES_DB` before ordered init scripts. In this fixture, `10-init.sql` creates the schema and `20-seed.sql` inserts idempotently. For app-owned migrations, run the seed after migration completion and use a read-only query against the target schema. Never reset populated data on resume.
- Keycloak. Retain nonsecret `realm.json`. Run `python3 -I "$DEMO/demo_accounts.py" prepare`. Bind the resulting `<realm>-realm.json` read-only and use the private bootstrap env file. Keep the provider's own data volume. Omit application PostgreSQL independently. Set the service UID to the import owner's mapped UID.
- Settings. Read or edit `settings.json` in a private editor while stopped. Keep mode `0600` and preserve unrelated keys and explicit choices. An absent policy uses `test1234` for new demo accounts. Invalid settings fail. Existing users keep their provisioned passwords.
- Verify. Run `status`, compare Engine image IDs, and check the URL. Query `SELECT id, note FROM review.demo_items ORDER BY id` for the example DB. For Keycloak, check expected realm and client roles in a synthetic user's login claims locally. Keep tokens and passwords out of output. For direct handover, the operator opens `.runtime/accounts.json` in a private editor.
- Resume. Run `stop` then `start` with retained inputs and volumes.
- Cleanup. Use `retire` to discard owned runtime state. Use `purge` only for explicitly declared demo-owned tags with verified IDs. On refusal, report the resource and preserve inputs for retry.
