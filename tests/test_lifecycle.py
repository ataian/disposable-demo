import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PROJECT = "fixture-a101"
OWNER = "io.disposable-demo.owner"
COMPOSE = "com.docker.compose."
IMAGE = "sha256:" + "a" * 64
INFO = ["info", "--format", "{{.ServerVersion}}"]


def bind_fixture_socket(test, path):
    listener = socket.socket(socket.AF_UNIX)
    test.addCleanup(listener.close)
    listener.bind(str(path))
    return f"unix://{path}"

DOCKER = r"""#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
path = Path(os.environ["FAKE_STATE"])
state = json.loads(path.read_text())
with path.with_suffix(".calls").open("a") as log:
    log.write(json.dumps(args) + "\n")
if args[:1] == ["--host"]:
    assert "DOCKER_HOST" not in os.environ and "DOCKER_CONTEXT" not in os.environ
    args = args[2:]
if args == ["info", "--format", "{{.ServerVersion}}"]:
    if state.get("info_failed"):
        sys.exit("synthetic info failure")
    if state.get("replacement_socket"):
        Path(state["replacement_socket"]).replace(path.parent / "engine.sock")
    if not state.get("info_empty"):
        print("28.0.0")
    sys.exit()
if args[:1] == ["compose"]:
    if args[7] == "config":
        print(json.dumps(state["model"]))
    elif args[7] == "stop":
        for row in state["containers"]:
            row["State"]["Status"] = "exited"
    elif args[7] == "up":
        model = state["model"]
        project = model["name"]
        for index, (service, spec) in enumerate(model["services"].items(), start=1):
            image = state["images"].get(spec["image"], {"Id": "sha256:" + "e" * 64})
            labels = {
                **spec["labels"], "com.docker.compose.project": project,
                "com.docker.compose.service": service, "com.docker.compose.container-number": "1",
                "com.docker.compose.project.working_dir": args[2],
                "com.docker.compose.project.config_files": args[6],
            }
            state["containers"].append({
                "Id": format(index, "064x"), "Name": f"/{project}-{service}-1",
                "Image": state.get("up_image", image["Id"]),
                "Config": {"Labels": labels, "Image": spec["image"]},
                "State": {"Status": state.get("up_status", "running")}, "Mounts": [],
                "HostConfig": {"NetworkMode": "default"},
                "NetworkSettings": {"Networks": {}, "Ports": state.get("up_ports", {})},
            })
    else:
        sys.exit("unexpected Compose operation")
elif args[:2] == ["image", "inspect"]:
    if args[-1] not in state["images"]:
        sys.exit("No such image: " + args[-1])
    print(json.dumps([state["images"][args[-1]]]))
elif args[:2] == ["container", "ls"]:
    if state.get("inventory_failed") or (state.get("fail_after_rm") and state.get("removed")):
        sys.exit("inventory failed")
    for row in state["containers"]:
        print(row["Id"])
elif args[:2] == ["container", "inspect"]:
    if state.get("inspect_failed"):
        sys.exit("inspection failed")
    ids = set(args[2:])
    print(json.dumps([row for row in state["containers"] if row["Id"] in ids]))
elif args[:2] == ["container", "stop"]:
    for row in state["containers"]:
        if row["Id"] in args[2:]:
            row["State"]["Status"] = "exited"
elif args[:2] == ["container", "rm"]:
    state["containers"] = [row for row in state["containers"] if row["Id"] not in args[2:]]
    state["removed"] = True
    for network in state["networks"]:
        endpoints = network["Containers"]
        for container_id in set(args[2:]) & endpoints.keys():
            del endpoints[container_id]
            for subnet in network.get("Status", {}).get("IPAM", {}).get("Subnets", {}).values():
                subnet["IPsInUse"] -= 1
                subnet["DynamicIPsAvailable"] += 1
    for volume in state["volumes"]:
        if "UsageData" in volume:
            volume["UsageData"]["RefCount"] = sum(
                any(mount.get("Name") == volume["Name"] for mount in row["Mounts"])
                for row in state["containers"]
            )
    if state.get("drift_after_rm"):
        state["images"]["demo-owned:one"]["Id"] = "sha256:" + "b" * 64
    if state.get("replace_network_after_rm"):
        state["networks"][0]["Id"] = "e" * 64
    if state.get("replace_volume_after_rm"):
        state["volumes"][0]["CreatedAt"] = "2026-11-27T00:01:00Z"
elif args[0] in ("network", "volume"):
    records = state[args[0] + "s"]
    if args[1] == "ls":
        for row in records:
            print(row.get("Id", row["Name"]))
    elif args[1] == "inspect":
        print(json.dumps([row for row in records if row.get("Id", row["Name"]) in args[2:]]))
    elif args[1] == "rm":
        records[:] = [row for row in records if row.get("Id", row["Name"]) not in args[2:]]
    else:
        sys.exit("unexpected resource operation")
elif args[:2] == ["image", "ls"]:
    if state.get("tag_inventory_failed"):
        sys.exit("image inventory failed")
    for tag, image in state["images"].items():
        print(tag, image["Id"])
elif args[:3] == ["image", "rm", "--no-prune"]:
    tag = args[3]
    del state["images"][tag]
    for image in state["images"].values():
        if tag in image["RepoTags"]:
            image["RepoTags"].remove(tag)
else:
    sys.exit("unexpected Docker operation")
path.write_text(json.dumps(state))
"""


