#!/usr/bin/env python3
"""Task Journal — Persistent workflow execution log.

The Task Journal is a JSON-based log that records every significant event
during a hardware design workflow execution. It serves two purposes:

1. **Progress Tracking & Resume** — Any agent or the user can read the journal
   to understand exactly where the workflow stands, what has been done, and
   resume from the last valid checkpoint after an interruption.

2. **Report Generation** — The final report stage reads the journal to
   produce a comprehensive execution summary.

The journal file (`task_journal.json`) lives in the project directory.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Event Types
# ---------------------------------------------------------------------------

EVENT_TYPES = [
    "task_created",
    "phase_started",
    "phase_ended",
    "agent_delegated",
    "agent_completed",
    "gate_checked",
    "gate_blocked",
    "human_confirmed",
    "review_requested",
    "review_completed",
    "error",
    "retry",
    "escalation",
    "note",
]


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------


@dataclass
class JournalEvent:
    """A single event in the task journal."""
    timestamp: str
    event_type: str
    phase: str
    actor: str  # "supervisor", "spec-agent", "user", "gate_engine", etc.
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "JournalEvent":
        return cls(
            timestamp=d.get("timestamp", ""),
            event_type=d.get("event_type", "note"),
            phase=d.get("phase", ""),
            actor=d.get("actor", "unknown"),
            data=d.get("data", {}),
        )


@dataclass
class PhaseRecord:
    """Record of a single phase execution."""
    phase: str
    started_at: str | None = None
    ended_at: str | None = None
    agent: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
    delegation_receipts: list[dict[str, Any]] = field(default_factory=list)
    gate_status: str = ""  # "", "passed", "waiting_human", "waiting_review", "blocked"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PhaseRecord":
        return cls(
            phase=d.get("phase", ""),
            started_at=d.get("started_at"),
            ended_at=d.get("ended_at"),
            agent=d.get("agent", ""),
            evidence=d.get("evidence", {}),
            delegation_receipts=d.get("delegation_receipts", []),
            gate_status=d.get("gate_status", ""),
        )


# ---------------------------------------------------------------------------
# TaskJournal
# ---------------------------------------------------------------------------


class TaskJournal:
    """Persistent task execution journal.

    Manages reading and writing of `task_journal.json` in a project directory.
    """

    def __init__(self, project_dir: Path, task_id: str | None = None) -> None:
        self.project_dir = Path(project_dir)
        self.journal_path = self.project_dir / "task_journal.json"
        self.task_id: str = task_id or str(uuid.uuid4())[:8]
        self.created_at: str = _now()
        self.current_phase: str = ""
        self.phases: list[PhaseRecord] = []
        self.events: list[JournalEvent] = []
        self.metadata: dict[str, Any] = {}

        # Load existing journal if present
        if self.journal_path.is_file():
            self._load()

    # ==================================================================
    # Phase Lifecycle
    # ==================================================================

    def start_phase(self, phase: str, agent: str = "supervisor") -> None:
        """Record the start of a new phase."""
        # End previous phase if still open
        if self.phases and self.phases[-1].ended_at is None:
            self.end_phase()

        record = PhaseRecord(
            phase=phase,
            started_at=_now(),
            agent=agent,
        )
        self.phases.append(record)
        self.current_phase = phase

        self.log_event("phase_started", phase, agent)
        self._save()

    def end_phase(self, evidence: dict[str, Any] | None = None) -> None:
        """Record the end of the current phase."""
        if not self.phases:
            return
        current = self.phases[-1]
        if current.ended_at is not None:
            return  # Already ended

        current.ended_at = _now()
        if evidence:
            current.evidence.update(evidence)

        self.log_event("phase_ended", current.phase, current.agent, {"evidence": evidence or {}})
        self._save()

    # ==================================================================
    # Delegation Receipts
    # ==================================================================

    def add_delegation_receipt(
        self,
        agent: str,
        phase: str | None = None,
        output_summary: str = "",
        output_hash: str = "",
        host: str = "",
        tool: str = "",
        invocation_id: str = "",
        status: str = "",
        artifact_paths: list[str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Record that a sub-agent was delegated and completed."""
        target_phase = phase or self.current_phase
        receipt = {
            "agent": agent,
            "timestamp": _now(),
            "output_summary": output_summary,
            "output_hash": output_hash,
            "host": host,
            "tool": tool,
            "invocation_id": invocation_id,
            "status": status,
            "artifact_paths": artifact_paths or [],
        }
        if extra:
            receipt.update(extra)

        # Find the phase record and add receipt
        for record in reversed(self.phases):
            if record.phase == target_phase:
                record.delegation_receipts.append(receipt)
                break

        self.log_event("agent_completed", target_phase, agent, receipt)
        self._save()

    def log_delegation_start(self, agent: str, task_summary: str = "") -> None:
        """Record that a sub-agent delegation has been initiated."""
        self.log_event(
            "agent_delegated",
            self.current_phase,
            "supervisor",
            {"agent": agent, "task_summary": task_summary},
        )
        self._save()

    # ==================================================================
    # Evidence & Confirmation
    # ==================================================================

    def set_evidence(self, phase: str, key: str, value: Any) -> None:
        """Set an evidence field on a phase record."""
        for record in reversed(self.phases):
            if record.phase == phase:
                record.evidence[key] = value
                break
        self._save()

    def confirm_human(self, phase: str | None = None, note: str = "") -> None:
        """Record user confirmation for a phase."""
        target = phase or self.current_phase
        self.set_evidence(target, "user_confirmed", True)
        if note:
            self.set_evidence(target, "user_note", note)
        self.log_event("human_confirmed", target, "user", {"note": note})
        self._save()

    def set_review_status(self, phase: str, status: str, reason: str = "") -> None:
        """Record review-agent verdict."""
        self.set_evidence(phase, "review_status", status)
        if reason:
            self.set_evidence(phase, "review_reason", reason)
        self.log_event("review_completed", phase, "review-agent", {"status": status, "reason": reason})
        self._save()

    # ==================================================================
    # Gate Status
    # ==================================================================

    def set_gate_status(self, phase: str, status: str, gate_name: str = "", message: str = "") -> None:
        """Update the gate status for a phase."""
        for record in reversed(self.phases):
            if record.phase == phase:
                record.gate_status = status
                break
        self.log_event("gate_checked", phase, "gate_engine", {"status": status, "gate_name": gate_name, "message": message})
        self._save()

    # ==================================================================
    # Query Methods
    # ==================================================================

    def get_phase_record(self, phase: str) -> dict[str, Any] | None:
        """Get the most recent record for a given phase, as a dict."""
        for record in reversed(self.phases):
            if record.phase == phase:
                return record.to_dict()
        return None

    def get_delegation_receipts(self, phase: str) -> list[dict[str, Any]]:
        """Get all delegation receipts for a phase."""
        for record in reversed(self.phases):
            if record.phase == phase:
                return record.delegation_receipts
        return []

    def get_current_status(self) -> dict[str, Any]:
        """Return a summary of the current journal state."""
        return {
            "task_id": self.task_id,
            "current_phase": self.current_phase,
            "total_phases_completed": sum(1 for p in self.phases if p.ended_at is not None),
            "total_events": len(self.events),
            "phases": [
                {
                    "phase": p.phase,
                    "status": "completed" if p.ended_at else "active",
                    "agent": p.agent,
                    "gate_status": p.gate_status,
                }
                for p in self.phases
            ],
        }

    def can_resume_from(self) -> str | None:
        """Determine the phase to resume from after interruption.

        Returns the last phase that was started but not ended, or None if
        all phases are complete.
        """
        for record in reversed(self.phases):
            if record.ended_at is None:
                return record.phase
        # All complete — check if terminal
        if self.phases:
            last = self.phases[-1]
            if last.phase in ("DELIVERED", "BLOCKED"):
                return None
            return last.phase  # resume from last completed
        return None

    # ==================================================================
    # Event Logging
    # ==================================================================

    def log_event(
        self,
        event_type: str,
        phase: str,
        actor: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        """Append an event to the journal log."""
        event = JournalEvent(
            timestamp=_now(),
            event_type=event_type,
            phase=phase,
            actor=actor,
            data=data or {},
        )
        self.events.append(event)
        # Note: caller is responsible for calling _save() after batch operations

    # ==================================================================
    # Persistence
    # ==================================================================

    def _save(self) -> None:
        """Write journal to disk."""
        self.project_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "task_id": self.task_id,
            "created_at": self.created_at,
            "current_phase": self.current_phase,
            "metadata": self.metadata,
            "phases": [p.to_dict() for p in self.phases],
            "events": [e.to_dict() for e in self.events],
        }
        self.journal_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _load(self) -> None:
        """Load journal from disk."""
        try:
            data = json.loads(self.journal_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return

        self.task_id = data.get("task_id", self.task_id)
        self.created_at = data.get("created_at", self.created_at)
        self.current_phase = data.get("current_phase", "")
        self.metadata = data.get("metadata", {})
        self.phases = [PhaseRecord.from_dict(p) for p in data.get("phases", [])]
        self.events = [JournalEvent.from_dict(e) for e in data.get("events", [])]

    def to_dict(self) -> dict[str, Any]:
        """Full journal as a dict (for embedding in reports)."""
        return {
            "task_id": self.task_id,
            "created_at": self.created_at,
            "current_phase": self.current_phase,
            "metadata": self.metadata,
            "phases": [p.to_dict() for p in self.phases],
            "events": [e.to_dict() for e in self.events],
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    """ISO timestamp in UTC."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
