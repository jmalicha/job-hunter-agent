#!/usr/bin/env python3
"""
AI Job Hunter Agent
Joyce Malicha | F1 OPT | Grand Rapids, MI
Searches for entry/associate/mid-level AI and tech jobs daily.
Saves tailored matches and application materials to Obsidian vault.
Runs daily at 8am via launchd.
"""

import os
import sys
import json
import hashlib
import logging
import datetime
import re
import textwrap
from pathlib import Path

from dotenv import load_dotenv
import anthropic
from tavily import TavilyClient

try:
    from pypdf import PdfReader
except ImportError:
    try:
        from PyPDF2 import PdfReader
    except ImportError:
        PdfReader = None

# ---------------------------------------------------------------------------
# Paths & bootstrap
# ---------------------------------------------------------------------------

AGENT_DIR = Path(__file__).parent
load_dotenv(AGENT_DIR / ".env")
load_dotenv(Path("~/ai-agents/.env").expanduser())

TODAY      = datetime.date.today()
TODAY_STR  = TODAY.isoformat()
IS_SUNDAY  = TODAY.weekday() == 6

RESUME_PATH = Path("~/Downloads/Joyce Malicha_GenAI.pdf").expanduser()

DATA_DIR = AGENT_DIR / "data"
LOG_DIR  = AGENT_DIR / "logs"
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

OBSIDIAN_BASE   = Path(
    "/Users/jmalicha/Library/Mobile Documents/iCloud~md~obsidian"
    "/Documents/agents/Job Hunt"
)
TAILORED_DIR    = OBSIDIAN_BASE / "Tailored-Applications"
OBSIDIAN_BASE.mkdir(parents=True, exist_ok=True)
TAILORED_DIR.mkdir(parents=True, exist_ok=True)

STATE_FILE = DATA_DIR / "state.json"
MODEL      = "claude-sonnet-4-6"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "agent.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("job-hunter")

# ---------------------------------------------------------------------------
# Role & search configuration
# ---------------------------------------------------------------------------

TARGET_ROLES = [
    "AI Specialist", "AI Integration Engineer", "AI Operations",
    "Prompt Engineer", "AI Product Manager", "AI Implementation Consultant",
    "MLOps Engineer", "Machine Learning Operations", "AI Solutions Engineer",
    "AI Tools Specialist", "No-code AI Developer", "Low-code AI Developer",
    "AI Workflow Automation Specialist", "LLM Engineer",
    "AI Project Manager", "Technical AI Consultant", "AI Analyst",
    "AI Research Assistant", "Generative AI Specialist", "AI Business Analyst",
]

EXCLUDED_LEVELS = [
    "senior", "sr.", "lead", "principal", "director", "manager",
    "head of", "vp ", "vice president", "chief", "staff engineer",
]

SEARCH_QUERIES = [
    '"LLM Engineer" OR "Prompt Engineer" OR "Generative AI" entry level jobs 2025 apply -senior',
    '"AI Specialist" OR "AI Solutions Engineer" OR "AI Integration Engineer" jobs 2025 entry associate',
    '"MLOps" OR "AI Operations" OR "AI Workflow Automation" engineer jobs 2025 entry level -senior',
    '"AI Product Manager" OR "AI Project Manager" entry level associate jobs 2025 remote',
    '"AI Analyst" OR "AI Business Analyst" OR "AI Research Assistant" jobs 2025 entry -senior',
    '"AI Tools Specialist" OR "Technical AI Consultant" OR "AI Implementation" jobs 2025',
    '"Generative AI" OR "LLM" engineer entry level jobs United States 2025 site:greenhouse.io',
    '"prompt engineer" OR "AI automation" entry level jobs site:lever.co 2025',
    'entry level "artificial intelligence" jobs Michigan remote 2025 apply now',
    'associate "generative AI" OR "large language model" jobs remote United States 2025',
    '"AI Solutions" OR "AI Integration" entry level jobs LinkedIn Indeed 2025',
    '"No-code" OR "Low-code" AI developer automation specialist jobs 2025 remote',
]

COMPANY_SEARCH_QUERIES = [
    'AI startup hiring "AI engineer" OR "AI specialist" entry level 2025 remote',
    'tech company sponsoring H-1B hiring AI roles entry mid-level 2025',
]

# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

def get_clients():
    ak = os.environ.get("ANTHROPIC_API_KEY", "")
    tk = os.environ.get("TAVILY_API_KEY", "")
    if not ak:
        log.error("ANTHROPIC_API_KEY missing from .env")
        sys.exit(1)
    if not tk:
        log.error("TAVILY_API_KEY missing from .env")
        sys.exit(1)
    return anthropic.Anthropic(api_key=ak), TavilyClient(api_key=tk)

# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------

def read_resume() -> str:
    """Extract text from resume PDF. Called at the start of every run."""
    if not RESUME_PATH.exists():
        log.warning(f"Resume not found at {RESUME_PATH}. Using summary.")
        return RESUME_SUMMARY_FALLBACK

    if PdfReader is None:
        log.warning("pypdf not installed. Using resume summary fallback.")
        return RESUME_SUMMARY_FALLBACK

    try:
        reader = PdfReader(str(RESUME_PATH))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        log.info(f"Resume loaded: {len(text)} characters from {RESUME_PATH.name}")
        return text.strip()
    except Exception as e:
        log.error(f"Failed to read resume PDF: {e}")
        return RESUME_SUMMARY_FALLBACK


RESUME_SUMMARY_FALLBACK = """
Joyce Malicha | AI and Data Engineer | Grand Rapids, MI | F1 OPT

SUMMARY: AI and Data Engineer experienced in building agentic AI solutions and RAG pipelines.
Built LangChain-based AI agents, scalable automation pipelines, cut documentation time 80%.

SKILLS: Python, LangChain, RAG Pipelines, Prompt Engineering, LLMs, Multi-agent Architectures,
MLOps, FastAPI/Flask, TensorFlow, PyTorch, Vector Databases, Docker, AWS, n8n, SQL, JavaScript.

EXPERIENCE:
- Wayfair: AI Automation Extern (Jan-Feb 2026) - AI workflows, generative models, NLP
- MSBDC: AI Specialist (Sep-Dec 2025) - LangChain agents, RAG, CRM data pipelines
- GVSU: Graduate Teaching Assistant (May 2024-Apr 2025) - lab environments, GitHub, Terraform
- Smartswift: Software Developer & UI/UX Designer (Feb 2022-Jan 2024) - JavaScript, React

EDUCATION: Master's Cybersecurity (GVSU), BSc Computer Science (Catholic Univ Eastern Africa)

CERTIFICATIONS: OCI Generative AI Professional, Azure AI Fundamentals, ISC2 Cybersecurity,
ChatGPT Prompt Engineering for Developers, Red Teaming LLM Applications

PROJECTS: IEEE published - Benchmarking AI-Driven Red Teaming Agents; OpenClaw multi-agent systems;
Credit Card Fraud Detection; IoT Monitoring Station
"""

# ---------------------------------------------------------------------------
# State management
# ---------------------------------------------------------------------------

def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "seen_job_ids": [],
        "hot_list": [],
        "skills_gap": {},
        "companies_to_watch": [],
        "last_run": None,
    }


def save_state(state: dict):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)
    log.info("State saved.")


def job_id(title: str, company: str, url: str) -> str:
    raw = f"{title.lower().strip()}|{company.lower().strip()}|{url.strip()}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]

# ---------------------------------------------------------------------------
# Job searching
# ---------------------------------------------------------------------------

def search_jobs(tavily: TavilyClient) -> list[dict]:
    """Run all search queries and collect raw Tavily results."""
    all_results = []
    seen_urls = set()

    queries = SEARCH_QUERIES + COMPANY_SEARCH_QUERIES
    log.info(f"Running {len(queries)} Tavily search queries...")

    for i, query in enumerate(queries, 1):
        try:
            log.info(f"  Query {i}/{len(queries)}: {query[:70]}...")
            resp = tavily.search(
                query=query,
                search_depth="advanced",
                max_results=7,
                include_answer=False,
            )
            for r in resp.get("results", []):
                url = r.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append({
                        "title":   r.get("title", ""),
                        "url":     url,
                        "content": r.get("content", ""),
                        "score":   r.get("score", 0),
                    })
        except Exception as e:
            log.warning(f"  Search query {i} failed: {e}")
            continue

    log.info(f"Raw results collected: {len(all_results)} unique URLs")
    return all_results


