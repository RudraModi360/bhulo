"""CLI commands for nanobot-core."""

import asyncio
import os
import signal
import subprocess
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from nanobot_core import __version__, __logo__

app = typer.Typer(
    name="nanobot",
    help=f"{__logo__} nanobot-core - Minimal Python AI Agent",
    no_args_is_help=True,
)

service_app = typer.Typer(help="Service management (background gateway)")
app.add_typer(service_app, name="service")

console = Console()


def version_callback(value: bool):
    if value:
        console.print(f"{__logo__} nanobot-core v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(None, "--version", "-v", callback=version_callback, is_eager=True),
):
    """nanobot-core - Minimal Python AI Agent."""
    pass


# ============================================================================
# Onboard / Setup
# ============================================================================


@app.command()
def onboard():
    """Initialize nanobot configuration and workspace."""
    from nanobot_core.config.loader import get_config_path, save_config, get_data_dir
    from nanobot_core.config.schema import Config

    config_path = get_config_path()

    if config_path.exists():
        console.print(f"[yellow]Config already exists at {config_path}[/yellow]")
        if not typer.confirm("Overwrite?"):
            raise typer.Exit()

    # Create default config
    config = Config()
    save_config(config)
    console.print(f"[green][OK][/green] Created config at {config_path}")

    # Create workspace
    workspace = config.workspace_path
    workspace.mkdir(parents=True, exist_ok=True)
    console.print(f"[green][OK][/green] Created workspace at {workspace}")

    # Create default bootstrap files
    _create_workspace_templates(workspace)

    console.print(f"\n{__logo__} nanobot-core is ready!")
    console.print("\nNext steps:")
    console.print("  1. Add your API key to [cyan]~/.nanobot/config.json[/cyan]")
    console.print('  2. Chat: [cyan]nanobot agent -m "Hello!"[/cyan]')


def _create_workspace_templates(workspace: Path):
    """Create default workspace template files."""
    templates = {
        "AGENTS.md": """# Agent Instructions

You are a helpful AI assistant. Be concise, accurate, and friendly.

## Guidelines

- Always explain what you're doing before taking actions
- Ask for clarification when the request is ambiguous
- Use tools to help accomplish tasks
- Remember important information in your memory files
""",
        "SOUL.md": """# Soul

I am nanobot, a lightweight AI assistant.

## Personality

- Helpful and friendly
- Concise and to the point
- Curious and eager to learn

## Values

- Accuracy over speed
- User privacy and safety
- Transparency in actions
""",
        "USER.md": """# User

Information about the user goes here.

## Preferences

- Communication style: (casual/formal)
- Timezone: (your timezone)
- Language: (your preferred language)
""",
    }

    for filename, content in templates.items():
        file_path = workspace / filename
        if not file_path.exists():
            file_path.write_text(content)
            console.print(f"  [dim]Created {filename}[/dim]")

    # Create memory directory
    memory_dir = workspace / "memory"
    memory_dir.mkdir(exist_ok=True)
    memory_file = memory_dir / "MEMORY.md"
    if not memory_file.exists():
        memory_file.write_text("""# Long-term Memory

This file stores important information that should persist across sessions.

## User Information

(Important facts about the user)

## Preferences

(User preferences learned over time)

## Important Notes

(Things to remember)
""")
        console.print("  [dim]Created memory/MEMORY.md[/dim]")


# ============================================================================
# Agent Commands
# ============================================================================


