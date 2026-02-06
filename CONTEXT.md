# Nanobot-Python Context

This document outlines the architecture, capabilities, and usage of the `nanobot-python` agent system.

## 🏗 Architecture

`nanobot-python` is a lightweight, strictly typed Python implementation of the Nanobot agent. It is designed to be a personal AI assistant that can run locally or via API providers.

**Core Components:**
- **Agent Loop** (`nanobot_core/agent/loop.py`): The main processing engine that handles memory, context, and tool execution.
- **Tools** (`nanobot_core/agent/tools/`): Capabilities available to the agent (Filesystem, Web, Cron).
- **Cron Service** (`nanobot_core/cron/`): precise scheduling system for recurring tasks.
- **CLI** (`nanobot_core/cli.py`): The command-line interface for interacting with the system.

## 🛠 Capabilities

The agent has access to the following toolsets:

### 1. Cron (Scheduling)
**New!** The agent can manage its own schedule.
- `list_cron_jobs`: See what is scheduled.
- `add_cron_job`: Schedule a new task (Interval, Cron Expression, or One-time).
- `remove_cron_job`: Cancel a task.
- `enable_cron_job`: Pause/Resume a task.

### 2. Filesystem
- Read/Write/Edit files.
- List directories.

### 3. Web
- `web_search`: Search the internet (requires Brave API key).
- `web_fetch`: Read content from URLs.

## 💻 Usage

### Command Line Interface

The system exposes the `nanobot` command.

**1. Interactive Chat**
Run a single session with the agent.
```powershell
nanobot agent -m "Hello"
# OR
nanobot agent (interactive mode)
```

**2. Gateway (Background Process)**
Runs the agent in a loop to handle **Cron Jobs** and incoming messages.
```powershell
nanobot gateway -v
```
> **Important:** The gateway must be running for scheduled tasks to execute!

**3. Cron Management**
Manage jobs directly from the CLI.
```powershell
nanobot cron list
nanobot cron add -n "my-job" -m "Do something" --every 60
```

## ⚙️ Configuration

Start with `nanobot onboard` to initialize defaults.

**Config File:** `~/.nanobot/config.json`

**Example Config (Ollama Default):**
```json
{
  "providers": {
    "ollama": {
      "api_key": "ollama",
      "api_base": "http://localhost:11434"
    }
  },
  "agents": {
    "defaults": {
      "model": "gpt-soss-20b"
    }
  }
}
```

## 🚀 Current Status

- **Default Model:** `gpt-soss-20b` (via Ollama)
- **Cron System:** Active & Verified.
- **Python Package:** Installed in editable mode (`pip install -e .`).