# ---------------------------------------------------------------------------
# Job analysis via Claude
# ---------------------------------------------------------------------------

ANALYSIS_SYSTEM = """You are a precise job search analyst for Joyce Malicha, an AI and Data Engineer
on F1 OPT in Grand Rapids, MI. You extract structured job data and score matches against her profile.

STRICT RULES:
- NEVER include senior, lead, principal, director, manager, VP, chief, or staff-level roles
- Only include entry, associate, or mid-level roles
- Return ONLY valid JSON — no markdown fences, no extra text
- NEVER use em dashes (— or –) in any text you write. Use commas or periods instead.
- Keep all text concise and direct"""


def analyze_jobs(
    client: anthropic.Anthropic,
    raw_results: list[dict],
    resume_text: str,
    seen_ids: set,
) -> list[dict]:
    """Claude analyzes raw search results, extracts structured job objects, scores them."""

    if not raw_results:
        log.warning("No raw results to analyze.")
        return []

    results_text = "\n\n".join(
        f"[{i+1}] TITLE: {r['title']}\nURL: {r['url']}\nSNIPPET: {r['content'][:400]}"
        for i, r in enumerate(raw_results)
    )

    prompt = f"""Here is Joyce's resume:

{resume_text}

Today is {TODAY_STR}.

Below are {len(raw_results)} web search results that may contain job postings.
Analyze each one and extract real job listings. For each real job found:

FILTERING RULES:
- Skip any role with "senior", "sr.", "lead", "principal", "director", "manager", "VP", "chief", "staff" in the title
- Only keep entry-level, associate-level, or mid-level positions
- Skip duplicate or non-job-posting results
- Skip any result that is not a real job opening

For each valid job, return a JSON object with these exact fields:
{{
  "title": "exact job title",
  "company": "company name",
  "location": "city, state or 'Remote' or 'Remote (US)'",
  "level": "entry|associate|mid",
  "visa_status": "Sponsors visas|May sponsor|Sponsorship unknown|Does not sponsor",
  "visa_note": "one sentence explanation of visa status determination",
  "why_match": "2-3 specific reasons this matches Joyce's background. No em dashes.",
  "skills_match": ["skill1", "skill2", "skill3"],
  "skills_to_develop": ["skill1", "skill2"],
  "salary_range": "e.g. $70,000 - $95,000 or 'Not listed'",
  "apply_url": "direct application URL or job posting URL",
  "urgency": 3,
  "fit_score": 7,
  "posting_date": "estimated date posted or 'Unknown'",
  "description_snippet": "2-3 sentence summary of the role. No em dashes."
}}

Scoring guidance:
- fit_score (1-10): How well Joyce's skills and experience match
  (10 = perfect match, LangChain/RAG/AI agents directly required)
- urgency (1-5): How quickly to apply
  (5 = posted today or small startup, 1 = old posting or large company with slow process)

Visa status guidance:
- "Sponsors visas": company known H-1B sponsor, or OPT/CPT explicitly accepted
- "May sponsor": startup or tech company that commonly sponsors
- "Sponsorship unknown": no information found
- "Does not sponsor": explicitly stated or known policy

Return a JSON array of job objects. If no valid jobs found in a result, skip it.
Return only the JSON array, nothing else.

SEARCH RESULTS:
{results_text}"""

    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=ANALYSIS_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_json = resp.content[0].text.strip()

        # Strip markdown fences if present
        raw_json = re.sub(r"^```(?:json)?\s*", "", raw_json)
        raw_json = re.sub(r"\s*```$", "", raw_json)

        jobs = json.loads(raw_json)
        if not isinstance(jobs, list):
            jobs = []
        log.info(f"Claude extracted {len(jobs)} job candidates from search results")
    except Exception as e:
        log.error(f"Job analysis failed: {e}")
        return []

    # Deduplicate and tag
    new_jobs = []
    for job in jobs:
        jid = job_id(job.get("title", ""), job.get("company", ""), job.get("apply_url", ""))
        if jid in seen_ids:
            log.info(f"  Skipping duplicate: {job.get('title')} @ {job.get('company')}")
            continue
        job["id"]         = jid
        job["date_found"] = TODAY_STR
        # Enforce no em dashes
        for field in ["why_match", "visa_note", "description_snippet"]:
            if field in job:
                job[field] = remove_em_dashes(job[field])
        new_jobs.append(job)
        log.info(f"  New job: {job.get('title')} @ {job.get('company')} | fit={job.get('fit_score')} urgency={job.get('urgency')}")

    log.info(f"New unique jobs after dedup: {len(new_jobs)}")
    return new_jobs