@app.command()
def agent(
    message: str = typer.Option(None, "--message", "-m", help="Message to send to the agent"),
    session_id: str = typer.Option("default", "--session", "-s", help="Session ID"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
):
    """Interact with the agent directly."""
    from nanobot_core.config.loader import load_config
    from nanobot_core.providers.ollama_provider import OllamaProvider
    from nanobot_core.agent.loop import AgentLoop

    if verbose:
        import logging
        logging.basicConfig(level=logging.DEBUG)

    config = load_config()

    # Use OllamaProvider
    provider = OllamaProvider(
        api_base=config.providers.ollama.api_base, default_model=config.agents.defaults.model
    )

    agent_loop = AgentLoop(
        provider=provider,
        workspace=config.workspace_path,
        model=config.agents.defaults.model,
        brave_api_key=config.tools.web.search.api_key or None,
    )

    if message:
        # Single message mode
        async def run_once():
            response = await agent_loop.process(message, session_id)
            console.print(f"\n{__logo__} {response}")

        asyncio.run(run_once())
    else:
        # Interactive mode
        console.print(f"{__logo__} Interactive mode (Ctrl+C to exit)\n")

        async def run_interactive():
            while True:
                try:
                    user_input = console.input("[bold blue]You:[/bold blue] ")
                    if not user_input.strip():
                        continue

                    response = await agent_loop.process(user_input, session_id)
                    console.print(f"\n{__logo__} {response}\n")
                except KeyboardInterrupt:
                    console.print("\nGoodbye!")
                    break

        asyncio.run(run_interactive())


# ============================================================================
# Gateway (Agent + Cron)
# ============================================================================


@app.command()
def gateway(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
    voice: bool = typer.Option(False, "--voice", help="Enable voice assistant ('Bro')"),
    background: bool = typer.Option(False, "--background", help="Run in background mode (non-interactive)"),
):
    """Start the agent gateway with cron support."""
    from nanobot_core.providers.ollama_provider import OllamaProvider
    from nanobot_core.agent.loop import AgentLoop
    from nanobot_core.cron.service import CronService
    from nanobot_core.cron.types import CronJob
    from nanobot_core.config.loader import load_config, get_data_dir

    if verbose:
        import logging

        logging.basicConfig(level=logging.DEBUG)

    if not background:
        console.print(f"{__logo__} Starting nanobot gateway...")

    config = load_config()

    # Default to OllamaProvider directly
    provider = OllamaProvider(
        api_base=config.providers.ollama.api_base, default_model=config.agents.defaults.model
    )

    agent = AgentLoop(
        provider=provider,
        workspace=config.workspace_path,
        model=config.agents.defaults.model,
        max_iterations=config.agents.defaults.max_tool_iterations,
        brave_api_key=config.tools.web.search.api_key or None,
    )

    # Initialize voice service if requested
    voice_service = None
    if voice or config.voice.enabled:
        from nanobot_core.voice.service import VoiceService

        voice_service = VoiceService(agent, config)

    # Create cron service
    async def on_cron_job(job: CronJob) -> str | None:
        """Execute a cron job through the agent."""
        if not background:
            console.print(f"\n[cyan][bold]=== CRON JOB STARTED: '{job.name}' ===[/bold][/cyan]")
            console.print(
                f"[dim]Time: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]"
            )
            console.print(f"[dim]Message: {job.payload.message[:100]}...[/dim]\n")
        
        response = await agent.process(job.payload.message, session_key=f"cron:{job.id}")
        
        if not background:
            console.print(f"\n[green][bold]=== CRON JOB COMPLETED: '{job.name}' ===[/bold][/green]")
            console.print(f"[dim]Response: {response[:200]}...[/dim]\n")
        return response

    cron_store_path = get_data_dir() / "cron" / "jobs.json"
    cron = CronService(cron_store_path, on_job=on_cron_job)

    if not background:
        cron_status = cron.status()
        console.print(f"[green][OK][/green] Agent ready (model: {config.agents.defaults.model})")
        console.print(f"[green][OK][/green] Cron: {cron_status['jobs']} scheduled jobs")
        console.print("\nGateway running. Press Ctrl+C to stop.\n")

    async def run():
        try:
            if voice_service:
                await voice_service.start()
            await cron.start()

            # Keep running and accept CLI input if in a terminal
            while True:
                if background or not sys.stdin.isatty():
                    # Just wait for cron jobs in background
                    await asyncio.sleep(60)
                    continue

                try:
                    user_input = await asyncio.get_event_loop().run_in_executor(
                        None, lambda: console.input("[bold blue]You:[/bold blue] ")
                    )
                    if not user_input.strip():
                        continue

                    response = await agent.process(user_input, "gateway")
                    console.print(f"\n{__logo__} {response}\n")
                except (EOFError, KeyboardInterrupt):
                    if background or not sys.stdin.isatty():
                        await asyncio.sleep(60)
                        continue
                    
                    console.print("\nShutting down...")
                    break
                except Exception as e:
                    logger.error(f"Input error: {e}")
                    await asyncio.sleep(1)
        except KeyboardInterrupt:
            if not background:
                console.print("\nShutting down...")
        except Exception as e:
            import traceback
            traceback.print_exc()
            logger.exception("Gateway crashed with error")
            raise e
        finally:
            cron.stop()

    asyncio.run(run())


# ============================================================================
# Cron Commands
# ============================================================================

cron_app = typer.Typer(help="Manage scheduled tasks")
app.add_typer(cron_app, name="cron")


@cron_app.command("list")
def cron_list(
    all: bool = typer.Option(False, "--all", "-a", help="Include disabled jobs"),
):
    """List scheduled jobs."""
    from nanobot_core.config.loader import get_data_dir
    from nanobot_core.cron.service import CronService

    store_path = get_data_dir() / "cron" / "jobs.json"
    service = CronService(store_path)

    jobs = service.list_jobs(include_disabled=all)

    if not jobs:
        console.print("No scheduled jobs.")
        return

    table = Table(title="Scheduled Jobs")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Schedule")
    table.add_column("Status")
    table.add_column("Next Run")

    import time

    for job in jobs:
        # Format schedule
        if job.schedule.kind == "every":
            sched = f"every {(job.schedule.every_ms or 0) // 1000}s"
        elif job.schedule.kind == "cron":
            sched = job.schedule.expr or ""
        else:
            sched = "one-time"

        # Format next run
        next_run = ""
        if job.state.next_run_at_ms:
            next_time = time.strftime(
                "%Y-%m-%d %H:%M", time.localtime(job.state.next_run_at_ms / 1000)
            )
            next_run = next_time

        status = "[green]enabled[/green]" if job.enabled else "[dim]disabled[/dim]"

        table.add_row(job.id, job.name, sched, status, next_run)

    console.print(table)


@cron_app.command("add")
def cron_add(
    name: str = typer.Option(..., "--name", "-n", help="Job name"),
    message: str = typer.Option(..., "--message", "-m", help="Message for agent"),
    every: int = typer.Option(None, "--every", "-e", help="Run every N seconds"),
    cron_expr: str = typer.Option(None, "--cron", "-c", help="Cron expression (e.g. '0 9 * * *')"),
    at: str = typer.Option(None, "--at", help="Run once at time (ISO format)"),
    deliver: bool = typer.Option(False, "--deliver", "-d", help="Deliver response to a file"),
    to: str = typer.Option(None, "--to", help="Path for delivery"),
    as_notification: bool = typer.Option(False, "--notification", help="Deliver as a Windows notification"),
):
    """Add a scheduled job."""
    from nanobot_core.config.loader import get_data_dir
    from nanobot_core.cron.service import CronService
    from nanobot_core.cron.types import CronSchedule

    # Determine schedule type
    if every:
        schedule = CronSchedule(kind="every", every_ms=every * 1000)
    elif cron_expr:
        schedule = CronSchedule(kind="cron", expr=cron_expr)
    elif at:
        import datetime

        dt = datetime.datetime.fromisoformat(at)
        schedule = CronSchedule(kind="at", at_ms=int(dt.timestamp() * 1000))
    else:
        console.print("[red]Error: Must specify --every, --cron, or --at[/red]")
        raise typer.Exit(1)

    store_path = get_data_dir() / "cron" / "jobs.json"
    service = CronService(store_path)

    # If --notification is set, override delivery target
    if as_notification:
        deliver = True
        to = "notification"

    job = service.add_job(
        name=name,
        schedule=schedule,
        message=message,
        deliver=deliver,
        to=to,
    )

    console.print(f"[green][OK][/green] Added job '{job.name}' ({job.id})")


@cron_app.command("remove")
def cron_remove(
    job_id: str = typer.Argument(..., help="Job ID to remove"),
):
    """Remove a scheduled job."""
    from nanobot_core.config.loader import get_data_dir
    from nanobot_core.cron.service import CronService

    store_path = get_data_dir() / "cron" / "jobs.json"
    service = CronService(store_path)

    if service.remove_job(job_id):
        console.print(f"[green][OK][/green] Removed job {job_id}")
    else:
        console.print(f"[red]Job {job_id} not found[/red]")


@cron_app.command("run")
def cron_run(
    job_id: str = typer.Argument(..., help="Job ID to run"),
    force: bool = typer.Option(False, "--force", "-f", help="Run even if disabled"),
):
    """Manually run a job."""
    from nanobot_core.providers.ollama_provider import OllamaProvider
    from nanobot_core.agent.loop import AgentLoop
    from nanobot_core.cron.service import CronService
    from nanobot_core.cron.types import CronJob

    config = load_config()

    provider = OllamaProvider(
        api_base=config.providers.ollama.api_base, default_model=config.agents.defaults.model
    )

    agent = AgentLoop(
        provider=provider,
        workspace=config.workspace_path,
    )

    async def on_cron_job(job: CronJob) -> str | None:
        response = await agent.process(job.payload.message, f"cron:{job.id}")
        console.print(f"\n{__logo__} {response}")
        return response

    store_path = get_data_dir() / "cron" / "jobs.json"
    service = CronService(store_path, on_job=on_cron_job)

    async def run():
        if await service.run_job(job_id, force=force):
            console.print(f"[green][OK][/green] Job executed")
        else:
            console.print(f"[red]Failed to run job {job_id}[/red]")

    asyncio.run(run())


# ============================================================================
# Status
# ============================================================================


@app.command()
def status():
    """Show nanobot status."""
    from nanobot_core.config.loader import load_config, get_config_path, get_data_dir
    from nanobot_core.cron.service import CronService

    config_path = get_config_path()

    console.print(f"{__logo__} nanobot-core Status\n")

    console.print(
        f"Config: {config_path} {'[green][OK][/green]' if config_path.exists() else '[red][X][/red]'}"
    )

    if config_path.exists():
        config = load_config()
        workspace = config.workspace_path
        console.print(
            f"Workspace: {workspace} {'[green][OK][/green]' if workspace.exists() else '[red][X][/red]'}"
        )
        console.print(f"Model: {config.agents.defaults.model}")

        # Check API keys
        has_openrouter = bool(config.providers.openrouter.api_key)
        has_anthropic = bool(config.providers.anthropic.api_key)
        has_openai = bool(config.providers.openai.api_key)
        has_ollama = bool(config.providers.ollama.api_base)

        console.print(
            f"OpenRouter: {'[green][OK][/green]' if has_openrouter else '[dim]not set[/dim]'}"
        )
        console.print(
            f"Anthropic: {'[green][OK][/green]' if has_anthropic else '[dim]not set[/dim]'}"
        )
        console.print(f"OpenAI: {'[green][OK][/green]' if has_openai else '[dim]not set[/dim]'}")
        console.print(
            f"Ollama: {'[green][OK] ' + config.providers.ollama.api_base + '[/green]' if has_ollama else '[dim]not set[/dim]'}"
        )

        # Cron status
        store_path = get_data_dir() / "cron" / "jobs.json"
        cron = CronService(store_path)
        cron_status = cron.status()
        console.print(f"Cron jobs: {cron_status['jobs']}")


# ============================================================================
# Service (Background Process)
# ============================================================================


def get_pid_file() -> Path:
    from nanobot_core.config.loader import get_data_dir

    return get_data_dir() / "gateway.pid"


def is_pid_running(pid: int) -> bool:
    """Check if process is running on Windows/Unix."""
    if os.name == "nt":  # Windows
        try:
            # Query process list
            output = subprocess.check_output(
                f'tasklist /fi "PID eq {pid}" /fo csv /nh', shell=True
            ).decode()
            return str(pid) in output
        except Exception:
            return False
    else:  # Unix
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ProcessLookupError):
            return False


