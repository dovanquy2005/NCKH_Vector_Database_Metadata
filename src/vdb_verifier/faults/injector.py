"""Fault Injector for Recovery Levels R1-R3 (Scenarios S8, S9, S10).

- R1: Graceful stop/start at write-ack boundary (docker stop/start)
- R2: Abrupt crash (docker kill -s SIGKILL + start)
- R3: Network partition (docker network disconnect/connect) & Toxiproxy timeout/latency
Records deterministic schedule into seed_scheduler_fault_schedule.json (Section 9.3).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from vdb_verifier.core.clock import now_monotonic_ns
from vdb_verifier.core.models import RecoveryLevel


@dataclass(slots=True)
class FaultEvent:
    fault_context_id: str
    recovery_level: RecoveryLevel
    action: str
    target: str
    invoke_ts: int
    response_ts: int
    success: bool
    details: dict[str, Any] = field(default_factory=dict)


class FaultInjector:
    """Controls Docker containers and Toxiproxy to inject R1-R3 faults."""

    def __init__(
        self,
        toxiproxy_url: str = "http://127.0.0.1:8474",
        network_name: str = "vdb_verifier_net",
        dry_run: bool = False,
    ) -> None:
        self.toxiproxy_url = toxiproxy_url.rstrip("/")
        self.network_name = network_name
        self.dry_run = dry_run
        self.events: list[FaultEvent] = []
        self._seq = 0

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}-{self._seq:04d}"

    def _run_docker(self, args: list[str]) -> tuple[bool, str]:
        if self.dry_run:
            return True, f"dry_run: docker {' '.join(args)}"
        proc = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)
        return proc.returncode == 0, (proc.stdout + proc.stderr).strip()

    def graceful_restart(self, container: str) -> FaultEvent:
        """R1: Orderly stop followed by start."""
        fid = self._next_id("R1-RESTART")
        t0 = now_monotonic_ns()
        ok1, out1 = self._run_docker(["stop", container])
        ok2, out2 = self._run_docker(["start", container]) if ok1 else (False, "skipped start")
        t1 = now_monotonic_ns()
        ev = FaultEvent(
            fault_context_id=fid,
            recovery_level=RecoveryLevel.R1,
            action="graceful_restart",
            target=container,
            invoke_ts=t0,
            response_ts=t1,
            success=(ok1 and ok2),
            details={"stop_out": out1, "start_out": out2},
        )
        self.events.append(ev)
        return ev

    def abrupt_crash(self, container: str) -> FaultEvent:
        """R2: Immediate SIGKILL followed by start."""
        fid = self._next_id("R2-SIGKILL")
        t0 = now_monotonic_ns()
        ok1, out1 = self._run_docker(["kill", "-s", "SIGKILL", container])
        ok2, out2 = self._run_docker(["start", container]) if ok1 else (False, "skipped start")
        t1 = now_monotonic_ns()
        ev = FaultEvent(
            fault_context_id=fid,
            recovery_level=RecoveryLevel.R2,
            action="abrupt_crash_sigkill",
            target=container,
            invoke_ts=t0,
            response_ts=t1,
            success=(ok1 and ok2),
            details={"kill_out": out1, "start_out": out2},
        )
        self.events.append(ev)
        return ev

    def partition_container(self, container: str) -> FaultEvent:
        """R3: Disconnect container from Docker network to simulate network partition."""
        fid = self._next_id("R3-PART")
        t0 = now_monotonic_ns()
        ok, out = self._run_docker(["network", "disconnect", self.network_name, container])
        t1 = now_monotonic_ns()
        ev = FaultEvent(
            fault_context_id=fid,
            recovery_level=RecoveryLevel.R3,
            action="network_disconnect",
            target=container,
            invoke_ts=t0,
            response_ts=t1,
            success=ok,
            details={"network": self.network_name, "output": out},
        )
        self.events.append(ev)
        return ev

    def heal_partition(self, container: str) -> FaultEvent:
        """R3: Reconnect container to Docker network."""
        fid = self._next_id("R3-HEAL")
        t0 = now_monotonic_ns()
        ok, out = self._run_docker(["network", "connect", self.network_name, container])
        t1 = now_monotonic_ns()
        ev = FaultEvent(
            fault_context_id=fid,
            recovery_level=RecoveryLevel.R3,
            action="network_connect",
            target=container,
            invoke_ts=t0,
            response_ts=t1,
            success=ok,
            details={"network": self.network_name, "output": out},
        )
        self.events.append(ev)
        return ev

    def inject_toxiproxy_timeout(self, proxy_name: str, timeout_ms: int = 5000) -> FaultEvent:
        """S8/R3: Add Toxiproxy timeout toxic to trigger client-side INDETERMINATE."""
        fid = self._next_id("R3-TIMEOUT")
        t0 = now_monotonic_ns()
        ok = True
        details: dict[str, Any] = {"proxy": proxy_name, "timeout_ms": timeout_ms}
        if not self.dry_run:
            import httpx

            try:
                resp = httpx.post(
                    f"{self.toxiproxy_url}/proxies/{proxy_name}/toxics",
                    json={
                        "name": f"timeout_{fid}",
                        "type": "timeout",
                        "stream": "downstream",
                        "attributes": {"timeout": timeout_ms},
                    },
                    timeout=5.0,
                )
                ok = resp.status_code < 300
                details["status_code"] = resp.status_code
            except Exception as exc:  # noqa: BLE001
                ok = False
                details["error"] = str(exc)
        t1 = now_monotonic_ns()
        ev = FaultEvent(
            fault_context_id=fid,
            recovery_level=RecoveryLevel.R3,
            action="toxiproxy_timeout",
            target=proxy_name,
            invoke_ts=t0,
            response_ts=t1,
            success=ok,
            details=details,
        )
        self.events.append(ev)
        return ev

    def save_schedule(self, output_path: str | Path, workload_seed: int) -> Path:
        """Persist seed_scheduler_fault_schedule.json artifact (Section 9.3)."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "workload_seed": workload_seed,
            "network_name": self.network_name,
            "dry_run": self.dry_run,
            "events": [asdict(e) for e in self.events],
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path