class Lifecycle(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.parent = Path(workspace.name)
        self.demo = self.parent / "project with spaces" / "demo"
        self.demo.mkdir(parents=True)
        for script in SCRIPTS.glob("demo*"):
            shutil.copy2(script, self.demo)
        self.host = bind_fixture_socket(self, self.parent / "engine.sock")
        self.config = {"project": PROJECT, "url": "http://127.0.0.1:18080",
                       "docker_host": self.host}
        self.env = {**os.environ, "DOCKER_HOST": "", "DOCKER_CONTEXT": ""}
        (self.demo / "compose.yaml").touch()
        docker = self.parent / "docker"
        docker.write_text(DOCKER)
        docker.chmod(0o700)
        self.state_path = self.parent / "state.json"
        self.compose = ["compose", "--project-directory", str(self.demo),
                        "--project-name", PROJECT, "--file", str(self.demo / "compose.yaml")]
        self.state = {
            "model": {"name": PROJECT, "services": {"web": {
                "image": "demo-web:one", "pull_policy": "never", "labels": {OWNER: PROJECT},
                "ports": [{"host_ip": "127.0.0.1", "published": "18080", "target": 80}]
            }}},
            "images": {"demo-web:one": {"Id": IMAGE, "RepoTags": ["demo-web:one"]}},
            "containers": [], "volumes": [], "networks": [],
        }

    def invoke(self, verb, *, config_bytes=None):
        if self.state_path.exists():
            self.state_path.with_suffix(".calls").unlink(missing_ok=True)
        self.state_path.write_text(json.dumps(self.state))
        if config_bytes is None:
            config_bytes = json.dumps(self.config).encode()
        (self.demo / "demo.json").write_bytes(config_bytes)
        result = subprocess.run(
            [str(self.demo / "demo.sh"), verb], cwd=self.parent,
            env={**self.env, "PATH": f"{self.parent}:{os.environ['PATH']}",
                 "FAKE_STATE": str(self.state_path)},
            capture_output=True, text=True,
        )
        self.state = json.loads(self.state_path.read_text())
        calls = self.state_path.with_suffix(".calls")
        self.raw_calls = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
        self.calls = [call[2:] if call[:1] == ["--host"] else call for call in self.raw_calls]
        return result

    def test_engine_binding_precedes_every_lifecycle_verb(self):
        prefix = ["--host", self.host]
        for verb in ("start", "status", "stop", "retire", "purge"):
            with self.subTest(verb=verb):
                self.assert_success(self.invoke(verb))
                self.assertEqual(self.raw_calls[0], prefix + INFO)
                self.assertTrue(all(call[:2] == prefix for call in self.raw_calls))

    def test_legacy_engine_field_is_ignored_and_config_bytes_are_preserved(self):
        self.config["docker_daemon_id"] = "stale-engine"
        config_bytes = ("  " + json.dumps(self.config, indent=2) + "\n").encode()
        result = self.invoke("status", config_bytes=config_bytes)
        self.assert_success(result)
        self.assertIn(f"{PROJECT}: absent", result.stdout)
        self.assertNotIn("28.0.0", result.stdout + result.stderr)
        self.assertEqual([call for call in self.calls if call[:1] == ["info"]], [INFO])
        self.assertIn(self.compose + ["config", "--format", "json", "--no-env-resolution"], self.calls)
        self.assertEqual((self.demo / "demo.json").read_bytes(), config_bytes)

    def test_unapproved_endpoint_refuses_without_docker(self):
        runtime = self.runtime()
        self.state["containers"] = [self.container()]
        before = json.dumps(self.state).encode()
        for case in ("ambient host", "ambient context", "configured TCP", "missing socket",
                     "regular file", "missing host", "empty host", "symlink socket", "writable directory"):
            with self.subTest(case=case):
                config = self.config.copy()
                env = self.env.copy()
                if case == "ambient host":
                    self.env["DOCKER_HOST"] = bind_fixture_socket(self, self.parent / "other.sock")
                elif case == "ambient context":
                    self.env["DOCKER_CONTEXT"] = "other"
                elif case == "configured TCP":
                    self.config["docker_host"] = "tcp://127.0.0.1:4242"
                elif case == "missing socket":
                    self.config["docker_host"] = f"unix://{self.parent / 'missing.sock'}"
                elif case == "regular file":
                    self.config["docker_host"] = f"unix://{self.demo / 'compose.yaml'}"
                elif case == "missing host":
                    del self.config["docker_host"]
                elif case == "empty host":
                    self.config["docker_host"] = ""
                elif case == "symlink socket":
                    alias = self.parent / "alias.sock"
                    alias.symlink_to(self.parent / "engine.sock")
                    self.config["docker_host"] = f"unix://{alias}"
                else:
                    shared = self.parent / "shared"
                    shared.mkdir()
                    shared.chmod(0o777)
                    self.config["docker_host"] = bind_fixture_socket(self, shared / "engine.sock")
                try:
                    result = self.invoke("purge")
                    self.assert_refused(result)
                    if case in ("configured TCP", "missing host", "empty host"):
                        self.assertIn("Expected an approved Docker Unix socket", result.stderr)
                    self.assertEqual(self.raw_calls, [])
                    self.assertEqual(self.state_path.read_bytes(), before)
                    self.assertEqual((runtime / "input").read_text(), "synthetic data")
                finally:
                    self.config, self.env = config, env

    def test_failed_or_empty_preflight_refuses_before_mutation(self):
        runtime = self.runtime()
        self.state["containers"] = [self.container()]
        for mode in ("info_failed", "info_empty"):
            with self.subTest(mode=mode):
                self.state[mode] = True
                before = json.dumps(self.state).encode()
                result = self.invoke("purge")
                del self.state[mode]
                self.assert_refused(result)
                self.assertIn("Could not reach the configured local Docker Engine", result.stderr)
                self.assertEqual(self.raw_calls, [["--host", self.host, *INFO]])
                self.assertEqual(self.state_path.read_bytes(), before)
                self.assertEqual((runtime / "input").read_text(), "synthetic data")

    def test_socket_replacement_refuses_before_mutation(self):
        runtime = self.runtime()
        replacement = self.parent / "replacement.sock"
        bind_fixture_socket(self, replacement)
        replacement_inode = replacement.stat().st_ino
        self.state["replacement_socket"] = str(replacement)
        self.state["containers"] = [self.container()]
        before = json.dumps(self.state).encode()
        result = self.invoke("purge")
        self.assert_refused(result)
        self.assertIn("socket changed during operation", result.stderr)
        self.assertEqual(self.raw_calls, [["--host", self.host, *INFO]])
        self.assertEqual((self.parent / "engine.sock").stat().st_ino, replacement_inode)
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertEqual((runtime / "input").read_text(), "synthetic data")

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)

    def container(self, status="running", health="healthy"):
        return {
            "Id": "c" * 64, "Name": f"/{PROJECT}-web-1", "Image": IMAGE,
            "Config": {"Labels": {OWNER: PROJECT, COMPOSE + "project": PROJECT,
                                  COMPOSE + "service": "web", COMPOSE + "container-number": "1",
                                  COMPOSE + "project.working_dir": str(self.demo),
                                  COMPOSE + "project.config_files": str(self.demo / "compose.yaml")}},
            "State": {"Status": status, "Health": {"Status": health}},
            "Mounts": [], "HostConfig": {"NetworkMode": "default"},
            "NetworkSettings": {"Networks": {}, "Ports": {}},
        }

    def test_cwd_independent_start(self):
        self.state["model"]["services"]["sidecar"] = {
            "image": "sidecar:one", "pull_policy": "missing", "labels": {OWNER: PROJECT}
        }
        self.assert_success(self.invoke("start"))
        self.assertIn(self.compose + ["config", "--format", "json"], self.calls)
        self.assertIn(self.compose + ["up", "--detach", "--no-build", "--wait", "--wait-timeout", "180"],
                      self.calls)

    def test_status_states(self):
        for status, health, expected in [
            (None, None, "absent"),
            ("exited", "healthy", "stopped"),
            ("running", "starting", "running but not ready"),
            ("running", "healthy", "ready"),
        ]:
            with self.subTest(status=status, health=health):
                self.state["containers"] = [self.container(status, health)] if status else []
                result = self.invoke("status")
                self.assert_success(result)
                self.assertIn(f"{PROJECT}: {expected}\n", result.stdout)
                self.assertIn(self.config["url"], result.stdout)
                if status:
                    self.assertIn(IMAGE, result.stdout)
                    self.assertIn(health, result.stdout)
        self.state["inspect_failed"] = True
        result = self.invoke("status")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("absent", result.stdout)

    def test_missing_image(self):
        self.state["model"]["services"]["web"]["image"] = "demo-web:missing"
        result = self.invoke("start")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("demo-web:missing", result.stderr)
        self.assertFalse(any(call[:1] == ["compose"] and call[7] == "up" for call in self.calls))

    def test_start_rejects_unsafe_or_missing_inputs(self):
        for key, value in [
            ("build", {"context": str(self.demo)}),
            ("ports", [{"target": 80, "published": "18080"}]),
            ("ports", [{"host_ip": "0.0.0.0", "target": 80, "published": "18080"}]),
            ("volumes", [{"type": "bind", "source": str(self.demo / ".runtime" / "missing")}]),
        ]:
            with self.subTest(key=key, value=value):
                service = self.state["model"]["services"]["web"]
                previous = service.get(key)
                service[key] = value
                result = self.invoke("start")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("web", result.stderr)
                self.assertFalse(any(call[:1] == ["compose"] and call[7] == "up"
                                     for call in self.calls))
                service = self.state["model"]["services"]["web"]
                if previous is None:
                    del service[key]
                else:
                    service[key] = previous

    def runtime(self):
        directory = self.demo / ".runtime"
        directory.mkdir(exist_ok=True)
        (directory / "input").write_text("synthetic data")
        (self.demo / "settings.json").write_text('{"preserve":true}')
        return directory

    def add_resource(self, kind, key, *, external=False):
        name = f"{PROJECT}_{key}"
        self.state["model"].setdefault(kind + "s", {})[key] = {
            "name": name, **({"external": True} if external else {"labels": {OWNER: PROJECT}}),
        }
        labels = {} if external else {OWNER: PROJECT, COMPOSE + "project": PROJECT,
                                       COMPOSE + kind: key}
        row = {"Name": name, "Labels": labels, "Driver": "local" if kind == "volume" else "bridge",
               "Scope": "local", "Options": None, "CreatedAt": "2026-11-27T00:00:00Z"}
        if kind == "network":
            row.update(Id="d" * 64, Containers={})
        self.state[kind + "s"].append(row)
        return row

    def foreign(self):
        row = self.container("exited")
        row.update(Id="f" * 64, Name="/foreign", Config={"Labels": None})
        self.state["containers"].append(row)
        return row

    def assert_refused(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.demo / ".runtime" / "input").exists())
        self.assertFalse(any(call[1:2] == ["rm"] or call[1:2] == ["stop"] or
                             (call[:1] == ["compose"] and call[7] in ("up", "stop")) for call in self.calls))

    def test_empty_inventory_and_failed_inventory(self):
        runtime = self.runtime()
        self.state["inventory_failed"] = True
        self.assert_refused(self.invoke("retire"))
        del self.state["inventory_failed"]
        self.assert_success(self.invoke("retire"))
        self.assertFalse(runtime.exists())

    def test_stop_and_retire_stopped_remnants(self):
        runtime = self.runtime()
        self.state["containers"] = [self.container()]
        self.add_resource("network", "default")
        self.add_resource("volume", "state")
        external = self.add_resource("volume", "external", external=True)
        self.assert_success(self.invoke("stop"))
        self.assertIn(self.compose + ["stop"], self.calls)
        self.assertTrue(runtime.exists())
        self.assertEqual(self.state["containers"][0]["State"]["Status"], "exited")
        (runtime / "input").unlink()
        self.assert_success(self.invoke("retire"))
        self.assertFalse(runtime.exists())
        self.assertEqual(self.state["containers"], [])
        self.assertEqual(self.state["networks"], [])
        self.assertEqual(self.state["volumes"], [external])
        self.assertIn("demo-web:one", self.state["images"])
        self.assertTrue((self.demo / "settings.json").exists())
        self.assertTrue((self.demo / "compose.yaml").exists())
        result = self.invoke("status")
        self.assert_success(result)
        self.assertIn("absent", result.stdout)
        self.assertIn(self.compose + ["config", "--format", "json", "--no-env-resolution"], self.calls)

    def test_foreign_consumer_including_ancestor_and_symlink(self):
        runtime = self.runtime()
        alias = self.parent / "runtime-alias"
        alias.symlink_to(runtime, target_is_directory=True)
        volume = self.add_resource("volume", "state")
        network = self.add_resource("network", "default")
        owner = self.container()
        for mount in [
            {"Type": "volume", "Name": volume["Name"], "Source": "/var/lib/docker/volumes/state/_data"},
            *({"Type": "bind", "Source": str(path)} for path in
              (runtime / "input", self.demo.parent, alias, runtime)),
            None,
        ]:
            with self.subTest(mount=mount):
                self.state["containers"] = [owner]
                row = self.foreign()
                if mount:
                    row["Mounts"] = [mount]
                else:
                    row["NetworkSettings"]["Networks"] = {
                        network["Name"]: {"NetworkID": network["Id"]}
                    }
                self.assert_refused(self.invoke("retire"))

    def test_unknown_or_unverifiable_resource(self):
        self.runtime()
        volume = self.add_resource("volume", "state")
        volume["Labels"] = {}
        self.assert_refused(self.invoke("retire"))
        self.state["volumes"][0]["Labels"] = {OWNER: PROJECT}
        del self.state["model"]["volumes"]
        self.assert_refused(self.invoke("retire"))
        self.state["volumes"].clear()
        self.state["containers"] = [self.container()]
        self.state["inspect_failed"] = True
        self.assert_refused(self.invoke("retire"))

    def test_postcheck_failure_preserves_runtime(self):
        runtime = self.runtime()
        self.state["containers"] = [self.container("exited")]
        self.state["fail_after_rm"] = True
        result = self.invoke("retire")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.state["containers"], [])
        self.assertTrue((runtime / "input").exists())
        self.assertTrue((self.demo / "settings.json").exists())

    def add_tags(self):
        tags = ["demo-owned:one", "shared:one"]
        for tag in tags:
            self.state["images"][tag] = {"Id": IMAGE, "RepoTags": tags.copy()}
        self.config["owned_image_tags"] = {tags[0]: IMAGE}
        self.state["model"]["services"]["web"]["image"] = "shared:one"

    def test_purge_only_explicit_tag(self):
        self.runtime()
        self.add_tags()
        self.assert_success(self.invoke("purge"))
        self.assertNotIn("demo-owned:one", self.state["images"])
        self.assertIn("shared:one", self.state["images"])
        self.assertEqual(self.state["images"]["shared:one"]["Id"], IMAGE)
        self.assertEqual([call for call in self.calls if call[:2] == ["image", "rm"]],
                         [["image", "rm", "--no-prune", "demo-owned:one"]])
        self.runtime()
        self.assert_success(self.invoke("purge"))  # Retry after verified tag removal.

    def test_purge_empty_ownership_preserves_compose_image(self):
        self.runtime()
        self.assert_success(self.invoke("purge"))
        self.assertIn("demo-web:one", self.state["images"])
        self.assertFalse(any(call[0] == "image" for call in self.calls))

    def test_purge_drift_or_inspection_failure_refuses(self):
        for problem in ("drift", "inspect", "inventory"):
            with self.subTest(problem=problem):
                self.runtime()
                self.add_tags()
                if problem == "drift":
                    self.state["images"]["demo-owned:one"]["Id"] = "sha256:" + "b" * 64
                elif problem == "inspect":
                    self.state["images"]["demo-owned:one"]["RepoTags"] = ["shared:one"]
                else:
                    self.state["tag_inventory_failed"] = True
                self.assert_refused(self.invoke("purge"))
                self.assertIn("demo-owned:one", self.state["images"])

    def test_running_teardown_ignores_network_status_change(self):
        for verb in ("retire", "purge"):
            with self.subTest(verb=verb):
                runtime = self.runtime()
                container = self.container()
                self.state["containers"] = [container]
                self.state["networks"] = []
                network = self.add_resource("network", "default")
                network["Containers"][container["Id"]] = {"Name": container["Name"].lstrip("/")}
                network["Status"] = {"IPAM": {"Subnets": {
                    "172.20.0.0/24": {"IPsInUse": 4, "DynamicIPsAvailable": 252},
                }}}
                self.add_tags()

                self.assert_success(self.invoke(verb))
                self.assertEqual(self.state["containers"], [])
                self.assertEqual(self.state["networks"], [])
                self.assertIn(["network", "rm", network["Id"]], self.calls)
                self.assertFalse(runtime.exists())
                self.assertIn("shared:one", self.state["images"])
                self.assertEqual("demo-owned:one" in self.state["images"], verb == "retire")

    def test_running_retire_ignores_volume_usage_change(self):
        runtime = self.runtime()
        volume = self.add_resource("volume", "state")
        volume["UsageData"] = {"Size": 128, "RefCount": 1}
        container = self.container()
        container["Mounts"] = [{"Type": "volume", "Name": volume["Name"]}]
        self.state["containers"] = [container]

        self.assert_success(self.invoke("retire"))
        self.assertEqual(self.state["containers"], [])
        self.assertEqual(self.state["volumes"], [])
        self.assertIn(["volume", "rm", volume["Name"]], self.calls)
        self.assertFalse(runtime.exists())

    def test_mutable_resource_changes_preserve_runtime(self):
        for resource in ("tag", "network", "volume"):
            with self.subTest(resource=resource):
                runtime = self.runtime()
                self.state["containers"] = [self.container("exited")]
                if resource == "tag":
                    self.add_tags()
                    self.state["drift_after_rm"] = True
                    result = self.invoke("purge")
                    self.assertIn("demo-owned:one", self.state["images"])
                    self.assertFalse(any(call[:2] == ["image", "rm"] for call in self.calls))
                elif resource == "network":
                    self.add_resource("network", "default")
                    self.state["replace_network_after_rm"] = True
                    result = self.invoke("retire")
                    self.assertEqual(self.state["networks"][0]["Id"], "e" * 64)
                    self.assertFalse(any(call[:2] == ["network", "rm"] for call in self.calls))
                    self.assertIn("Demo network changed before removal", result.stderr)
                else:
                    self.add_resource("volume", "state")
                    self.state["replace_volume_after_rm"] = True
                    result = self.invoke("retire")
                    self.assertEqual(len(self.state["volumes"]), 1)
                    self.assertFalse(any(call[:2] == ["volume", "rm"] for call in self.calls))
                    self.assertIn("Demo volume changed before removal", result.stderr)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.state["containers"], [])
                self.assertTrue((runtime / "input").exists())

    def test_start_checks_actual_image_and_ports(self):
        for key, value, diagnostic in (
                ("up_image", "sha256:" + "b" * 64, "image"),
                ("up_ports", {"80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "18080"}]}, "loopback"),
                ("up_status", "exited", "ready")):
            with self.subTest(key=key):
                self.state["containers"] = []
                self.state[key] = value
                result = self.invoke("start")
                del self.state[key]
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("Ready", result.stdout)

    def test_retire_previous_module_with_verified_identity(self):
        self.runtime()
        removed = self.add_resource("volume", "previous")
        del self.state["model"]["volumes"]
        container = self.container("exited")
        container["Name"] = f"/{PROJECT}-previous-1"
        container["Config"]["Labels"][COMPOSE + "service"] = "previous"
        container["Mounts"] = [{"Type": "volume", "Name": removed["Name"]}]
        self.state["containers"] = [container]
        self.assert_success(self.invoke("retire"))
        self.assertEqual(self.state["containers"], [])
        self.assertEqual(self.state["volumes"], [])

    def test_external_volume_backing_and_foreign_container_dependencies(self):
        runtime = self.runtime()
        external = self.add_resource("volume", "external", external=True)
        external["Options"] = {"type": "none", "o": "bind", "device": str(runtime)}
        self.assert_refused(self.invoke("retire"))

        self.state["volumes"][0]["Options"] = None
        owner = self.container()
        for key, value in (("VolumesFrom", owner["Id"] + ":ro"),
                           ("Links", owner["Name"] + ":/foreign/linked")):
            with self.subTest(key=key):
                self.state["containers"] = [owner]
                foreign = self.foreign()
                foreign["HostConfig"][key] = [value]
                self.assert_refused(self.invoke("retire"))

    def test_start_refuses_foreign_attachment(self):
        self.runtime()
        network = self.add_resource("network", "default")
        foreign = self.foreign()
        network["Containers"][foreign["Id"]] = {"Name": "foreign"}
        self.assert_refused(self.invoke("start"))

    def test_status_reports_docker_remnants(self):
        self.add_resource("volume", "state")
        result = self.invoke("status")
        self.assert_success(result)
        self.assertIn(f"{PROJECT}: stopped", result.stdout)

    def test_purge_refuses_tag_used_by_foreign_container(self):
        self.runtime()
        self.add_tags()
        foreign = self.foreign()
        foreign["Config"]["Image"] = "docker.io/library/demo-owned:one"
        self.assert_refused(self.invoke("purge"))
        foreign = self.state["containers"][0]
        foreign["Config"]["Image"] = "shared:one"
        self.assert_success(self.invoke("purge"))
        self.assertEqual(self.state["containers"], [foreign])
        self.assertIn("shared:one", self.state["images"])

    def test_purge_refuses_malformed_image_tag(self):
        self.runtime()
        self.config["owned_image_tags"] = {"registry::tag": IMAGE}
        result = self.invoke("purge")
        self.assert_refused(result)
        self.assertIn("Invalid owned image tag", result.stderr)