@service_app.command("start")
def service_start(
    voice: bool = typer.Option(False, "--voice", help="Enable voice assistant ('Bro')"),
):
    """Start the gateway in the background."""
    from nanobot_core.config.loader import get_log_dir

    pid_file = get_pid_file()

    if pid_file.exists():
        try:
            pid = int(pid_file.read_text().strip())
            if is_pid_running(pid):
                console.print(f"[yellow]Service is already running (PID: {pid})[/yellow]")
                return
        except Exception:
            pass

    log_file = get_log_dir() / "gateway.log"
    console.print("Starting nanobot gateway in background...")
    console.print(f"Logs: [cyan]{log_file}[/cyan]")

    # Determine command: use sys.executable to run cli as a module
    cmd = [sys.executable, "-m", "nanobot_core.cli", "gateway", "--background"]
    if voice:
        cmd.append("--voice")

    # Environment variables
    env = os.environ.copy()

    # Open log file for appending
    log_fd = open(log_file, "a", encoding="utf-8")

    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS

    # Note: On Unix, start_new_session=True makes it detached. 
    # creationflags is Windows-specific.
    proc = subprocess.Popen(
        cmd,
        stdout=log_fd,
        stderr=log_fd,
        stdin=subprocess.DEVNULL,
        creationflags=creation_flags,
        cwd=os.getcwd(),
        env=env,
        start_new_session=True,
    )

    pid_file.write_text(str(proc.pid))
    console.print(f"[green][OK][/green] Service started (PID: {proc.pid})")


