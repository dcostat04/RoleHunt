"""What a listing asks for: skills, years of experience and region.

The skill list is shared with the web page, which runs the same patterns over
the visitor's resume. Patterns must therefore work in both Python and JavaScript.
"""

from __future__ import annotations

import re

from job_scout.models import Job, Source

# Display name -> alternatives (regex, matched case-insensitively on word edges).
SKILLS: dict[str, str] = {
    "SQL": r"sql|mysql|postgresql|postgres",
    "Excel": r"(?:ms|microsoft|advanced)[ -]excel|excel(?! (?:in|at|as|and grow))",
    "Power BI": r"power ?bi",
    "Tableau": r"tableau",
    "Looker": r"looker(?: studio)?",
    "Python": r"python",
    "Google Analytics": r"google analytics|ga4",
    "Amplitude": r"amplitude",
    "Mixpanel": r"mixpanel",
    "Jira": r"jira",
    "Confluence": r"confluence",
    "Figma": r"figma",
    "Visio": r"visio",
    "PowerPoint": r"power ?point|google slides",
    "SAP": r"sap",
    "Salesforce": r"salesforce",
    "Agile": r"agile",
    "Scrum": r"scrum",
    "Waterfall": r"waterfall",
    "Roadmap": r"road ?maps?|road ?mapping",
    "Prioritization": r"prioriti[sz](?:e|es|ed|ing|ation)",
    "Product discovery": r"product discovery|discovery",
    "Product strategy": r"product strategy|product vision",
    "User research": r"user research|customer research|user interviews|customer interviews",
    "User stories": r"user stor(?:y|ies)",
    "Acceptance criteria": r"acceptance criteria",
    "PRD": r"prds?|product requirements?(?: documents?)?",
    "BRD": r"brds?|business requirements?(?: documents?)?",
    "FRD": r"frds?|fsds?|functional (?:requirements?|specifications?)",
    "Requirements gathering": r"requirements? (?:gathering|elicitation|analysis)|(?:gather|elicit|gathering|eliciting) (?:\w+ ){0,2}requirements?",
    "UAT": r"uat|user acceptance test(?:ing|s)?",
    "Gap analysis": r"gap analysis",
    "Process mapping": r"process (?:mapping|modell?ing|flows?)|bpmn",
    "Process improvement": r"process (?:improvements?|optimi[sz]ation|re-?engineering)|lean six sigma|six sigma",
    "Data analysis": r"data analysis|data analytics|analy[sz](?:e|ing) data",
    "Dashboards": r"dashboards?",
    "KPIs": r"kpis?|key performance indicators?|okrs?",
    "A/B testing": r"a/b test(?:ing|s)?|ab testing|experimentation",
    "Go-to-market": r"go[- ]to[- ]market|gtm",
    "Product launch": r"product launch(?:es)?",
    "Wireframes": r"wireframes?|wireframing|prototyp(?:es?|ing)",
    "APIs": r"apis?",
    "Stakeholder management": r"stakeholders?(?: management| engagement)?",
    "Cross-functional": r"cross[- ]functional",
    "Market research": r"market research|market analysis|market sizing",
    "Competitive analysis": r"competit(?:ive|or) (?:analysis|research|intelligence|landscape|benchmarking)|benchmarking",
    "Financial modeling": r"financial model(?:l?ing|s)?",
    "Business case": r"business cases?|cost[- ]benefit",
    "P&L": r"p ?& ?l|profit and loss",
    "Forecasting": r"forecast(?:s|ing)?",
    "Unit economics": r"unit economics",
    "Pricing": r"pricing",
    "Client management": r"client (?:management|engagement|relationships?|facing)|client-facing",
    "Presentations": r"presentations?|storytelling",
    "Change management": r"change management",
    "Digital transformation": r"digital transformation|business transformation",
    "Project management": r"project management|pmp",
    "Business development": r"business development",
    "Due diligence": r"due diligence|m&a|mergers and acquisitions",
    "Problem solving": r"problem[- ]solving|structured thinking",
    "Growth strategy": r"growth strategy|growth initiatives?",
    "Strategic planning": r"strategic planning|corporate strategy|business strategy|annual planning",
    "AI / LLMs": r"generative ai|gen ?ai|llms?|machine learning",
    "SaaS": r"saas",
    "Fintech": r"fintech|payments",
    "E-commerce": r"e-?commerce|quick commerce",
    "Supply chain": r"supply chain|procurement|logistics",
}

