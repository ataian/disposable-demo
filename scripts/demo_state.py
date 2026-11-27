"""Compose lifecycle and checked Docker Engine state for a local demo."""

import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from urllib.parse import urlsplit


OWNER = "io.disposable-demo.owner"
COMPOSE = "com.docker.compose."
IMAGE_ID = re.compile(r"sha256:[a-f0-9]{64}")
DOCKER_ID = re.compile(r"[a-f0-9]{64}")
RESOURCE_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")
STOPPED = {"created", "exited", "dead"}
REPO_COMPONENT = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
REGISTRY = r"(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:]+\])(?::[0-9]+)?"
IMAGE_TAG = re.compile(rf"(?:{REGISTRY}/)?(?:{REPO_COMPONENT}/)*"
                       rf"{REPO_COMPONENT}:[a-zA-Z0-9_][a-zA-Z0-9_.-]{{0,127}}")


class DemoError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise DemoError(message)


class DockerEngine:
    def __init__(self, host, daemon_id):
        require(isinstance(host, str) and host.isprintable() and host == host.strip()
                and host.startswith("unix:///")
                and not any(char in host for char in "%?#"), "Expected an approved Docker Unix socket")
        self.socket = Path(host.removeprefix("unix://"))
        require(host == f"unix://{self.socket}" and self.socket.anchor == "/" and ".." not in self.socket.parts,
                "Expected a normalized Docker Unix socket path")
        require(isinstance(daemon_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9:_-]*", daemon_id),
                "Expected a trusted Docker daemon ID in demo.json")
        self.env = os.environ.copy()
        require(self.env.pop("DOCKER_HOST", "") in ("", host) and
                not self.env.pop("DOCKER_CONTEXT", ""), "Docker environment conflicts with the approved endpoint")
        self.command = ["docker", "--host", host]
        self.trusted_owners = {0, os.geteuid()}
        for directory in reversed(self.socket.parents):
            info = directory.lstat()
            # Sticky directories protect the next path entry when its owner is trusted too.
            require(stat.S_ISDIR(info.st_mode) and info.st_uid in self.trusted_owners
                    and (not info.st_mode & 0o022 or info.st_mode & stat.S_ISVTX),
                    "Approved Docker socket has an untrusted parent directory")
        self.identity = self.socket_identity()
        try:
            actual = self.output("info", "--format", "{{.ID}}", timeout=10).strip()
        except (OSError, subprocess.SubprocessError, DemoError):
            raise DemoError("Could not verify the approved Docker daemon ID") from None
        require(actual == daemon_id, "Docker daemon ID does not match demo.json")

    def socket_identity(self):
        try:
            info = self.socket.lstat()
        except OSError:
            raise DemoError("Approved Docker socket unavailable") from None
        require(stat.S_ISSOCK(info.st_mode) and info.st_uid in self.trusted_owners,
                "Approved Docker path is not a trusted Unix socket")
        return info.st_dev, info.st_ino

    def run(self, *args, **options):
        require(self.socket_identity() == self.identity, "Approved Docker socket changed during operation")
        return subprocess.run([*self.command, *args], env=self.env, **options)

    def output(self, *args, report=False, timeout=None):
        result = self.run(*args, capture_output=True, text=True, timeout=timeout)
        if result.returncode:
            if report and result.stderr:
                print(result.stderr.rstrip(), file=sys.stderr)
            raise DemoError("Docker command failed: " + " ".join(args))
        return result.stdout


def familiar_tag(tag):
    # Engine listings can omit Docker Hub's registry and official-image namespace.
    if tag.startswith(("docker.io/", "index.docker.io/")):
        tag = tag.split("/", 1)[1]
        if tag.startswith("library/"):
            tag = tag[len("library/"):]
    elif tag.startswith("library/"):
        tag = tag[len("library/"):]
    return tag


