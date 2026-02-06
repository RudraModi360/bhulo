"""Cron types and data structures."""

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class CronSchedule:
    """Schedule definition for a cron job."""
    
    kind: Literal["at", "every", "cron"]
    at_ms: int | None = None        # For one-time jobs (timestamp in ms)
    every_ms: int | None = None     # For interval jobs (interval in ms)
    expr: str | None = None         # For cron expression jobs
    tz: str | None = None           # Timezone (optional)


@dataclass
class CronPayload:
    """Payload for a cron job."""
    
    kind: str = "agent_turn"
    message: str = ""               # Message to send to agent
    deliver: bool = False           # Whether to deliver response to user
    channel: str | None = None      # Channel for delivery
    to: str | None = None           # Recipient for delivery


@dataclass
class CronJobState:
    """Runtime state of a cron job."""
    
    next_run_at_ms: int | None = None
    last_run_at_ms: int | None = None
    last_status: str | None = None
    last_error: str | None = None


@dataclass
class CronJob:
    """A scheduled job."""
    
    id: str
    name: str
    enabled: bool
    schedule: CronSchedule
    payload: CronPayload
    state: CronJobState = field(default_factory=CronJobState)
    created_at_ms: int = 0
    updated_at_ms: int = 0
    delete_after_run: bool = False


@dataclass
class CronStore:
    """Storage container for all jobs."""
    
    version: int = 1
    jobs: list[CronJob] = field(default_factory=list)