def remove_em_dashes(text: str) -> str:
    """Replace em dashes and en dashes with commas or periods."""
    text = re.sub(r"\s*[—–]\s*", ", ", text)
    return text

# ---------------------------------------------------------------------------
# Tailored application materials
# ---------------------------------------------------------------------------

TAILORING_SYSTEM = """You are a professional resume and cover letter writer helping Joyce Malicha
land her ideal AI role. Joyce is on F1 OPT, recently graduated, based in Grand Rapids, MI.

STRICT WRITING RULES that apply to EVERYTHING you produce:
- NEVER use em dashes (— or –) anywhere. Use commas or periods instead.
- No buzzword-heavy filler language
- Clear, direct, confident tone
- First person for cover letters
- Active voice throughout
- Be specific, not generic"""


def generate_tailored_materials(
    client: anthropic.Anthropic,
    job: dict,
    resume_text: str,
) -> dict:
    """Generate tailored resume bullets and cover letter for a specific job."""

    prompt = f"""Joyce's full resume:

{resume_text}

Job to apply for:
Title: {job.get('title')}
Company: {job.get('company')}
Location: {job.get('location')}
Description: {job.get('description_snippet')}
Skills required: {', '.join(job.get('skills_match', []) + job.get('skills_to_develop', []))}
Why it matches Joyce: {job.get('why_match')}

Generate application materials for this role. Return a JSON object with exactly these fields:

{{
  "tailored_bullets": [
    "bullet 1 — rewrite of an existing experience bullet, optimized for this role",
    "bullet 2",
    "bullet 3",
    "bullet 4",
    "bullet 5"
  ],
  "cover_letter": "full cover letter text (3 paragraphs, first person, no em dashes)"
}}

For tailored_bullets:
- Rewrite 5 of Joyce's existing bullets from her resume to better match THIS specific job
- Keep her actual experience truthful, just reframe and emphasize what is most relevant
- Include keywords from the job description
- Start each bullet with a strong action verb
- Be specific with metrics where they exist in the original resume
- NO em dashes anywhere

For cover_letter:
- Paragraph 1: Why this specific company and role excites Joyce (be specific, not generic)
- Paragraph 2: Her most relevant experience and skills matched directly to their needs
- Paragraph 3: Enthusiasm, call to action, mention availability to start immediately on OPT
- Professional but warm tone, not stiff
- No filler phrases like "I am writing to express my interest"
- NO em dashes anywhere

Return only the JSON object, nothing else."""

    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=3000,
            system=TAILORING_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_json = resp.content[0].text.strip()
        raw_json = re.sub(r"^```(?:json)?\s*", "", raw_json)
        raw_json = re.sub(r"\s*```$", "", raw_json)

        materials = json.loads(raw_json)

        # Enforce no em dashes
        bullets = materials.get("tailored_bullets", [])
        materials["tailored_bullets"] = [remove_em_dashes(b) for b in bullets]
        materials["cover_letter"]     = remove_em_dashes(materials.get("cover_letter", ""))

        log.info(f"  Generated tailored materials for: {job.get('title')} @ {job.get('company')}")
        return materials
    except Exception as e:
        log.error(f"Tailoring failed for {job.get('title')}: {e}")
        return {"tailored_bullets": [], "cover_letter": ""}

# ---------------------------------------------------------------------------
# Skills gap analysis
# ---------------------------------------------------------------------------

