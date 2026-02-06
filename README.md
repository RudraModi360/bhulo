# nanobot-core

Minimal Python-only AI Agent with Cron support.

## Installation

```bash
cd nanobot-python
pip install -e .
```

## Quick Start

```bash
# 1. Initialize config and workspace
nanobot onboard

# 2. Edit ~/.nanobot/config.json to add your API key
# For OpenRouter:
# "providers": { "openrouter": { "api_key": "sk-or-v1-xxx" } }

# 3. Chat with the agent
nanobot agent -m "Hello!"

# 4. Or interactive mode
nanobot agent
```

## Commands

| Command | Description |
|---------|-------------|
| `nanobot onboard` | Initialize config & workspace |
| `nanobot agent -m "..."` | Chat with the agent |
| `nanobot agent` | Interactive chat mode |
| `nanobot gateway` | Start gateway with cron support |
| `nanobot status` | Show status |
| `nanobot cron list` | List scheduled jobs |
| `nanobot cron add` | Add a scheduled job |
| `nanobot cron remove` | Remove a job |
| `nanobot cron run` | Manually run a job |

## Scheduled Tasks (Cron)

```bash
# Add recurring job (every 2 hours)
nanobot cron add --name "check" --message "Check my inbox" --every 7200

# Add cron job (every day at 9am)
nanobot cron add --name "morning" --message "Good morning!" --cron "0 9 * * *"

# Add one-time job
nanobot cron add --name "reminder" --message "Meeting time!" --at "2025-02-03T15:00:00"

# List jobs
nanobot cron list

# Remove a job
nanobot cron remove <job_id>
```

## Configuration

Edit `~/.nanobot/config.json`:

```json
{
  "providers": {
    "openrouter": {
      "api_key": "sk-or-v1-xxx"
    }
  },
  "agents": {
    "defaults": {
      "model": "anthropic/claude-sonnet-4-20250514"
    }
  },
  "tools": {
    "web": {
      "search": {
        "api_key": "BSA-xxx"  
      }
    }
  }
}
```

## Project Structure

```
nanobot_core/
├── agent/          # Core agent logic
│   ├── loop.py     # Main agent loop
│   ├── context.py  # Prompt builder
│   ├── memory.py   # Persistent memory
│   └── tools/      # Built-in tools
├── providers/      # LLM providers
│   └── litellm_provider.py
├── cron/           # Scheduled tasks
│   ├── service.py  # Cron service
│   └── types.py    # Data structures
├── session/        # Conversation history
├── config/         # Configuration
└── cli.py          # CLI commands
```
