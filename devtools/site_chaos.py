"""Standalone owned-process restart exercise, with NEW synthetic site inputs.

Run: python -m devtools.site_chaos NEW_OUTPUT_DIRECTORY
Requires the existing software-test environment. No device or historical DB inputs.
"""

import argparse
import hashlib
import json
import os
import selectors
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

MAX_LINE = 64 * 1024
ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def records_digest(records):
    return digest(
        [[r.origin, r.sequence, hashlib.sha256(r.data).hexdigest()] for r in records]
    )


def emit(value):
    raw = encoded(value)
    require(len(raw) < MAX_LINE, "Child response exceeds development protocol bound")
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


class Child:
    """Only a live Popen created in this invocation can be signalled."""

    def __init__(self, root, name, args, events):
        self.name, self.events, self.buffer = name, events, bytearray()
        self.process = self.selector = None
        self.deadline = float("inf")
        self.stderr = (root / (name + ".stderr.log")).open("xb")
        env = {
            **os.environ,
            "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        }
        try:
            self.process = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.stderr,
                cwd=ROOT,
                env=env,
            )
            os.set_blocking(self.process.stdout.fileno(), False)
            self.selector = selectors.DefaultSelector()
            self.selector.register(self.process.stdout, selectors.EVENT_READ)
        except BaseException:
            if self.process is not None:
                self.process.kill()
                self.process.wait(timeout=5)
                self.process.stdin.close()
                self.process.stdout.close()
            if self.selector is not None:
                self.selector.close()
            self.stderr.close()
            raise
        self.events.append({"child": name, "event": "started"})

    def read(self, timeout=40):
        deadline = min(time.monotonic() + timeout, self.deadline)
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            require(
                left > 0 and self.selector.select(left), f"{self.name} response timeout"
            )
            part = os.read(self.process.stdout.fileno(), MAX_LINE + 1)
            require(part, f"{self.name} closed its response pipe; inspect stderr")
            self.buffer.extend(part)
            require(len(self.buffer) <= MAX_LINE, f"{self.name} response too large")
        line, _, remaining = self.buffer.partition(b"\n")
        self.buffer = bytearray(remaining)
        value = json.loads(line)
        self.events.append({"child": self.name, "reply": value})
        require(value.get("event") != "error", f"{self.name} refused: {value}")
        return value

    def request(self, operation, **kwargs):
        require(time.monotonic() < self.deadline, "Development deadline exhausted")
        raw = encoded({"op": operation, **kwargs})
        require(len(raw) <= 1024, "Development command too large")
        self.process.stdin.write(raw + b"\n")
        self.process.stdin.flush()
        return self.read()

    def stop(self, *, crash=False):
        if self.process.poll() is None:
            if crash:
                self.process.kill()
            else:
                self.process.send_signal(signal.SIGINT)
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.events.append(
            {
                "child": self.name,
                "event": "stopped",
                "returncode": self.process.returncode,
            }
        )
        self.selector.close()
        self.process.stdin.close()
        self.process.stdout.close()
        self.stderr.close()


def load_fixture(root):
    from nestbox.net.substrate import Capabilities

    value = json.loads((root / "fixture.json").read_text())
    options = value["options"]
    options.update(
        definition=(root / "definition.pb").read_bytes(),
        observation_path=root / "observations.sqlite",
        proposal_path=root / "proposals.sqlite",
        capabilities=Capabilities("workstation", True),
    )
    for args in value["acquisitions"]:
        for p in args["packets"]:
            p["path"], p["receipt_path"] = root / p["path"], root / p["receipt_path"]
    return value