def extract_skills_gap(
    client: anthropic.Anthropic,
    jobs: list[dict],
    resume_text: str,
    existing_gap: dict,
) -> dict:
    """Find skills appearing in postings that Joyce doesn't have yet."""
    if not jobs:
        return existing_gap

    all_skills_needed = []
    for job in jobs:
        all_skills_needed.extend(job.get("skills_to_develop", []))

    if not all_skills_needed:
        return existing_gap

    prompt = f"""Joyce's resume skills:
{resume_text[:1500]}

Skills that appeared in today's job postings that Joyce may need to develop:
{json.dumps(all_skills_needed, indent=2)}

Existing tracked skills gap (skill -> count of times seen):
{json.dumps(existing_gap, indent=2)}

For each skill in the "needed" list:
1. Verify it is actually a skill gap (not already in her resume)
2. If it is a gap, increment the count in the existing_gap dict (add it with count 1 if new)
3. If she already has it based on her resume, remove it from the gap dict if present

Return the updated skills gap as a JSON object mapping skill name to count.
Return only the JSON object."""

    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = resp.content[0].text.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        return json.loads(raw)
    except Exception as e:
        log.error(f"Skills gap extraction failed: {e}")
        return existing_gap

# ---------------------------------------------------------------------------
# Weekly market pulse
# ---------------------------------------------------------------------------

def generate_market_pulse(
    client: anthropic.Anthropic,
    tavily: TavilyClient,
    resume_text: str,
) -> str:
    """Sunday only: search for AI job market trends, generate weekly summary."""
    log.info("Generating weekly market pulse (Sunday)...")

    market_results = []
    pulse_queries = [
        "AI job market trends entry level 2025 which roles are hiring most",
        "entry level AI engineer demand 2025 skills most requested",
        "generative AI jobs growth 2025 companies hiring LLM prompt engineering",
    ]
    for q in pulse_queries:
        try:
            r = tavily.search(query=q, max_results=5)
            for item in r.get("results", []):
                market_results.append(item.get("content", "")[:400])
        except Exception:
            pass

    context = "\n\n".join(market_results[:10])

    prompt = f"""Based on this market intelligence gathered today ({TODAY_STR}):

{context}

Write a weekly market pulse paragraph (150-200 words) for Joyce Malicha, an entry-level AI engineer
on F1 OPT in Grand Rapids, MI. Cover:
- Which AI roles are hottest for entry/mid-level right now
- What skills are most in demand
- Any notable companies actively hiring
- One actionable tip for Joyce this week

Use clear, direct language. No em dashes. No filler. Write it as a single paragraph."""

    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        pulse = resp.content[0].text.strip()
        return remove_em_dashes(pulse)
    except Exception as e:
        log.error(f"Market pulse generation failed: {e}")
        return "Market pulse unavailable this week."

# ---------------------------------------------------------------------------
# Obsidian writers
# ---------------------------------------------------------------------------

