import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_lifecycle import COMPOSE, IMAGE, OWNER, PROJECT, SCRIPTS


FAKE_DOCKER = r"""#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
from urllib.parse import unquote

args = sys.argv[1:]
root = Path(os.environ["ACCOUNT_FIXTURE"])
with (root / "calls").open("a") as log:
    log.write(json.dumps(args) + "\n")
state_file = root / "engine.json"
state = json.loads(state_file.read_text())
if args[0] == "compose":
    if args[7] == "up" and state.get("allow_up"):
        sys.exit()
    if args[7] != "config":
        sys.exit("unexpected Compose mutation: " + state["expected_password"])
    print(json.dumps(state["model"]))
elif args[:2] == ["container", "ls"]:
    print(state["container"]["Id"])
elif args[:2] == ["container", "inspect"]:
    print(json.dumps([state["container"]]))
elif args[:2] == ["network", "ls"]:
    print(state["network"]["Id"])
elif args[:2] == ["network", "inspect"]:
    print(json.dumps([state["network"]]))
elif args[:2] == ["volume", "ls"]:
    pass
elif args[:2] == ["exec", "-i"] and args[2] == state["container"]["Id"]:
    headers, body = sys.stdin.buffer.read().split(b"\r\n\r\n", 1)
    method, path, _ = headers.splitlines()[0].decode().split()
    path = unquote(path)
    realm = "/admin/realms/review"
    code, data, location = 200, None, ""
    if path == "/realms/master/protocol/openid-connect/token":
        assert method == "POST" and b"grant_type=client_credentials" in body
        data = {"access_token": "synthetic-admin-token"}
    elif not b"Authorization: Bearer synthetic-admin-token" in headers:
        code = 401
    elif path == realm:
        data = {"id": state["realm_id"], "realm": "review"}
    elif path == realm + "/clients?clientId=review-web":
        data = [{"id": "decoy-client", "clientId": "unrelated"},
                {"id": "client-42", "clientId": "review-web"}]
    elif path == realm + "/roles/reviewer":
        data = {"id": "role-42", "name": "reviewer"}
    elif path == realm + "/clients/client-42/roles/view":
        data = {"id": "role-43", "name": "view"}
    elif path.startswith(realm + "/users?"):
        name = path.split("username=")[1].split("&")[0]
        data = [{"id": "decoy-user", "username": "unrelated"}]
        if name in state["users"]:
            data.append(state["users"][name])
            if name == "reviewer" and state.pop("fail_post_create_lookup", False):
                code = 503
    elif path == realm + "/users" and method == "POST":
        row = json.loads(body)
        name = row["username"]
        assert name not in state["users"]
        assert row["credentials"][0]["value"] == state["expected_password"]
        row.pop("credentials")
        row["id"] = "user-42"
        state["users"][name] = row
        state["created"] += 1
        code, location = 201, "Location: http://localhost" + realm + "/users/user-42\r\n"
    elif "/role-mappings/" in path:
        key = path.rsplit("/role-mappings/", 1)[1]
        if method == "GET":
            data = state["roles"].get(key, [])
        elif method == "POST":
            state["roles"][key] = json.loads(body)
            state["assigned"] += 1
            code = 204
    else:
        code = 404
        data = {"untrusted": "synthetic-response-secret"}
    state_file.write_text(json.dumps(state))
    payload = json.dumps(data).encode() if data is not None else b""
    sys.stdout.buffer.write(f"HTTP/1.1 {code} Fixture\r\n{location}Content-Length: {len(payload)}\r\n\r\n".encode() + payload)
else:
    sys.exit("unexpected Docker operation")
"""