def make_fixture(root, client):
    # These are software-test fixtures, not live sensor models or an application
    # setup API. UUID acquisition labels prevent identity reuse between dev runs.
    from nestbox.correspondence import InputRecord

    from observation_ingest.receipts import observation
    from reconcile_plugins.test_runtime import configured

    inputs = root / "synthetic-inputs"
    inputs.mkdir()
    options, placements, first, second = configured(
        inputs, client, two=True, tag=str(uuid.uuid4()) + "-"
    )
    (root / "definition.pb").write_bytes(options.pop("definition"))
    for k in ("capabilities", "observation_path", "proposal_path"):
        options.pop(k)
    acquisitions = [first, second[5]]
    expected, all_records = [], []
    for args in acquisitions:
        rows = json.loads(args["packets"][0]["path"].read_text())["records"]
        for row in rows:
            raw = observation(
                row,
                args["uncertainties"][row["id"]],
                origin=client.origin,
                scope=client.scope,
            )[1]
            all_records.append(InputRecord(client.origin, len(all_records) + 1, raw))
        expected.append(records_digest(all_records))
        for p in args["packets"]:
            p["path"] = str(p["path"].relative_to(root))
            p["receipt_path"] = str(p["receipt_path"].relative_to(root))
    value = {
        "format": "labspace-site-chaos-synthetic-v1",
        "origin": client.origin,
        "scope": client.scope,
        "options": options,
        "acquisitions": acquisitions,
        "placement_ids": [p["id"] for p in placements],
        "expected_observation_digests": expected,
        "meaning": "New synthetic software checks; native clocks only; no physical accuracy claim",
    }
    (root / "fixture.json").write_bytes(encoded(value))
    return value