def write_daily_note(jobs: list[dict], tailored: dict[str, dict], market_pulse: str = ""):
    """Write Daily-Jobs-YYYY-MM-DD.md to Obsidian."""
    if not jobs:
        content = f"""---
date: {TODAY_STR}
jobs_found: 0
tags: [jobs, ai, opt, entry-level]
---

# Job Hunt | {TODAY_STR}

No new job matches found today. All results were either duplicates or did not match your criteria.
The agent will run again tomorrow at 8am.
"""
        fp = OBSIDIAN_BASE / f"Daily-Jobs-{TODAY_STR}.md"
        fp.write_text(content, encoding="utf-8")
        log.info(f"Daily note written (no jobs): {fp}")
        return

    sorted_jobs = sorted(jobs, key=lambda j: (j.get("urgency", 0), j.get("fit_score", 0)), reverse=True)
    top3 = sorted_jobs[:3]

    lines = []
    lines.append(f"""---
date: {TODAY_STR}
jobs_found: {len(jobs)}
tags: [jobs, ai, opt, entry-level]
---

# Job Hunt | {TODAY_STR}

{len(jobs)} new match{"es" if len(jobs) != 1 else ""} found. Sorted by urgency then fit score.
""")

    # Apply Today section
    lines.append("## Apply Today\n")
    lines.append("*Top 3 highest urgency matches with tailored materials ready.*\n")
    for job in top3:
        jid = job["id"]
        mat = tailored.get(jid, {})
        company  = job.get("company", "Unknown")
        title    = job.get("title", "Unknown")
        location = job.get("location", "Unknown")
        level    = job.get("level", "").capitalize()
        visa_s   = job.get("visa_status", "Sponsorship unknown")
        visa_n   = job.get("visa_note", "")
        why      = job.get("why_match", "")
        salary   = job.get("salary_range", "Not listed")
        url      = job.get("apply_url", "")
        urgency  = job.get("urgency", 0)
        fit      = job.get("fit_score", 0)
        skills_y = ", ".join(job.get("skills_match", []))
        skills_n = ", ".join(job.get("skills_to_develop", []))

        lines.append(f"""---
### {title} at {company}

| Field | Detail |
|---|---|
| Location | {location} |
| Level | {level} |
| Visa | {visa_s} |
| Salary | {salary} |
| Fit Score | {fit}/10 |
| Urgency | {urgency}/5 |
| Apply | [{url}]({url}) |

**Why it matches you:** {why}
**Skills you have:** {skills_y}
**Skills to develop:** {skills_n}
**Visa note:** {visa_n}
""")

        if mat.get("tailored_bullets"):
            lines.append("#### Tailored Resume Bullets\n")
            for bullet in mat["tailored_bullets"]:
                lines.append(f"- {bullet}")
            lines.append("")

        if mat.get("cover_letter"):
            lines.append("#### Cover Letter\n")
            lines.append(mat["cover_letter"])
            lines.append("")

    # Full list
    lines.append("\n---\n\n## All Matches Today\n")
    lines.append("*Sorted by urgency score, then fit score.*\n")

    for job in sorted_jobs:
        company  = job.get("company", "Unknown")
        title    = job.get("title", "Unknown")
        location = job.get("location", "Unknown")
        level    = job.get("level", "").capitalize()
        visa_s   = job.get("visa_status", "Sponsorship unknown")
        visa_n   = job.get("visa_note", "")
        why      = job.get("why_match", "")
        salary   = job.get("salary_range", "Not listed")
        url      = job.get("apply_url", "")
        urgency  = job.get("urgency", 0)
        fit      = job.get("fit_score", 0)
        skills_y = ", ".join(job.get("skills_match", []))
        skills_n = ", ".join(job.get("skills_to_develop", []))
        snippet  = job.get("description_snippet", "")

        lines.append(f"""---
### {title} at {company}

**{level} | Urgency {urgency}/5 | Fit {fit}/10**

| | |
|---|---|
| Location | {location} |
| Visa | {visa_s} |
| Salary | {salary} |
| Apply | [{url}]({url}) |

{snippet}

**Why it matches you:** {why}
**Skills you have:** {skills_y}
**Skills to develop:** {skills_n}
**Visa note:** {visa_n}
""")

    if market_pulse:
        lines.append("\n---\n\n## Weekly Market Pulse\n")
        lines.append(market_pulse)
        lines.append("")

    content = "\n".join(lines)
    fp = OBSIDIAN_BASE / f"Daily-Jobs-{TODAY_STR}.md"
    fp.write_text(content, encoding="utf-8")
    log.info(f"Daily note written: {fp}")


