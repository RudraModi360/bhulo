"""Cron tools for agent."""

from typing import Any
import datetime

from nanobot_core.agent.tools.base import Tool
from nanobot_core.config.loader import get_data_dir
from nanobot_core.cron.service import CronService
from nanobot_core.cron.types import CronSchedule


def _get_cron_service() -> CronService:
    """Get the cron service instance."""
    store_path = get_data_dir() / "cron" / "jobs.json"
    return CronService(store_path)


class CronListTool(Tool):
    """Tool to list scheduled jobs."""
    
    @property
    def name(self) -> str:
        return "list_cron_jobs"
    
    @property
    def description(self) -> str:
        return "List all scheduled cron jobs."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "include_disabled": {
                    "type": "boolean",
                    "description": "Whether to include disabled jobs.",
                    "default": False
                }
            },
            "required": []
        }
    
    async def execute(self, include_disabled: bool = False, **kwargs: Any) -> str:
        service = _get_cron_service()
        jobs = service.list_jobs(include_disabled=include_disabled)
        
        if not jobs:
            return "No scheduled jobs found."
        
        output = ["Scheduled Jobs:"]
        for job in jobs:
            status = "enabled" if job.enabled else "disabled"
            if job.schedule.kind == "every":
                sched = f"every {(job.schedule.every_ms or 0) // 1000}s"
            elif job.schedule.kind == "cron":
                sched = f"cron '{job.schedule.expr}'"
            else:
                sched = f"once at {job.schedule.at_ms}"
                
            output.append(f"- [{job.id}] {job.name} ({status}): {sched}")
            output.append(f"  Message: {job.payload.message}")
            if job.payload.deliver:
                to = "System Notification" if job.payload.to == "notification" else job.payload.to
                output.append(f"  Deliver to: {to}")
        
        return "\n".join(output)


class CronAddTool(Tool):
    """Tool to add a scheduled job."""
    
    @property
    def name(self) -> str:
        return "add_cron_job"
    
    @property
    def description(self) -> str:
        return "Add a new scheduled job."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Name of the job"
                },
                "message": {
                    "type": "string",
                    "description": "Message or instruction for the agent to execute"
                },
                "every_seconds": {
                    "type": "integer",
                    "description": "Run every N seconds"
                },
                "cron_expression": {
                    "type": "string",
                    "description": "Cron expression (e.g. '0 9 * * *')"
                },
                "run_at_iso": {
                    "type": "string",
                    "description": "Run once at specific time (ISO format)"
                },
                "deliver_to_path": {
                    "type": "string",
                    "description": "Local file path to deliver results to"
                },
                "as_notification": {
                    "type": "boolean",
                    "description": "If true, deliver as a Windows toast notification instead of agent turn.",
                    "default": False
                }
            },
            "required": ["name", "message"]
        }
    
    async def execute(
        self,
        name: str,
        message: str,
        every_seconds: int | None = None,
        cron_expression: str | None = None,
        run_at_iso: str | None = None,
        deliver_to_path: str | None = None,
        as_notification: bool = False,
        **kwargs: Any
    ) -> str:
        if not any([every_seconds, cron_expression, run_at_iso]):
            return "Error: Must specify schedule (every_seconds, cron_expression, or run_at_iso)."
        
        if every_seconds:
            schedule = CronSchedule(kind="every", every_ms=every_seconds * 1000)
        elif cron_expression:
            schedule = CronSchedule(kind="cron", expr=cron_expression)
        elif run_at_iso:
            try:
                dt = datetime.datetime.fromisoformat(run_at_iso)
                schedule = CronSchedule(kind="at", at_ms=int(dt.timestamp() * 1000))
            except ValueError:
                return "Error: Invalid ISO format for run_at_iso"
        else:
            return "Error: Invalid schedule"
        
        deliver = bool(deliver_to_path) or as_notification
        to = "notification" if as_notification else deliver_to_path

        service = _get_cron_service()
        job = service.add_job(
            name=name,
            schedule=schedule,
            message=message,
            deliver=deliver,
            to=to
        )
        
        return f"Job '{name}' ({job.id}) added successfully."


class CronRemoveTool(Tool):
    """Tool to remove a scheduled job."""
    
    @property
    def name(self) -> str:
        return "remove_cron_job"
    
    @property
    def description(self) -> str:
        return "Remove a scheduled job by ID."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "string",
                    "description": "ID of the job to remove"
                }
            },
            "required": ["job_id"]
        }
    
    async def execute(self, job_id: str, **kwargs: Any) -> str:
        service = _get_cron_service()
        if service.remove_job(job_id):
            return f"Job {job_id} removed."
        return f"Job {job_id} not found."


class CronEnableTool(Tool):
    """Tool to enable/disable a scheduled job."""
    
    @property
    def name(self) -> str:
        return "enable_cron_job"
    
    @property
    def description(self) -> str:
        return "Enable or disable a scheduled job."
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "job_id": {
                    "type": "string",
                    "description": "ID of the job"
                },
                "enabled": {
                    "type": "boolean",
                    "description": "True to enable, False to disable"
                }
            },
            "required": ["job_id", "enabled"]
        }
    
    async def execute(self, job_id: str, enabled: bool, **kwargs: Any) -> str:
        service = _get_cron_service()
        job = service.enable_job(job_id, enabled=enabled)
        if job:
            status = "enabled" if enabled else "disabled"
            return f"Job '{job.name}' is now {status}."
        return f"Job {job_id} not found."