def app_worker(root, endpoint, fault):
    from nestbox.correspondence import CorrespondenceClient
    from nestbox.net.substrate import NoServer, Timeout, Unreachable
    from nestbox.schema import model_pb2 as pb
    from nestbox_substrate_reference.channels import ReferenceChannels
    from nestbox_substrate_reference.remote import RemoteResearchService

    from observation_ingest import ObservationOutbox
    from reconcile import Journal
    from reconcile_plugins.runtime import SiteRuntime
    from reconcile_plugins.test_declared_sites import reducer
    from reconcile_view.server import Inspection

    fixture = load_fixture(root)
    service = RemoteResearchService(endpoint)
    app = client = None
    setup_next, setup_delay = 0.0, 1.0

    def configure():
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + fixture["origin"])),
            fixture["scope"],
        )
        if fault:
            method = "append_observation" if fault == "observation" else "append_claim"
            original = getattr(client, method)

            def commit_then_exit(record, **kwargs):
                sequence = original(record, **kwargs)
                emit(
                    {
                        "event": "commit-before-ack",
                        "kind": fault,
                        "sequence": sequence,
                        "record_sha256": hashlib.sha256(
                            record.SerializeToString(deterministic=True)
                        ).hexdigest(),
                    }
                )
                os._exit(29)  # Owned development fault before queue acknowledgement.

            setattr(client, method, commit_then_exit)
        return client, SiteRuntime(client, **fixture["options"])

    try:
        emit({"event": "worker-ready", "configured": False})
        for line in sys.stdin.buffer:
            require(len(line) <= 1024, "Development command too large")
            command = json.loads(line)
            operation = command["op"]
            if operation == "admit":
                args = fixture["acquisitions"][command["index"]]
                if app is None:
                    # Explicit retained synthetic writer/domain and ordinary-research
                    # permission came from this invocation's bootstrap setup.
                    with ObservationOutbox(
                        root / "observations.sqlite",
                        origin=fixture["origin"],
                        scope=fixture["scope"],
                    ) as queue:
                        added = queue.ingest_packet(
                            **args["packets"][0], uncertainties=args["uncertainties"]
                        )
                else:
                    added = app.ingest_packet(
                        **args["packets"][0], uncertainties=args["uncertainties"]
                    )
                emit({"event": "admitted", "added": added})
            elif operation == "prepare":
                added = app.prepare(**fixture["acquisitions"][command["index"]])
                emit(
                    {
                        "event": "prepared",
                        "added": added,
                        "catalog": list(app.batch_ids()),
                    }
                )
            elif operation == "step":
                if app is None:
                    reason = "Waiting for authenticated setup retry"
                    if time.monotonic() >= setup_next:
                        try:
                            client, app = configure()
                        except (NoServer, Unreachable, Timeout) as exc:
                            reason = f"{type(exc).__name__}: {exc}"[:512]
                            setup_next = time.monotonic() + setup_delay
                            setup_delay = min(30.0, setup_delay * 2)
                    if app is None:
                        emit(
                            {
                                "event": "step",
                                "status": {
                                    "state": "waiting-setup",
                                    "reason": reason,
                                    "retry_after_seconds": max(
                                        0.0, setup_next - time.monotonic()
                                    ),
                                },
                                "current_estimate": False,
                            }
                        )
                        continue
                status = app.step()
                # Bounded component summary is genuine runtime state, not a fixture.
                emit(
                    {
                        "event": "step",
                        "status": status,
                        "current_estimate": app.current_estimate() is not None,
                    }
                )
            elif operation == "inspect":
                inputs = client.read_inputs()
                selected = (
                    pb.ClaimSelection.FromString(inputs.selection)
                    if inputs.selection
                    else None
                )
                emit(
                    {
                        "event": "snapshot",
                        "domain": client.scope,
                        "input_sha256": inputs.content_sha256,
                        "observation_digest": records_digest(inputs.observations),
                        "claim_digest": records_digest(inputs.claims),
                        "observations": len(inputs.observations),
                        "claims": len(inputs.claims),
                        "claim_sequences": [r.sequence for r in inputs.claims],
                        "claim_hashes": [
                            hashlib.sha256(r.data).hexdigest() for r in inputs.claims
                        ],
                        "selected": list(selected.claims) if selected else [],
                        "selection_sha256": hashlib.sha256(
                            inputs.selection or b""
                        ).hexdigest(),
                        "references": sorted(
                            {
                                pb.Observation.FromString(r.data).reference
                                for r in inputs.observations
                            }
                        ),
                        "catalog": list(app.batch_ids()),
                    }
                )
            elif operation == "beliefs":
                with Journal(root / "beliefs.jsonl") as journal:
                    core = reducer(
                        fixture["options"]["config"],
                        [{"id": p} for p in fixture["placement_ids"]],
                        journal=journal,
                    )
                    app.record_beliefs(app.batch_ids()[0], core)
                states = Inspection(root / "beliefs.jsonl").read()["snapshot"][
                    "entities"
                ]
                emit(
                    {
                        "event": "beliefs",
                        "states": [
                            {"status": e["status"], "waiting_for": e["waiting_for"]}
                            for e in states.values()
                        ],
                    }
                )
            elif operation == "stop":
                emit({"event": "closing"})
                return
            else:
                raise ValueError("Unknown development operation")
    finally:
        if app is not None:
            app.close()