def write_tailored_application(job: dict, materials: dict):
    """Write one Tailored-Applications/Company-Title-Date.md file per top job."""
    if not materials.get("tailored_bullets") and not materials.get("cover_letter"):
        return

    company = re.sub(r"[^a-zA-Z0-9 ]", "", job.get("company", "Company")).strip().replace(" ", "-")
    title   = re.sub(r"[^a-zA-Z0-9 ]", "", job.get("title", "Role")).strip().replace(" ", "-")
    fname   = f"{company}-{title}-{TODAY_STR}.md"

    bullets_text = "\n".join(f"- {b}" for b in materials.get("tailored_bullets", []))

    content = f"""---
date: {TODAY_STR}
company: {job.get('company')}
title: {job.get('title')}
location: {job.get('location')}
level: {job.get('level')}
fit_score: {job.get('fit_score')}
urgency: {job.get('urgency')}
visa: {job.get('visa_status')}
apply_url: {job.get('apply_url')}
tags: [application, {job.get('level', 'entry')}-level, ai-jobs]
---

# Application: {job.get('title')} at {job.get('company')}

**Location:** {job.get('location')}
**Level:** {job.get('level', '').capitalize()}
**Visa:** {job.get('visa_status')} | {job.get('visa_note')}
**Salary:** {job.get('salary_range', 'Not listed')}
**Apply:** {job.get('apply_url')}

---

## Tailored Resume Bullets

{bullets_text}

---

## Cover Letter

{materials.get('cover_letter', '')}

---

## Application Tracker

- [ ] Resume updated with tailored bullets
- [ ] Cover letter saved as PDF
- [ ] Applied on {TODAY_STR}
- [ ] Follow-up reminder set for {(TODAY + datetime.timedelta(days=7)).isoformat()}
"""

    fp = TAILORED_DIR / fname
    fp.write_text(content, encoding="utf-8")
    log.info(f"  Tailored application written: {fp.name}")


def update_hot_list(jobs: list[dict], existing_hot: list[dict]) -> list[dict]:
    """Maintain a running top-10 list of best opportunities."""
    combined = {j["id"]: j for j in existing_hot}
    for job in jobs:
        combined[job["id"]] = job

    # Sort by fit_score then urgency, keep top 10
    ranked = sorted(combined.values(), key=lambda j: (j.get("fit_score", 0), j.get("urgency", 0)), reverse=True)
    top10  = ranked[:10]

    lines = [f"""---
updated: {TODAY_STR}
tags: [jobs, hot-list, ai, opt]
---

# Hot List | Top 10 Opportunities

*Updated daily. Best overall fit scores across all searches.*

"""]

    for i, job in enumerate(top10, 1):
        company  = job.get("company", "Unknown")
        title    = job.get("title", "Unknown")
        location = job.get("location", "Unknown")
        level    = job.get("level", "").capitalize()
        visa_s   = job.get("visa_status", "Unknown")
        salary   = job.get("salary_range", "Not listed")
        url      = job.get("apply_url", "")
        urgency  = job.get("urgency", 0)
        fit      = job.get("fit_score", 0)
        found    = job.get("date_found", "")

        lines.append(f"""### {i}. {title} at {company}

**Fit {fit}/10 | Urgency {urgency}/5 | {level}**
Location: {location} | Visa: {visa_s} | Salary: {salary}
Found: {found} | Apply: [{url}]({url})

""")

    fp = OBSIDIAN_BASE / "Hot-List.md"
    fp.write_text("\n".join(lines), encoding="utf-8")
    log.info(f"Hot-List.md updated with {len(top10)} jobs")
    return top10


def update_skills_gap(skills_gap: dict):
    """Write Skills-Gap.md sorted by frequency."""
    if not skills_gap:
        return

    sorted_skills = sorted(skills_gap.items(), key=lambda x: x[1], reverse=True)
    top5          = sorted_skills[:5]
    rest          = sorted_skills[5:]

    lines = [f"""---
updated: {TODAY_STR}
tags: [skills, learning, gap-analysis]
---

# Skills Gap Tracker

*Every skill that appears in job postings that is not yet on Joyce's resume. Updated daily.*

## Priority Learning List (Top 5)

"""]

    for skill, count in top5:
        lines.append(f"- **{skill}** (seen in {count} posting{'s' if count != 1 else ''})")

    if rest:
        lines.append("\n## Also Appearing\n")
        for skill, count in rest:
            lines.append(f"- {skill} ({count}x)")

    lines.append(f"\n---\n*Last updated: {TODAY_STR}*")

    fp = OBSIDIAN_BASE / "Skills-Gap.md"
    fp.write_text("\n".join(lines), encoding="utf-8")
    log.info("Skills-Gap.md updated")