EDGE = (r"(?<![A-Za-z0-9])(?:", r")(?![A-Za-z0-9])")
_COMPILED = {name: re.compile(EDGE[0] + p + EDGE[1], re.IGNORECASE) for name, p in SKILLS.items()}

_YEARS = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(\d{1,2})\s*\+?)?\s*(?:years?|yrs?)\b", re.IGNORECASE
)
_COMPANY_AGE = re.compile(r"\b(?:over|past|last|for|our|with more than|founded)\W+(?:the\W+)?(?:last\W+|past\W+)?$", re.IGNORECASE)
_TITLE_LEVELS: list[tuple[str, int, int | None]] = [
    (r"head|principal|(?<!of )staff|group product manager|engagement manager", 8, None),
    (r"lead", 6, None),
    (r"senior|sr", 4, None),
    (r"associate|junior|jr|apm|graduate|fresher|entry[- ]level", 0, 3),
]
_REMOTE = re.compile(r"\b(?:remote|anywhere|worldwide|work from home|wfh)\b", re.IGNORECASE)
_REMOTE_FILLER = re.compile(
    r"\b(?:remote|anywhere|worldwide|global|globally|work from home|wfh|hybrid|onsite|on-site|or|only|all|first|ok|friendly|apac|asia|fully|full-time)\b",
    re.IGNORECASE,
)
REMOTE, REMOTE_ABROAD, UNKNOWN_REGION = "Remote", "Remote (based abroad)", "Location not stated"


def find_skills(text: str) -> list[str]:
    return [name for name, pattern in _COMPILED.items() if pattern.search(text)]


def find_experience(title: str, text: str) -> tuple[int | None, int | None, bool]:
    """(min years, max years, guessed from the title)."""
    for m in _YEARS.finditer(text):
        low, high = int(m[1]), int(m[2]) if m[2] else None
        around = text[max(0, m.start() - 80): m.end() + 80].lower()
        if low > 20 or "exp" not in around or _COMPANY_AGE.search(text[: m.start()][-30:]):
            continue
        if high is not None and high < low:
            high = None
        return low, high, False
    for words, low, high in _TITLE_LEVELS:
        if re.search(rf"\b(?:{words})\b", title, re.IGNORECASE):
            return low, high, True
    return None, None, False


def fits_experience(job: Job, years: float) -> bool:
    """One year short is still worth applying; far overqualified is not. Unknown passes."""
    if job.exp_min is not None and job.exp_min > years + 1:
        return False
    return job.exp_max is None or job.exp_max >= years - 2


def find_regions(job: Job, regions: dict[str, list[str]]) -> list[str]:
    where = f"{job.location} {job.title}" if job.location else job.text_blob
    found = [
        name for name, places in regions.items()
        if any(re.search(rf"\b{re.escape(p)}\b", where, re.IGNORECASE) for p in places)
    ]
    # "Bengaluru, Karnataka, India" is Bengaluru; the country-wide bucket is only a fallback.
    country = list(regions)[-1:]
    if len(found) > 1:
        found = [r for r in found if r not in country]
    if _REMOTE.search(where):
        elsewhere = re.sub(r"[^A-Za-z]+", "", _REMOTE_FILLER.sub("", job.location))
        found.append(REMOTE if found or not elsewhere else REMOTE_ABROAD)
    return found or [UNKNOWN_REGION]


def annotate(job: Job, regions: dict[str, list[str]]) -> Job:
    low, high, guessed = find_experience(job.title, job.description)
    if guessed and job.source in (Source.HACKERNEWS, Source.TWITTER):
        low, high, guessed = None, None, False  # those titles list several roles at once
    return job.model_copy(update={
        "regions": find_regions(job, regions),
        "skills": find_skills(f"{job.title}\n{job.description}"),
        "exp_min": low, "exp_max": high, "exp_from_title": guessed,
        "has_detail": len(job.description) > 300,
    })
