# Local demo

Replace example values and preparation checks with the target project's actual contract.

- Commands: run the absolute `demo.sh` path with `start`, `status`, `stop`, `retire`, or `purge`.
- URL and identity: use `demo.json`. Preserve `project` on reinstall. Keep Compose ownership labels and resource declarations consistent until retirement.
- Preparation: keep source definitions beside the Compose file. Exclude `.runtime/` and `settings.json` from Git. Create only the selected services' synthetic inputs under `.runtime/` before first start and after retirement. For the example, prepare a synthetic `index.html`.
- Database: record how the selected image creates the database before migrations, how synthetic rows are seeded after schema creation, and which read-only query confirms them. Do not reset populated data on resume.
- Verify: run `status`, compare actual image IDs with the supplied images, and check the loopback URL and expected synthetic content.
- Resume: `stop` then `start` with retained inputs and volumes. Keep settings intact.
- Cleanup: use `retire` to discard runtime data. Use `purge` only when the declared tags were created exclusively for this demo and their recorded IDs match. On refusal, report the resource and preserve inputs for retry.