def init_applied_md():
    """Create Applied.md if it does not exist."""
    fp = OBSIDIAN_BASE / "Applied.md"
    if not fp.exists():
        content = f"""---
tags: [applications, tracker, follow-up]
---

# Applications Tracker

*Add jobs here when you apply. Follow-up reminder fires at 7 days.*

| Date Applied | Company | Role | Status | Follow-up Date | Notes |
|---|---|---|---|---|---|
| {TODAY_STR} | | | Not Applied | | Template row |

---

## How to Use

1. Copy a job from any Daily-Jobs note
2. Add a row here with the date you applied
3. Set follow-up date to 7 days later
4. Update Status as: Applied, Interviewing, Rejected, Offer
"""
        fp.write_text(content, encoding="utf-8")
        log.info("Applied.md initialized")


def init_companies_to_watch():
    """Create Companies-to-Watch.md if it does not exist."""
    fp = OBSIDIAN_BASE / "Companies-to-Watch.md"
    if not fp.exists():
        content = f"""---
tags: [companies, research, watchlist]
---

# Companies to Watch

*Interesting companies even without open roles right now. Check back regularly.*

| Company | Why Interesting | Visa Track Record | Career Page | Added |
|---|---|---|---|---|
| | | | | {TODAY_STR} |

---

## How to Use

Add companies here when you notice they do interesting AI work but may not have the right role open yet.
Check their career pages weekly. When a role opens, you already know the company.
"""
        fp.write_text(content, encoding="utf-8")
        log.info("Companies-to-Watch.md initialized")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    log.info("=" * 60)
    log.info(f"AI Job Hunter Agent starting | {TODAY_STR}")
    log.info("=" * 60)

    # 1. Read resume (every run)
    log.info("Reading resume PDF...")
    resume_text = read_resume()

    # 2. Load state
    state = load_state()
    seen_ids = set(state.get("seen_job_ids", []))
    log.info(f"Previously seen jobs: {len(seen_ids)}")

    # 3. Init clients
    log.info("Initializing API clients...")
    claude, tavily = get_clients()

    # 4. Init Obsidian files if first run
    init_applied_md()
    init_companies_to_watch()

    # 5. Search for jobs
    raw_results = search_jobs(tavily)

    # 6. Analyze and score (Claude)
    log.info("Analyzing job results with Claude...")
    new_jobs = analyze_jobs(claude, raw_results, resume_text, seen_ids)

    # 7. Generate tailored materials for top 3
    tailored_map = {}
    if new_jobs:
        sorted_jobs = sorted(
            new_jobs,
            key=lambda j: (j.get("urgency", 0), j.get("fit_score", 0)),
            reverse=True,
        )
        top3 = sorted_jobs[:3]
        log.info(f"Generating tailored materials for top {len(top3)} jobs...")
        for job in top3:
            log.info(f"  Tailoring for: {job.get('title')} @ {job.get('company')}")
            mat = generate_tailored_materials(claude, job, resume_text)
            tailored_map[job["id"]] = mat
            write_tailored_application(job, mat)

    # 8. Weekly market pulse (Sundays only)
    market_pulse = ""
    if IS_SUNDAY:
        market_pulse = generate_market_pulse(claude, tavily, resume_text)

    # 9. Write daily Obsidian note
    log.info("Writing Obsidian daily note...")
    write_daily_note(new_jobs, tailored_map, market_pulse)

    # 10. Update Hot List
    updated_hot = update_hot_list(new_jobs, state.get("hot_list", []))
    state["hot_list"] = updated_hot

    # 11. Update skills gap
    if new_jobs:
        log.info("Updating skills gap tracker...")
        updated_gap = extract_skills_gap(claude, new_jobs, resume_text, state.get("skills_gap", {}))
        state["skills_gap"] = updated_gap
        update_skills_gap(updated_gap)

    # 12. Save state
    new_seen = [j["id"] for j in new_jobs]
    state["seen_job_ids"] = list(seen_ids | set(new_seen))
    state["last_run"]     = TODAY_STR
    save_state(state)

    # 13. Summary
    daily_note_path = OBSIDIAN_BASE / f"Daily-Jobs-{TODAY_STR}.md"
    log.info("")
    log.info("=" * 60)
    log.info(f"Run complete | {len(new_jobs)} new jobs found")
    log.info(f"Daily note: {daily_note_path}")
    log.info("=" * 60)

    print(f"\nDaily note saved to:\n{daily_note_path}\n")


if __name__ == "__main__":
    main()
