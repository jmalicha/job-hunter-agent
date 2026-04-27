# AI Job Hunter Agent

Searches for entry/associate/mid-level AI and tech jobs daily. Saves tailored matches,
tailored resume bullets, and cover letters to your Obsidian vault.

**Owner:** Joyce Malicha | F1 OPT | Grand Rapids, MI
**Runs:** Daily at 8am via launchd
**Model:** claude-sonnet-4-20250514
**Search:** Tavily (LinkedIn, Indeed, Greenhouse, Lever, company career pages)

---

## Obsidian Output

All files saved to:
`~/Library/Mobile Documents/iCloud~md~obsidian/Documents/agents/Job Hunt/`

| File | Purpose |
|---|---|
| `Daily-Jobs-YYYY-MM-DD.md` | Each day's new job matches |
| `Hot-List.md` | Running top 10 best opportunities |
| `Applied.md` | Jobs applied to, status, follow-up reminders |
| `Companies-to-Watch.md` | Promising companies without open roles yet |
| `Skills-Gap.md` | Skills appearing in postings you don't have yet |
| `Tailored-Applications/` | One note per job with resume bullets + cover letter |

---

## Setup

### Install dependencies

```bash
cd ~/ai-agents/job-hunter-agent
/opt/homebrew/bin/python3 -m pip install -r requirements.txt --break-system-packages
```

### API keys

Keys are loaded from `~/ai-agents/.env`:

```
ANTHROPIC_API_KEY=...
TAVILY_API_KEY=...
```

### Run manually

```bash
python3 ~/ai-agents/job-hunter-agent/job_hunter.py
```

### Install launchd (runs daily at 8am)

```bash
cp ~/ai-agents/job-hunter-agent/com.jobhunteragent.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.jobhunteragent.plist
```

### Unload launchd

```bash
launchctl unload ~/Library/LaunchAgents/com.jobhunteragent.plist
```

---

## Job Search Criteria

Roles searched (entry, associate, mid-level only):
- AI Specialist, AI Integration Engineer, AI Operations
- Prompt Engineer, LLM Engineer, Generative AI Specialist
- AI Product Manager, AI Project Manager, AI Business Analyst
- MLOps Engineer, AI Solutions Engineer, AI Implementation Consultant
- AI Tools Specialist, AI Analyst, AI Research Assistant
- Technical AI Consultant, No-code/Low-code AI Developer
- AI Workflow Automation Specialist

**Never included:** Senior, Lead, Principal, Director, Manager, VP roles.

**Visa sponsorship:** Noted on every listing as information only.
Never used as a filter. All jobs shown regardless of sponsorship status.

---

## Files

```
job-hunter-agent/
  job_hunter.py          # main agent script
  requirements.txt       # Python dependencies
  README.md              # this file
  .env                   # API keys (same as ~/ai-agents/.env)
  com.jobhunteragent.plist  # launchd schedule (8am daily)
  data/
    state.json           # seen job IDs, hot list, skills gap
  logs/
    agent.log            # all run logs
    launchd.log          # launchd stdout/stderr
```