class Accounts(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.demo = self.root / "project with spaces" / "demo"
        self.demo.mkdir(parents=True)
        for script in SCRIPTS.glob("demo*"):
            shutil.copy2(script, self.demo / script.name)
        self.settings = self.demo / "settings.json"
        self.config = self.demo / "demo.json"
        self.config.write_text(json.dumps({
            "project": PROJECT, "url": "http://127.0.0.1:18080", "keycloak_service": "identity",
        }))
        self.definition = self.demo / "realm.json"
        self.definition.write_text(json.dumps({
            "realm": "review", "enabled": True,
            "clients": [{"clientId": "unrelated"}, {"clientId": "review-web"}],
            "roles": {"realm": [{"name": "unrelated"}, {"name": "reviewer"}],
                      "client": {"review-web": [{"name": "view"}]}},
            "users": [
                {"username": "other", "enabled": True},
                {"username": "reviewer", "enabled": True, "realmRoles": ["reviewer"],
                 "clientRoles": {"review-web": ["view"]}},
            ],
        }))
        self.runtime = self.demo / ".runtime"
        self.record = self.runtime / "accounts.json"
        self.realm = self.runtime / "review-realm.json"
        docker = self.root / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        self.env = {**os.environ, "PATH": str(self.root) + ":" + os.environ["PATH"],
                    "ACCOUNT_FIXTURE": str(self.root)}

    def run_command(self, *args, success=True):
        result = subprocess.run(args, cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def prepare(self, success=True):
        return self.run_command("python3", "-I", self.demo / "demo_accounts.py", "prepare",
                                success=success)

    def settings_value(self, value):
        self.settings.write_text(json.dumps(value))
        self.settings.chmod(0o600)

    def passwords(self):
        return {name: entry["password"]
                for name, entry in json.loads(self.record.read_text())["accounts"].items()}

    def test_shared_password(self):
        value = "synthetic ' \" $ ` & \\ password"
        settings = {"password": {"mode": "shared", "value": value}, "sentinel": 0}
        self.settings_value(settings)
        result = self.prepare()
        self.assertNotIn(value, result.stdout + result.stderr)
        self.assertEqual(self.passwords(), {"other": value, "reviewer": value})
        imported = json.loads(self.realm.read_text())["users"]
        self.assertEqual({row["credentials"][0]["value"] for row in imported}, {value})
        self.assertEqual(json.loads(self.settings.read_text()), settings)
        self.assertEqual(self.runtime.stat().st_mode & 0o777, 0o700)
        for path in self.runtime.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_absent_password(self):
        self.prepare()
        self.assertEqual(self.passwords(), {"other": "test1234", "reviewer": "test1234"})
        self.settings_value({"sentinel": True})
        self.prepare()
        self.assertEqual(set(self.passwords().values()), {"test1234"})

    def test_random_reuse(self):
        self.settings_value({"password": {"mode": "random"}})
        self.prepare()
        before = self.passwords()
        self.assertEqual(len(set(before.values())), 2)
        self.prepare()
        self.assertEqual(self.passwords(), before)
        self.settings_value({"password": {"mode": "shared", "value": "new choice"}})
        self.prepare()
        self.assertEqual(self.passwords(), before)

    def test_invalid_settings(self):
        for lexical in ("{", "[]", '{"password":null}', '{"password":{}}',
                        '{"password":{"mode":"shared"}}', '{"password":{"mode":"random","value":"x"}}'):
            with self.subTest(lexical=lexical):
                self.settings.write_text(lexical)
                self.settings.chmod(0o600)
                self.prepare(success=False)
                self.run_command(self.demo / "demo.sh", "user", success=False)
                self.run_command(self.demo / "demo.sh", "start", success=False)
                self.assertFalse(self.runtime.exists())
                self.assertFalse((self.root / "calls").exists())

    def engine_fixture(self, wrong_owner=False):
        realm = json.loads(self.realm.read_text())
        labels = {OWNER: "foreign" if wrong_owner else PROJECT, COMPOSE + "project": PROJECT,
                  COMPOSE + "service": "identity", COMPOSE + "container-number": "1",
                  COMPOSE + "project.working_dir": str(self.demo),
                  COMPOSE + "project.config_files": str(self.demo / "compose.yaml")}
        target = "/opt/keycloak/data/import/review-realm.json"
        network = f"{PROJECT}_default"
        network_id = "2" * 64
        (self.root / "engine.json").write_text(json.dumps({
            "realm_id": realm["id"], "expected_password": self.passwords()["reviewer"],
            "model": {"name": PROJECT, "services": {"identity": {
                "image": "example-keycloak:26", "labels": {OWNER: PROJECT},
                "volumes": [{"type": "bind", "source": str(self.realm), "target": target,
                             "read_only": True}],
            }}, "networks": {"default": {"name": network, "labels": {OWNER: PROJECT}}}},
            "network": {"Id": network_id, "Name": network, "Scope": "local",
                        "Labels": {OWNER: PROJECT, COMPOSE + "project": PROJECT, COMPOSE + "network": "default"},
                        "Containers": {"1" * 64: {}}},
            "container": {"Id": "1" * 64, "Name": f"/{PROJECT}-identity-1", "Image": IMAGE,
                          "Config": {"Labels": labels, "Image": "example-keycloak:26",
                                     "Env": (self.runtime / "keycloak.env").read_text().splitlines()},
                          "State": {"Status": "running", "Health": {"Status": "healthy"}},
                          "Mounts": [{"Type": "bind", "Source": str(self.realm), "Destination": target,
                                      "RW": False}],
                          "NetworkSettings": {"Ports": {}, "Networks": {network: {"NetworkID": network_id}}},
                          "HostConfig": {"NetworkMode": network, "PortBindings": {}}},
            "users": {"other": realm["users"][0]}, "roles": {},
            "created": 0, "assigned": 0,
        }))

    def test_match_by_name(self):
        self.settings_value({"password": {"mode": "random"}})
        self.prepare()
        before = self.passwords()
        self.engine_fixture()
        for _ in range(2):
            result = self.run_command(self.demo / "demo.sh", "user")
            for secret in (*before.values(), "synthetic-admin-token"):
                self.assertNotIn(secret, result.stdout + result.stderr)
                self.assertNotIn(secret, (self.root / "calls").read_text())
        observed = json.loads((self.root / "engine.json").read_text())
        self.assertEqual((observed["created"], observed["assigned"]), (1, 2))
        self.assertEqual(self.passwords(), before)

    def test_user_uses_plain_docker_for_compose_and_exec(self):
        self.prepare()
        self.engine_fixture()
        self.run_command(self.demo / "demo.sh", "user")
        calls = [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]
        self.assertEqual(calls[0][0], "compose")
        self.assertIn("exec", {call[0] for call in calls})

    def test_auth_start_uses_plain_docker_for_compose(self):
        self.prepare()
        self.engine_fixture()
        engine = self.root / "engine.json"
        state = json.loads(engine.read_text())
        state["allow_up"] = True
        state["model"]["services"]["identity"]["environment"] = dict(
            item.split("=", 1) for item in state["container"]["Config"]["Env"])
        engine.write_text(json.dumps(state))
        self.run_command(self.demo / "demo.sh", "start")
        calls = [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]
        self.assertEqual(calls[0][0], "compose")
        self.assertIn(["up", "--detach", "--no-build", "--wait", "--wait-timeout", "180"],
                      [call[7:] for call in calls if call[0] == "compose"])

    def test_prepare_stays_offline(self):
        self.prepare()
        self.assertTrue(self.record.is_file())
        self.assertFalse((self.root / "calls").exists())

    def test_refuses_foreign_container_and_runtime_symlinks(self):
        self.prepare()
        self.engine_fixture(wrong_owner=True)
        self.run_command(self.demo / "demo.sh", "user", success=False)
        self.assertFalse(any(json.loads(line)[:1] == ["exec"]
                             for line in (self.root / "calls").read_text().splitlines()))
        outside = self.root / "outside"
        self.record.rename(outside)
        saved = outside.read_bytes()
        self.record.symlink_to(outside)
        self.prepare(success=False)
        self.assertEqual(outside.read_bytes(), saved)

    def test_omitted_module_skips_without_docker(self):
        config = json.loads(self.config.read_text())
        del config["keycloak_service"]
        self.config.write_text(json.dumps(config))
        self.run_command(self.demo / "demo.sh", "user")
        self.assertFalse(self.runtime.exists())
        self.assertFalse((self.root / "calls").exists())

    def test_auth_start_checks_preparation_and_suppresses_raw_compose_error(self):
        self.run_command(self.demo / "demo.sh", "start", success=False)
        self.assertFalse((self.root / "calls").exists())
        self.settings_value({"password": {"mode": "shared", "value": "synthetic-start-secret"}})
        self.prepare()
        self.engine_fixture()
        engine = self.root / "engine.json"
        state = json.loads(engine.read_text())
        state["model"]["services"]["identity"]["environment"] = dict(
            item.split("=", 1) for item in state["container"]["Config"]["Env"])
        state["container"]["State"]["Health"]["Status"] = "starting"
        engine.write_text(json.dumps(state))
        result = self.run_command(self.demo / "demo.sh", "start", success=False)
        self.assertIn("up --detach --no-build --wait --wait-timeout 180", result.stderr)
        self.assertIn("Services missing or unready: identity (example-keycloak:26)", result.stderr)
        self.assertNotIn("synthetic-start-secret", result.stdout + result.stderr)

    def test_refuses_unverified_realm_or_user_before_mutation(self):
        self.prepare()
        for changed in ("realm", "user", "namespace"):
            with self.subTest(changed=changed):
                self.engine_fixture()
                engine = self.root / "engine.json"
                state = json.loads(engine.read_text())
                if changed == "realm":
                    state["realm_id"] = "foreign"
                elif changed == "user":
                    state["users"]["reviewer"] = {"id": "foreign", "username": "reviewer", "enabled": True}
                else:
                    state["container"]["HostConfig"]["NetworkMode"] = "container:foreign"
                engine.write_text(json.dumps(state))
                result = self.run_command(self.demo / "demo.sh", "user", success=False)
                self.assertIn("demo:", result.stderr)
                self.assertEqual(engine.read_bytes(), json.dumps(state).encode())

    def test_retries_after_created_user_lookup_failure(self):
        self.prepare()
        self.engine_fixture()
        before = self.passwords()
        engine = self.root / "engine.json"
        state = json.loads(engine.read_text())
        state["fail_post_create_lookup"] = True
        engine.write_text(json.dumps(state))
        self.run_command(self.demo / "demo.sh", "user", success=False)
        self.run_command(self.demo / "demo.sh", "user")
        observed = json.loads(engine.read_text())
        self.assertEqual((observed["created"], observed["assigned"]), (1, 2))
        self.assertEqual(self.passwords(), before)