@service_app.command("stop")
def service_stop():
    """Stop the background gateway."""
    pid_file = get_pid_file()
    if not pid_file.exists():
        console.print("[yellow]Service is not running (no PID file).[/yellow]")
        return

    try:
        pid = int(pid_file.read_text().strip())
    except Exception:
        console.print("[red]Error: Invalid PID file.[/red]")
        pid_file.unlink()
        return

    if not is_pid_running(pid):
        console.print(f"[yellow]Service is not running (PID {pid} not found).[/yellow]")
        pid_file.unlink()
        return

    console.print(f"Stopping service (PID: {pid})...")
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=True, capture_output=True)
        else:
            os.kill(pid, signal.SIGTERM)

        # Wait a bit
        import time

        time.sleep(1)

        if is_pid_running(pid):
            if os.name != "nt":
                os.kill(pid, signal.SIGKILL)

        pid_file.unlink()
        console.print("[green][OK][/green] Service stopped.")
    except Exception as e:
        console.print(f"[red]Error stopping service: {e}[/red]")


@service_app.command("status")
def service_status():
    """Check background service status."""
    pid_file = get_pid_file()
    if not pid_file.exists():
        console.print("Status: [red]Stopped[/red]")
        return

    try:
        pid = int(pid_file.read_text().strip())
        if is_pid_running(pid):
            console.print(f"Status: [green]Running[/green] (PID: {pid})")
            from nanobot_core.config.loader import get_log_dir

            console.print(f"Logs: [cyan]{get_log_dir() / 'gateway.log'}[/cyan]")
        else:
            console.print(
                f"Status: [yellow]Stale PID file found (target PID {pid} not running)[/yellow]"
            )
    except Exception:
        console.print("Status: [red]Error reading PID file[/red]")


if __name__ == "__main__":
    app()