def run(root, *, timeout=180):
    """Always create a NEW output; preserve all logs/data on failure or success."""
    require(os.name == "posix", "This development profile requires POSIX queue locks")
    require(
        type(timeout) is int and 30 <= timeout <= 600, "Timeout must be 30–600 seconds"
    )
    root = root.absolute()
    root.mkdir()  # Refuse any existing directory, including historical run/authority data.
    events, children = [], []
    began = time.monotonic()
    deadline = began + timeout
    result = {
        "format": "labspace-site-chaos-result-v1",
        "status": "running",
        "synthetic": True,
        "estimate_consistency": "unknown",
        "phases": [],
        "started": datetime.now(timezone.utc).isoformat(),
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in (
                "devtools/site_chaos.py",
                "reconcile_plugins/runtime.py",
                "reconcile_plugins/test_runtime.py",
            )
        },
    }

    def started(name, args):
        require(time.monotonic() < deadline, "Development deadline exhausted")
        child = Child(root, name, args, events)
        children.append(child)
        child.deadline = deadline
        return child

    def authority(number, port):
        child = started(
            f"authority-{number}",
            [
                sys.executable,
                "-m",
                "nestbox_substrate_reference.service",
                "--database",
                str(root / "authority.sqlite"),
                "--port",
                str(port),
                "--trusted-lab-assertions",
            ],
        )
        value = child.read(timeout=15)
        endpoint = value["endpoint"]
        require(
            urlparse(endpoint).hostname == "127.0.0.1",
            "Expected owned loopback endpoint",
        )
        return child, endpoint

    def worker(number, endpoint, fault=""):
        child = started(
            f"application-{number}",
            [
                sys.executable,
                "-m",
                "devtools.site_chaos",
                str(root),
                "--worker",
                endpoint,
                "--fault",
                fault,
            ],
        )
        require(child.read()["event"] == "worker-ready", "Application startup failed")
        return child

    def step_until(child, predicate):
        while time.monotonic() < deadline:
            time.sleep(1.05)  # Actual healthy cadence/backoff; no simulated clock.
            value = child.request("step")
            if value["event"] == "step":
                require(
                    value["status"]["state"] != "refused",
                    f"Application refused: {value}",
                )
            if predicate(value):
                return value
        raise TimeoutError("Development run deadline exhausted")

    def settled(child, count):
        return step_until(
            child,
            lambda v: (
                v["event"] == "step"
                and v["status"]["state"] == "available"
                and v["status"]["observations"]["delivered"] == count
                and v["status"]["proposals"]["pending"] == 0
            ),
        )

    def phase(name):
        result["phases"].append(name)
        print(name, flush=True)

    try:
        from nestbox_substrate_reference.remote import RemoteResearchService

        from observation_ingest.test_delivery import setup
        from reconcile_plugins.test_runtime import grant_selection

        server, endpoint = authority(1, 0)
        owner, client = setup(RemoteResearchService(endpoint))
        grant_selection(owner, client)
        fixture = make_fixture(root, client)
        port = urlparse(endpoint).port
        server.stop()
        app = worker(1, endpoint, "observation")
        require(
            app.request("admit", index=0)["added"] == 63,
            "First synthetic admission differs",
        )
        offline = step_until(
            app,
            lambda v: (
                v.get("status", {}).get("state") in {"waiting-inputs", "waiting-setup"}
            ),
        )
        require(
            not offline["current_estimate"],
            "Offline startup exposed a current estimate",
        )
        phase("application starts and queues observations before authority")
        server, restarted_endpoint = authority(2, port)
        require(restarted_endpoint == endpoint, "Owned authority endpoint changed")
        lost_observation = step_until(app, lambda v: v["event"] == "commit-before-ack")
        require(
            lost_observation["sequence"] == 1, "Unexpected first observation sequence"
        )
        require(app.process.wait(timeout=5) == 29, "Expected owned sender fault")
        phase("application exits after observation commit before local acknowledgement")
        app = worker(2, endpoint, "claim")
        settled(app, 63)
        require(
            app.request("prepare", index=0)["added"], "Preparation was not accepted"
        )
        lost_claim = step_until(app, lambda v: v["event"] == "commit-before-ack")
        require(lost_claim["sequence"] == 1, "Unexpected first proposal sequence")
        require(app.process.wait(timeout=5) == 29, "Expected owned proposer fault")
        server.stop(crash=True)
        phase("application exits after claim commit; authority then crashes")
        app = worker(3, endpoint)
        offline = step_until(
            app,
            lambda v: (
                v.get("status", {}).get("state") in {"waiting-inputs", "waiting-setup"}
            ),
        )
        require(not offline["current_estimate"], "Offline recovery exposed an estimate")
        server, same = authority(3, port)
        require(same == endpoint, "Owned authority endpoint changed")
        ready = settled(app, 63)
        require(
            ready["status"]["estimate"]["state"] == "pending",
            "Native-only estimate must remain pending",
        )
        before = app.request("inspect")
        require(
            before["observations"] == 63
            and before["claims"] == 3
            and len(before["selected"]) == 3,
            "Whole first assignment did not recover",
        )
        require(
            before["observation_digest"] == fixture["expected_observation_digests"][0],
            "Original addressed observation bytes differ",
        )
        require(
            before["claim_sequences"] == [1, 2, 3]
            and before["claim_hashes"][0] == lost_claim["record_sha256"],
            "Committed claim identity changed or duplicate appeared",
        )
        beliefs = app.request("beliefs")
        require(
            all(
                e == {"status": "hypothesised", "waiting_for": ["consistency"]}
                for e in beliefs["states"]
            ),
            "Unmapped input must not confirm beliefs",
        )
        phase("complete catalog and original observation/proposal history recover")
        app.stop(crash=True)
        app = worker(4, endpoint)
        settled(app, 63)
        require(
            app.request("inspect") == before,
            "Idle application crash changed retained selection/history",
        )
        phase("idle application crash reconstructs unchanged selection and catalog")
        require(
            app.request("admit", index=1)["added"] == 63,
            "Second synthetic admission differs",
        )
        settled(app, 126)
        require(
            app.request("prepare", index=1)["added"],
            "Second preparation was not accepted",
        )
        settled(app, 126)
        final = app.request("inspect")
        require(
            final["observations"] == 126
            and final["claims"] == 6
            and len(final["selected"]) == 6,
            "Second whole assignment did not arrive",
        )
        require(
            final["observation_digest"] == fixture["expected_observation_digests"][1]
            and final["claim_sequences"] == list(range(1, 7))
            and len(final["references"]) == 2
            and final["domain"] == before["domain"],
            "New reference lost domain/source identity",
        )
        require(
            final["claim_hashes"][:3] == before["claim_hashes"],
            "Retained proposals changed",
        )
        phase("second acquisition/reference joins the same persistent domain")
        server.stop(crash=True)
        offline = step_until(
            app,
            lambda v: (
                v.get("status", {}).get("state") in {"waiting-inputs", "waiting-setup"}
            ),
        )
        require(
            not offline["current_estimate"], "Authority loss exposed a current estimate"
        )
        server, same = authority(4, port)
        require(same == endpoint, "Owned authority endpoint changed")
        settled(app, 126)
        require(
            app.request("inspect") == final,
            "Authority restart changed exact final history/selection",
        )
        phase("authority restart catches up without new claims or selection revision")
        app.request("stop")
        require(app.process.wait(timeout=5) == 0, "Application close failed")
        result.update(
            status="passed",
            first_snapshot=before,
            final_snapshot=final,
            missing_live_bindings=[
                "mapped acquisition time",
                "sensor uncertainty adapter",
                "belief consistency",
            ],
        )
    except BaseException as exc:
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        for child in reversed(children):
            if not child.stderr.closed:
                child.stop()
        result["owned_children_stopped"] = all(
            c.process.poll() is not None for c in children
        )
        result["elapsed_seconds"] = time.monotonic() - began
        result["completed"] = datetime.now(timezone.utc).isoformat()
        (root / "events.json").write_bytes(encoded(events))
        (root / "result.json").write_bytes(encoded(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    parser.add_argument(
        "--fault",
        choices=("", "observation", "claim"),
        default="",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()
    if args.worker:
        try:
            app_worker(args.output, args.worker, args.fault)
        except Exception as exc:
            emit({"event": "error", "error": f"{type(exc).__name__}: {exc}"})
            raise
    else:
        require(not args.fault, "Fault injection is internal to the owned worker")
        result = run(args.output, timeout=args.timeout)
        print(
            json.dumps(
                {"status": result["status"], "result": str(args.output / "result.json")}
            )
        )


if __name__ == "__main__":
    main()