def paths_intersect(left, right):
    return any(source.is_relative_to(target) or target.is_relative_to(source)
               for source in (Path(os.path.normpath(left)), left.resolve())
               for target in (right, right.resolve()))


def expected_counts(model):
    counts = {}
    for name, service in model["services"].items():
        replicas = service.get("scale", (service.get("deploy") or {}).get("replicas", 1))
        if replicas:
            counts[name] = replicas
    return counts


def completed_jobs(model):
    return {dependency for service in model["services"].values()
            for dependency, spec in service.get("depends_on", {}).items()
            if spec.get("condition") == "service_completed_successfully"}


def container_health(row):
    return (row["State"].get("Health") or {}).get("Status", "none")


def ready(row, completed_job):
    state = row["State"]
    if completed_job and state["Status"] == "exited":
        return state["ExitCode"] == 0
    return state["Status"] == "running" and container_health(row) in {"healthy", "none"}


def loopback(address):
    try:
        return ipaddress.ip_address(address.strip("[]")).is_loopback
    except (ValueError, AttributeError):
        return False


class Demo:
    def __init__(self, directory):
        self.directory = directory
        self.runtime = directory / ".runtime"
        self.file = directory / "compose.yaml"
        settings = json.loads((directory / "demo.json").read_text())
        self.docker_host = settings.get("docker_host")
        self.docker_daemon_id = settings.get("docker_daemon_id")
        self.project = settings["project"]
        require(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.project), "Invalid demo project name")
        self.owned_image_tags = settings.get("owned_image_tags", {})
        self.url = settings["url"]
        url = urlsplit(self.url)
        require(url.scheme in ("http", "https") and
                (url.hostname == "localhost" or loopback(url.hostname)) and
                url.username is None and url.password is None, "Expected a local demo URL")

    def verify_engine(self):
        self.engine = DockerEngine(self.docker_host, self.docker_daemon_id)

    def compose(self, *args, report=True):
        return self.engine.output("compose", "--project-directory", str(self.directory),
                                  "--project-name", self.project, "--file", str(self.file),
                                  *args, report=report)

    def model(self, *, resolve_inputs=False):
        args = () if resolve_inputs else ("--no-env-resolution",)
        model = json.loads(self.compose("config", "--format", "json", *args))
        require(model["name"] == self.project and isinstance(model["services"], dict),
                "Unexpected Compose project model")
        return model

    def inspect(self, kind, *targets):
        if not targets:
            return []
        records = json.loads(self.engine.output(kind, "inspect", *targets))
        require(isinstance(records, list) and len(records) == len(targets),
                f"Incomplete {kind} inspection")
        return records

    def inventory(self, kind):
        flags = ["--all"] if kind == "container" else []
        if kind != "volume":
            flags.append("--no-trunc")
        names = self.engine.output(kind, "ls", *flags, "--quiet").splitlines()
        pattern = RESOURCE_NAME if kind == "volume" else DOCKER_ID
        require(len(set(names)) == len(names) and all(pattern.fullmatch(name) for name in names),
                f"Invalid {kind} inventory")
        records = []
        for index in range(0, len(names), 50):
            records.extend(self.inspect(kind, *names[index:index + 50]))
        key = "Name" if kind == "volume" else "Id"
        require({row[key] for row in records} == set(names), f"{kind} inspection mismatch")
        return records

    def candidate(self, name, labels, separator):
        return (name.startswith(self.project + separator)
                or labels.get(OWNER) == self.project
                or labels.get(COMPOSE + "project") == self.project)

    def partition_containers(self, model, *, teardown=False):
        owned, foreign = {}, []
        for row in self.inventory("container"):
            if self.candidate(row["Name"].lstrip("/"), row["Config"]["Labels"] or {}, "-"):
                service = self.container_service(row)
                require(teardown or service in model["services"],
                        f"Unexpected service {service}. Retire before changing selected services.")
                owned[row["Id"]] = row
            else:
                foreign.append(row)
        return owned, foreign

    def container_service(self, row):
        labels = row["Config"]["Labels"] or {}
        service = labels.get(COMPOSE + "service")
        number = labels.get(COMPOSE + "container-number", "")
        name = row["Name"]
        require(isinstance(service, str) and RESOURCE_NAME.fullmatch(service)
                and re.fullmatch(r"[1-9][0-9]*", number)
                and name == f"/{self.project}-{service}-{number}"
                and labels.get(COMPOSE + "oneoff", "false").lower() == "false"
                and labels.get(COMPOSE + "project") == self.project
                and labels.get(OWNER) == self.project
                and labels.get(COMPOSE + "project.working_dir") == str(self.directory)
                and labels.get(COMPOSE + "project.config_files") == str(self.file),
                f"Unverified demo container: {name}")
        return service

    def status(self):
        model = self.model()
        states = []
        counts = {}
        owned, _ = self.partition_containers(model)
        networks, _ = self.named_resources("network", model, teardown=False)
        volumes, _ = self.named_resources("volume", model, teardown=False)
        completed = completed_jobs(model)
        readiness = []
        for row in owned.values():
            service = row["Config"]["Labels"][COMPOSE + "service"]
            counts[service] = counts.get(service, 0) + 1
            state = row["State"]["Status"]
            health = container_health(row)
            readiness.append(ready(row, service in completed))
            image = row["Image"]
            require(IMAGE_ID.fullmatch(image), f"Invalid image ID for {service}")
            states.append((row["Name"].lstrip("/"), state, health, image))
        if not (states or networks or volumes):
            status = "absent"
        elif all(row[1] in STOPPED for row in states):
            status = "stopped"
        elif counts == expected_counts(model) and all(readiness):
            status = "ready"
        else:
            status = "running but not ready"
        print(f"{self.project}: {status}")
        for name, state, health, image in sorted(states):
            print(f"  {name} state={state} health={health} image={image}")
        print(f"  URL {self.url}")

    def named_resources(self, kind, model, *, teardown):
        declared = {}
        for key, spec in model.get(kind + "s", {}).items():
            name = spec["name"]
            require(RESOURCE_NAME.fullmatch(name) and name not in declared,
                    f"Ambiguous Compose {kind}: {name}")
            declared[name] = (key, spec)
            if not spec.get("external"):
                require((spec.get("labels") or {}).get(OWNER) == self.project,
                        f"Missing demo owner label for {kind} {name}")
                if kind == "volume":
                    require(spec.get("driver", "local") == "local" and not spec.get("driver_opts"),
                            f"Use an external declaration for backed volume {name}")

        owned, all_resources = {}, {}
        for row in self.inventory(kind):
            name = row["Name"]
            labels = row["Labels"] or {}
            key, spec = declared.get(name, (None, {}))
            if spec.get("external"):
                require(labels.get(OWNER) != self.project and labels.get(COMPOSE + "project") != self.project,
                        f"External {kind} has conflicting demo ownership: {name}")
            elif key is not None or self.candidate(name, labels, "_"):
                if key is None and teardown:
                    former_key = labels.get(COMPOSE + kind)
                    if isinstance(former_key, str) and RESOURCE_NAME.fullmatch(former_key):
                        if name == f"{self.project}_{former_key}":
                            key = former_key
                require(key is not None and labels.get(COMPOSE + kind) == key
                        and labels.get(COMPOSE + "project") == self.project
                        and labels.get(OWNER) == self.project
                        and row["Scope"] == "local", f"Unverified demo {kind}: {name}")
                if kind == "volume":
                    require(row["Driver"] == "local" and not row["Options"],
                            f"Unverified backing for demo volume: {name}")
                require(name not in owned, f"Duplicate demo {kind}: {name}")
                owned[name] = row
            all_resources[name] = row
        return owned, all_resources

    def snapshot(self, model, *, teardown=False):
        containers, foreign = self.partition_containers(model, teardown=teardown)
        networks, _ = self.named_resources("network", model, teardown=teardown)
        volumes, all_volumes = self.named_resources("volume", model, teardown=teardown)
        allowed_volumes = set(volumes) | {
            spec["name"] for spec in model.get("volumes", {}).values() if spec.get("external")
        }
        for row in containers.values():
            for mount in row["Mounts"]:
                require(mount["Type"] != "volume" or mount["Name"] in allowed_volumes,
                        f"Untracked volume mounted by {row['Name']}: {mount.get('Name')}")
        self.check_consumers(containers, foreign, networks, volumes, all_volumes)
        return containers, networks, volumes

    def check_consumers(self, containers, foreign, networks, volumes, all_volumes):
        network_ids = {row["Id"] for row in networks.values()}
        for row in networks.values():
            require(set(row.get("Containers") or {}) <= containers.keys(),
                    f"Foreign attachment to demo network: {row['Name']}")
        protected_paths = [self.runtime] + [
            Path(row["Mountpoint"]) for row in volumes.values() if row.get("Mountpoint")
        ]
        container_ids = set(containers)
        container_names = {row["Name"].lstrip("/") for row in containers.values()}
        def uses_demo_container(reference):
            target = reference.partition(":")[0].lstrip("/")
            return target in container_names or any(id_.startswith(target) for id_ in container_ids)

        for name, volume in all_volumes.items():
            device = (volume.get("Options") or {}).get("device", "")
            if name not in volumes and Path(device).is_absolute():
                require(not any(paths_intersect(Path(device), path) for path in protected_paths),
                        f"External volume {name} uses demo storage: {device}")

        for row in foreign:
            name = row["Name"]
            host = row["HostConfig"]
            attached = row["NetworkSettings"]["Networks"] or {}
            require(not (networks.keys() & attached.keys())
                    and not any(net.get("NetworkID") in network_ids for net in attached.values())
                    and host["NetworkMode"] not in networks and host["NetworkMode"] not in network_ids,
                    f"Foreign container {name} uses a demo network")
            references = (host.get("Links") or []) + (host.get("VolumesFrom") or [])
            for mode in (host["NetworkMode"], host.get("PidMode", ""), host.get("IpcMode", "")):
                if mode.startswith("container:"):
                    references.append(mode.removeprefix("container:"))
            require(not any(uses_demo_container(ref) for ref in references),
                    f"Foreign container {name} depends on a demo container")
            for mount in row["Mounts"]:
                if mount["Type"] == "volume":
                    volume = mount["Name"]
                    require(volume not in volumes, f"Foreign container {name} uses demo volume {volume}")
                    require(volume in all_volumes, f"Unverified volume mounted by {name}: {volume}")
                if mount["Type"] == "bind":
                    source = Path(mount["Source"])
                    require(source.is_absolute(), f"Unknown bind source for {name}")
                    require(not any(paths_intersect(source, path) for path in protected_paths),
                            f"Foreign container {name} mounts a demo path: {source}")

    def runtime_identity(self):
        try:
            info = self.runtime.lstat()
        except FileNotFoundError:
            return None
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid(),
                f"Expected an operator-owned directory: {self.runtime}")
        # A bind mount on the same filesystem can escape shutil.rmtree's intended scope.
        with open("/proc/self/mountinfo") as stream:
            for line in stream:
                escaped = line.split()[4]
                mountpoint = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), escaped))
                require(not mountpoint.is_relative_to(self.runtime),
                        f"Refusing to remove host mount: {mountpoint}")
        return info.st_dev, info.st_ino

    def stop(self):
        model = self.model()
        containers, _ = self.partition_containers(model)
        if containers:
            self.compose("stop")
            stopped, _ = self.partition_containers(model)
            require(stopped.keys() == containers.keys()
                    and all(row["State"]["Status"] in STOPPED for row in stopped.values()),
                    "Demo container inventory or state changed during stop")
        print(f"Stopped {self.project}")

    def retire(self):
        self.teardown()

    def purge(self):
        self.teardown(purge=True)

    def declared_tags(self):
        require(isinstance(self.owned_image_tags, dict), "Expected owned_image_tags to be an object")
        tags = {}
        for tag, image_id in self.owned_image_tags.items():
            target = familiar_tag(tag)
            require(IMAGE_TAG.fullmatch(target) and target.rsplit(":", 1)[0] != "sha256"
                    and IMAGE_ID.fullmatch(image_id),
                    f"Invalid owned image tag or ID: {tag}")
            require(target not in tags, f"Duplicate owned image tag: {tag}")
            tags[target] = image_id
        return tags

    def tag_inventory(self, tags):
        if not tags:
            return {}
        lines = self.engine.output("image", "ls", "--all", "--no-trunc", "--format",
                                   "{{.Repository}}:{{.Tag}} {{.ID}}").splitlines()
        found = {}
        for line in lines:
            parts = line.split()
            require(len(parts) == 2 and IMAGE_ID.fullmatch(parts[1]), "Invalid Docker image inventory")
            tag = familiar_tag(parts[0])
            if tag in tags:
                require(tag not in found, f"Ambiguous Docker image tag: {tag}")
                found[tag] = parts[1]
        return found

    def checked_tags(self, tags):
        found = self.tag_inventory(tags)
        for tag, image_id in found.items():
            require(image_id == tags[tag], f"Owned image tag drift: {tag}")
            row, = self.inspect("image", tag)
            require(row["Id"] == image_id and
                    tag in {familiar_tag(alias) for alias in row["RepoTags"] or []},
                    f"Unverified ownership or drift for image tag: {tag}")
        return found

    def check_tag_consumers(self, tags, owned_ids=()):
        if not tags:
            return
        for row in self.inventory("container"):
            if row["Id"] in owned_ids:
                continue
            ref = row["Config"].get("Image", "")
            if ref and "@" not in ref:
                if ":" not in ref.rsplit("/", 1)[-1]:
                    ref += ":latest"
                tag = familiar_tag(ref)
                require(tag not in tags, f"Foreign container {row['Name']} uses owned tag {tag}")

    def teardown(self, *, purge=False):
        model = self.model()
        runtime = self.runtime_identity()
        containers, networks, volumes = self.snapshot(model, teardown=True)
        tags = self.declared_tags() if purge else {}
        initial_tags = self.checked_tags(tags)
        self.check_tag_consumers(initial_tags, containers)
        active = [id_ for id_, row in containers.items() if row["State"]["Status"] not in STOPPED]
        if active:
            # IDs keep teardown independent of omitted services and missing runtime inputs.
            self.engine.output("container", "stop", *active)
        if containers:
            self.engine.output("container", "rm", *containers)

        for kind, records in (("network", networks), ("volume", volumes)):
            runtime_field = "Status" if kind == "network" else "UsageData"
            for name, original in records.items():
                remaining, current_networks, current_volumes = self.snapshot(model, teardown=True)
                require(not remaining, "Demo containers appeared during teardown")
                current = current_networks if kind == "network" else current_volumes
                if kind == "network":
                    # Container removal legitimately changes the endpoints in network inspect.
                    original = {**original, "Containers": {}}
                latest = current.get(name)
                if kind == "network" and latest is not None:
                    latest = {**latest, "Containers": latest.get("Containers") or {}}
                # Removing containers changes IPAM and volume usage counters.
                expected = {key: value for key, value in original.items() if key != runtime_field}
                if latest is not None:
                    latest = {key: value for key, value in latest.items() if key != runtime_field}
                require(latest == expected, f"Demo {kind} changed before removal: {name}")
                target = original["Id"] if kind == "network" else name
                self.engine.output(kind, "rm", target)

        if initial_tags:
            require(not any(self.snapshot(model, teardown=True)), "Demo resources remain after teardown")
        for tag, image_id in initial_tags.items():
            self.check_tag_consumers({tag})
            require(self.checked_tags({tag: image_id}) == {tag: image_id},
                    f"Owned image tag disappeared before removal: {tag}")
            self.engine.output("image", "rm", "--no-prune", tag, report=True)
        require(not self.tag_inventory(tags), "Owned image tags remain after purge")
        require(not any(self.snapshot(model, teardown=True)), "Demo resources remain after teardown")
        require(self.runtime_identity() == runtime, "Demo runtime changed during teardown")
        if runtime is not None:
            shutil.rmtree(self.runtime)
            require(self.runtime_identity() is None, "Demo runtime remains after teardown")
        print(f"{'Purged' if purge else 'Retired'} {self.project}")

    def start(self):
        model = self.model(resolve_inputs=True)
        for name, service in model["services"].items():
            require((service.get("labels") or {}).get(OWNER) == self.project,
                    f"Missing demo owner label for service {name}")
            require(not service.get("container_name"), f"Service {name} overrides its container name")
            require(service.get("build") is None, f"Service {name} defines build")
            require(service.get("image"), f"Service {name} requires an image")
            require(service.get("network_mode") != "host", f"Service {name} uses host networking")
            for port in service.get("ports", []):
                require(loopback(port.get("host_ip")), f"Service {name} publishes a non-loopback port")
            for mount in service.get("volumes", []):
                if mount["type"] == "bind":
                    source = Path(mount["source"])
                    require(source.is_absolute() and source.exists(),
                            f"Service {name} bind input is missing: {source}")
        require(model["services"], "No selected Compose services")
        expected_images = {}
        for name, service in model["services"].items():
            if service.get("pull_policy") == "never":
                ref = service["image"]
                try:
                    image, = self.inspect("image", ref)
                    require(IMAGE_ID.fullmatch(image["Id"]), "Invalid image ID")
                    expected_images[name] = image["Id"]
                except (DemoError, KeyError, TypeError, ValueError) as error:
                    raise DemoError(f"Service {name} cannot verify local image {ref}: {error}") from error
        self.snapshot(model)
        self.compose("up", "--detach", "--no-build", "--wait", "--wait-timeout", "180")
        owned, _, _ = self.snapshot(model)
        require(owned, "Compose started no verified demo containers")
        started = {}
        completed = completed_jobs(model)
        for row in owned.values():
            service = row["Config"]["Labels"][COMPOSE + "service"]
            started[service] = started.get(service, 0) + 1
            require(IMAGE_ID.fullmatch(row["Image"]) and
                    row["Image"] == expected_images.get(service, row["Image"]),
                    f"Service {service} started with an unexpected image ID: {row['Image']}")
            require(ready(row, service in completed), f"Service {service} is not ready")
            for port_map in (row["NetworkSettings"].get("Ports"), row["HostConfig"].get("PortBindings")):
                for bindings in (port_map or {}).values():
                    require(all(loopback(binding["HostIp"]) for binding in bindings or []),
                            f"Service {service} has a non-loopback Engine port binding")
        for name, count in expected_counts(model).items():
            require(started.get(name) == count, f"Compose did not start {count} replica(s) of {name}")
        print(f"Ready {self.project} at {self.url}")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"start", "status", "stop", "retire", "purge"}:
        sys.exit("Usage: demo.sh {start|status|stop|retire|purge}")
    try:
        demo = Demo(Path(__file__).resolve().parent)
        action = sys.argv[1]
        os.chdir(demo.directory)
        if action == "status":
            demo.verify_engine()
            demo.status()
        else:
            fd = os.open(demo.directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                demo.verify_engine()
                getattr(demo, action)()
            finally:
                os.close(fd)
    except (DemoError, OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
        sys.exit(f"demo: {error}")


if __name__ == "__main__":
    main()
