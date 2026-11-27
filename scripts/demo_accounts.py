"""Prepare private imports and provision users through the demo's Keycloak Admin API."""

import fcntl
import http.client
import io
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from urllib.parse import quote, urlencode, urlsplit
from uuid import uuid4

DIRECTORY = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(DIRECTORY))
from demo_state import (COMPOSE, DOCKER_ID, OWNER, Demo, DemoError, completed_jobs,
                        docker, expected_counts, loopback, ready, require)

IMPORT_DIR = "/opt/keycloak/data/import"
ADMIN_ID = "disposable-demo-admin"
CLIENT_ID = "KC_BOOTSTRAP_ADMIN_CLIENT_ID"
CLIENT_SECRET = "KC_BOOTSTRAP_ADMIN_CLIENT_SECRET"
HTTP_RELAY = "exec 3<>/dev/tcp/127.0.0.1/8080; cat >&3; cat <&3"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def json_object(raw):
    value = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(value, dict), "Expected a JSON object")
    return value


def private_status(info, kind, mode):
    return (kind(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == mode)


def private_read(path, *, optional=False):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        if optional:
            return None
        raise
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(private_status(info, stat.S_ISREG, 0o600) and info.st_nlink == 1,
                f"Expected an operator-owned private file (0600): {path.name}")
        return stream.read()


def private_write(path, content):
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def render(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def valid_password(value):
    return isinstance(value, str) and bool(value.encode()) and "\x00" not in value


def password_policy(path):
    try:
        raw = private_read(path, optional=True)
        settings = {} if raw is None else json_object(raw)
        if "password" not in settings:
            return "test1234"
        policy = settings["password"]
        require(isinstance(policy, dict), "Invalid password policy")
        mode = policy.get("mode")
        if mode == "shared":
            value = policy.get("value")
            require(valid_password(value), "Expected a nonempty shared password")
            return value
        require(mode == "random" and "value" not in policy, "Invalid password policy")
        return None
    except (DemoError, OSError, ValueError):
        raise DemoError("Invalid settings.json or password policy (file must be private, mode 0600)") from None


def valid_name(value):
    return isinstance(value, str) and bool(value) and value.isprintable()


def by_name(rows, field):
    require(isinstance(rows, list), "Expected named entries in the realm definition")
    entries = {}
    for row in rows:
        value = row[field]
        require(valid_name(value) and value not in entries, "Invalid or duplicate realm entry name")
        entries[value] = row
    return entries


def role_names(names, available):
    require(isinstance(names, list) and all(valid_name(name) and name in available for name in names)
            and len(names) == len(set(names)), "Unknown or duplicate demo role")


def realm_definition(path):
    realm = json_object(path.read_bytes())
    name = realm["realm"]
    require(isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name)
            and name.lower() != "master" and realm.get("enabled") is True, "Invalid demo realm")
    require(not realm.get("adminEventsDetailsEnabled"), "Disable Keycloak admin event details")
    clients = by_name(realm.get("clients", []), "clientId")
    users = by_name(realm["users"], "username")
    roles = realm.get("roles", {})
    available_realm = by_name(roles.get("realm", []), "name")
    available_client = {client: by_name(entries, "name")
                        for client, entries in roles.get("client", {}).items()}
    require(available_client.keys() <= clients.keys() and users, "Invalid demo realm clients or users")
    for name, user in users.items():
        require(name == name.lower() and user.get("enabled") is True
                and not ({"credentials", "id", "federationLink", "federatedIdentities",
                          "serviceAccountClientId"} & user.keys())
                and (not realm.get("registrationEmailAsUsername") or name == user.get("email")),
                "Expected an enabled local demo user with a lowercase username and no credentials or ID")
        role_names(user.get("realmRoles", []), available_realm)
        for client, names in user.get("clientRoles", {}).items():
            require(client in available_client, "Unknown demo role client")
            role_names(names, available_client[client])
    return realm, users


def credential(password):
    return {"type": "password", "value": password, "temporary": False}


def admin_environment(secret):
    return [f"{CLIENT_ID}={ADMIN_ID}", f"{CLIENT_SECRET}={secret}"]


def pin_local_engine():
    endpoint = os.environ.get("DOCKER_HOST")
    if not endpoint or os.environ.get("DOCKER_CONTEXT"):
        endpoint = docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").strip()
    url = urlsplit(endpoint)
    require(url.scheme == "unix" and not (url.netloc or url.query or url.fragment)
            and url.path.startswith("/"), "Keycloak requires a local Unix Docker endpoint")
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = endpoint


class Accounts:
    def __init__(self, demo, service):
        self.demo = demo
        self.service = service
        self.password = password_policy(demo.directory / "settings.json")
        self.realm, self.users = realm_definition(demo.directory / "realm.json")
        self.realm_name = self.realm["realm"]
        self.record = demo.runtime / "accounts.json"
        self.env = demo.runtime / "keycloak.env"
        self.admin_secret = None
        self.import_file = demo.runtime / f"{self.realm_name}-realm.json"
        self.mount_target = f"{IMPORT_DIR}/{self.import_file.name}"
        if demo.runtime_identity() is None:
            self.store = self.imported = self.admin_file = None
            return
        require(private_status(demo.runtime.lstat(), stat.S_ISDIR, 0o700),
                "Expected private .runtime directory (0700)")
        raw = private_read(self.record, optional=True)
        self.store = None if raw is None else json_object(raw)
        self.imported = private_read(self.import_file, optional=True)
        self.admin_file = private_read(self.env, optional=True)
        if self.admin_file is not None:
            pattern = f"{CLIENT_ID}={ADMIN_ID}\n{CLIENT_SECRET}=([a-zA-Z0-9_-]{{43}})\n"
            match = re.fullmatch(pattern, self.admin_file.decode("ascii"))
            require(match is not None, "Invalid private Keycloak bootstrap file")
            self.admin_secret = match[1]
        if self.store is None:
            require(self.imported is self.admin_file is None, "Missing private account record")
        else:
            self.validate_store()

    def validate_store(self):
        saved = self.store
        require((saved["project"], saved["realm"]) == (self.demo.project, self.realm_name)
                and re.fullmatch(r"[0-9a-f-]{36}", saved["realm_id"])
                and isinstance(saved["accounts"], dict), "Invalid private account record")
        for entry in saved["accounts"].values():
            require(isinstance(entry, dict) and valid_password(entry["password"])
                    and valid_name(entry["import_id"])
                    and (entry.get("live_id") is None or valid_name(entry["live_id"])),
                    "Invalid private account entry")
        if self.imported is not None:
            require(self.admin_file is not None, "Missing private Keycloak bootstrap file")
            imported = json_object(self.imported)
            require((imported["id"], imported["realm"]) == (saved["realm_id"], self.realm_name),
                    "Prepared Keycloak realm identity changed")
            for name, row in by_name(imported["users"], "username").items():
                entry = saved["accounts"][name]
                require(row["id"] == entry["import_id"]
                        and row["credentials"] == [credential(entry["password"])],
                        "Prepared import disagrees with the private account record")

    def entry(self, user):
        entries = self.store["accounts"]
        name = user["username"]
        if name not in entries:
            entries[name] = {"password": self.password if self.password is not None else secrets.token_urlsafe(24),
                             "import_id": str(uuid4())}
        entry = entries[name]
        entry["realmRoles"] = user.get("realmRoles", [])
        entry["clientRoles"] = user.get("clientRoles", {})
        return entry

    def save(self):
        data = render(self.store)
        if data != private_read(self.record, optional=True):
            private_write(self.record, data)

    def prepare(self):
        if self.store is None:
            self.store = {"project": self.demo.project, "realm": self.realm_name,
                          "realm_id": str(uuid4()), "accounts": {}}
        users = []
        for user in self.users.values():
            entry = self.entry(user)
            users.append({**user, "id": entry["import_id"],
                          "credentials": [credential(entry["password"])]})
        data = render({**self.realm, "id": self.store["realm_id"], "users": users})
        require(self.imported is None or self.imported == data,
                "Prepared realm differs. Keep it for resume and use user for live account additions.")
        self.demo.runtime.mkdir(mode=0o700, exist_ok=True)
        self.save()
        if self.admin_file is None:
            values = admin_environment(secrets.token_urlsafe(32))
            private_write(self.env, ("\n".join(values) + "\n").encode())
        if self.imported is None:
            private_write(self.import_file, data)
        print("Prepared private Keycloak inputs in .runtime/")

    def prepared(self):
        require(self.store is not None and self.admin_file is not None and self.imported is not None,
                "Prepare the private Keycloak inputs before starting or provisioning")

    def service_model(self, model):
        spec = model["services"].get(self.service)
        require(spec is not None, f"Configured Keycloak service is absent: {self.service}")
        require(spec.get("image") and spec.get("build") is None
                and (spec.get("labels") or {}).get(OWNER) == self.demo.project
                and not spec.get("network_mode"), "Unverified Keycloak service configuration")
        mounts = [mount for mount in spec.get("volumes", []) if mount["target"] == self.mount_target]
        require(len(mounts) == 1 and mounts[0].get("type") == "bind"
                and mounts[0].get("source") == str(self.import_file) and mounts[0].get("read_only") is True,
                "Expected a read-only bind of the prepared Keycloak import")
        require(all(loopback(port.get("host_ip")) for port in spec.get("ports", [])),
                "Keycloak publishes a non-loopback port")
        return spec

    def container(self):
        model = self.demo.model()
        spec = self.service_model(model)
        containers, networks, _ = self.demo.snapshot(model)
        matches = [row for row in containers.values()
                   if row["Config"]["Labels"][COMPOSE + "service"] == self.service]
        require(len(matches) == 1, "Expected one verified Keycloak container")
        row, = matches
        mode = row["HostConfig"]["NetworkMode"]
        attachment = (row["NetworkSettings"]["Networks"] or {}).get(mode)
        require(DOCKER_ID.fullmatch(row["Id"]) and ready(row, False)
                and row["Config"]["Image"] == spec["image"]
                and mode in networks and attachment is not None
                and attachment["NetworkID"] == networks[mode]["Id"],
                "Unverified or unready Keycloak container")
        for bindings in (row["NetworkSettings"].get("Ports"), row["HostConfig"].get("PortBindings")):
            require(all(loopback(port["HostIp"]) for ports in (bindings or {}).values()
                        for port in ports or []), "Keycloak has a non-loopback Engine binding")
        mounts = [mount for mount in row["Mounts"] if mount["Destination"] == self.mount_target]
        require(len(mounts) == 1 and mounts[0]["Type"] == "bind"
                and mounts[0]["Source"] == str(self.import_file) and mounts[0]["RW"] is False,
                "Keycloak does not mount the prepared demo import")
        env = row["Config"].get("Env", [])
        require(not any(item.startswith("KC_HTTP_ACCESS_LOG_ENABLED=")
                        and item != "KC_HTTP_ACCESS_LOG_ENABLED=false" for item in env),
                "Disable Keycloak HTTP access logging")
        actual = [item for item in env if item.partition("=")[0] in (CLIENT_ID, CLIENT_SECRET)]
        require(sorted(actual) == sorted(admin_environment(self.admin_secret)),
                "Keycloak does not have this demo's bootstrap client")
        return row["Id"]

    def user(self):
        api = Keycloak(self.container(), self.realm_name, self.store["realm_id"], self.admin_secret)
        users = []
        for name, user in self.users.items():
            current = api.user_named(name)
            saved = self.store["accounts"].get(name, {})
            if current is not None:
                require(current["id"] in (saved.get("import_id"), saved.get("live_id"))
                        and current.get("enabled") is True,
                        "Existing Keycloak user does not match the private demo account record")
            roles = api.role_sets(user)
            changes = api.missing_roles(current["id"], roles) if current is not None else roles
            users.append((user, current, changes))
        for user, current, roles in users:
            entry = self.entry(user)
            if current is None:
                # Keep the chosen password across failed creates and subsequent retries.
                self.save()
                entry["live_id"] = api.create(user, entry["password"])
                self.save()
                current = api.user_named(user["username"])
                require(current is not None and current["id"] == entry["live_id"]
                        and current["enabled"] is True, "Keycloak user creation could not be verified")
            api.assign(current["id"], roles)
        self.save()
        print("Verified demo accounts and roles. Operator handover file: .runtime/accounts.json")


class ResponseBuffer(io.BytesIO):
    def makefile(self, mode):
        return self


def segment(value):
    return quote(value, safe="")


class Keycloak:
    def __init__(self, container, realm, realm_id, admin_secret):
        self.container = container
        self.realm = "/admin/realms/" + segment(realm)
        self.token = None
        form = urlencode({"grant_type": "client_credentials", "client_id": ADMIN_ID,
                          "client_secret": admin_secret})
        self.token = self.request("POST", "/realms/master/protocol/openid-connect/token",
                                  "authenticate", form=form)["access_token"]
        require(isinstance(self.token, str) and re.fullmatch(r"[A-Za-z0-9._~-]+", self.token),
                "Invalid Keycloak admin token")
        result = self.request("GET", self.realm, "verify realm")
        require((result["realm"], result["id"]) == (realm, realm_id),
                "Keycloak realm does not belong to this demo")
        require(not result.get("adminEventsDetailsEnabled"), "Disable Keycloak admin event details")

    def request(self, method, path, action, *, data=None, form=None, status=200):
        headers = [f"{method} {path} HTTP/1.1", "Host: localhost:8080", "Connection: close"]
        if self.token is not None:
            headers.append(f"Authorization: Bearer {self.token}")
        body = b""
        if form is not None or data is not None:
            body = form.encode() if form is not None else json.dumps(data).encode()
            content_type = "application/x-www-form-urlencoded" if form is not None else "application/json"
            headers.extend([f"Content-Type: {content_type}", f"Content-Length: {len(body)}"])
        raw = ("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + body
        result = subprocess.run(["docker", "exec", "-i", self.container, "/bin/bash", "-pec", HTTP_RELAY],
                                input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
        require(result.returncode == 0, f"Keycloak could not {action}")
        with http.client.HTTPResponse(ResponseBuffer(result.stdout)) as response:
            response.begin()
            require(response.status == status, f"Keycloak could not {action} (HTTP {response.status})")
            if status == 201:
                return response.getheader("Location")
            if status == 200:
                return json.loads(response.read())

    def find(self, path, field, name):
        rows = self.request("GET", self.realm + path, f"look up {field}")
        matches = [row for row in rows if row.get(field) == name]
        require(len(matches) <= 1 and all(valid_name(row.get("id")) for row in matches),
                "Ambiguous Keycloak lookup")
        return matches[0] if matches else None

    def user_named(self, name):
        return self.find("/users?" + urlencode({"username": name, "exact": "true"}), "username", name)

    def create(self, user, password):
        payload = {key: value for key, value in user.items() if key not in {"realmRoles", "clientRoles"}}
        location = self.request("POST", self.realm + "/users", "create demo user",
                                data={**payload, "credentials": [credential(password)]}, status=201)
        require(isinstance(location, str), "Missing Keycloak location for created user")
        prefix = self.realm + "/users/"
        path = urlsplit(location).path
        id_ = path.removeprefix(prefix)
        require(path.startswith(prefix) and re.fullmatch(r"[a-zA-Z0-9_-]+", id_),
                "Unexpected Keycloak location for created user")
        return id_

    def role_sets(self, user):
        def get_roles(prefix, names):
            result = []
            for name in names:
                role = self.request("GET", self.realm + prefix + segment(name), "look up demo role")
                require(role["name"] == name and valid_name(role["id"]), "Unexpected Keycloak role")
                result.append(role)
            return result

        roles = {"realm": get_roles("/roles/", user.get("realmRoles", []))}
        for client, names in user.get("clientRoles", {}).items():
            match = self.find("/clients?" + urlencode({"clientId": client}), "clientId", client)
            require(match is not None, "Missing Keycloak demo client")
            id_ = segment(match["id"])
            roles[f"clients/{id_}"] = get_roles(f"/clients/{id_}/roles/", names)
        return {key: values for key, values in roles.items() if values}

    def mapping(self, id_, key):
        return f"{self.realm}/users/{segment(id_)}/role-mappings/{key}"

    def missing_roles(self, id_, roles):
        changes = {}
        for key, desired in roles.items():
            current = self.request("GET", self.mapping(id_, key), "read demo roles")
            ids = {entry["id"] for entry in current}
            changes[key] = [entry for entry in desired if entry["id"] not in ids]
        return changes

    def assign(self, id_, roles):
        for key, missing in roles.items():
            if missing:
                self.request("POST", self.mapping(id_, key), "assign demo roles", data=missing, status=204)
        require(not any(self.missing_roles(id_, roles).values()), "Keycloak demo roles are incomplete")


class PrivateCompose(Demo):
    def compose(self, *args):
        # Config and startup diagnostics can include resolved env-file contents.
        try:
            return docker("compose", "--project-directory", str(self.directory),
                          "--project-name", self.project, "--file", str(self.file), *args)
        except DemoError as error:
            if args[0] != "up":
                raise
            try:
                detail = self.start_failure()
            except (DemoError, OSError, ValueError, KeyError, TypeError, AttributeError):
                detail = "Could not verify service readiness after startup failure"
            raise DemoError(f"{error}. {detail}") from None

    def start_failure(self):
        model = self.model()
        owned, _ = self.partition_containers(model)
        remaining = expected_counts(model)
        jobs = completed_jobs(model)
        for container in owned.values():
            service = container["Config"]["Labels"][COMPOSE + "service"]
            if service in remaining and ready(container, service in jobs):
                remaining[service] -= 1
        unavailable = [f"{name} ({model['services'][name]['image']})"
                       for name, count in remaining.items() if count != 0]
        if unavailable:
            return "Services missing or unready: " + ", ".join(unavailable)
        return "All expected services are currently ready. Inspect status before retrying"


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"prepare", "start", "user"}:
        sys.exit("Usage: demo_accounts.py {prepare|start|user}")
    action = sys.argv[1]
    try:
        config = json_object((DIRECTORY / "demo.json").read_bytes())
        if "keycloak_service" not in config:
            if action == "start":
                os.execv(sys.executable, [sys.executable, "-I", str(DIRECTORY / "demo_state.py"), "start"])
            print("No Keycloak service selected")
            return
        service = config["keycloak_service"]
        require(isinstance(service, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", service),
                "Invalid keycloak_service")
        demo = PrivateCompose(DIRECTORY)
        os.chdir(DIRECTORY)
        fd = os.open(DIRECTORY, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            accounts = Accounts(demo, service)
            if action in {"start", "user"}:
                accounts.prepared()
                pin_local_engine()
            if action == "start":
                spec = accounts.service_model(demo.model(resolve_inputs=True))
                environment = spec.get("environment") or {}
                require(all(environment.get(key) == value for key, value in
                            (item.split("=", 1) for item in admin_environment(accounts.admin_secret))),
                        "Compose does not use the private Keycloak bootstrap settings")
                demo.start()
            else:
                getattr(accounts, action)()
        finally:
            os.close(fd)
    except DemoError as error:
        sys.exit(f"demo: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError,
            http.client.HTTPException, subprocess.SubprocessError):
        sys.exit("demo: Keycloak operation failed. Check private inputs, demo lock and service readiness.")


if __name__ == "__main__":
    main()
