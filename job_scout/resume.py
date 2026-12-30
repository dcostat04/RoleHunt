"""Resume guidance per role, shown on the page next to the resume checker."""

GUIDES: dict[str, dict] = {
    "product": {
        "headline": "Product Manager with [N] years in [domain], owning [product area] from discovery to launch",
        "core": ["Roadmap", "Prioritization", "Product discovery", "User research", "PRD", "User stories",
                 "A/B testing", "SQL", "KPIs", "Go-to-market", "Stakeholder management", "Cross-functional", "Agile", "Jira"],
        "bullets": [
            ["Responsible for the product roadmap",
             "Owned the roadmap for [product]; prioritized [N] requests using [method] and shipped [feature], lifting [metric] from [X] to [Y]"],
            ["Worked with engineering and design",
             "Led a cross-functional team of [N] engineers and designers to launch [feature] in [N] weeks, adopted by [N]% of users"],
        ],
        "tips": ["Name the product, its users and its scale in the first line of every job.",
                 "End each bullet with an outcome: activation, retention, revenue or time saved.",
                 "If your title was different but the work was product management, keep the real title and add the function after it, e.g. \"Business Lead (Product Management)\"."],
    },
    "analyst": {
        "headline": "Business Analyst with [N] years turning business requirements into delivered systems in [domain]",
        "core": ["Requirements gathering", "BRD", "FRD", "User stories", "Acceptance criteria", "UAT", "Gap analysis",
                 "Process mapping", "SQL", "Excel", "Power BI", "Data analysis", "Stakeholder management", "Agile"],
        "bullets": [
            ["Gathered requirements from stakeholders",
             "Ran requirements gathering with [N] stakeholders and wrote the BRD and user stories for [system], cutting rework by [N]%"],
            ["Made reports in Excel",
             "Built a [tool] dashboard on [data] that replaced [N] manual reports and saved [N] hours a week"],
        ],
        "tips": ["Write document names both ways: \"Business Requirements Document (BRD)\". Searches use either form.",
                 "List tools by name in Skills (SQL, Excel, Power BI), not \"data tools\".",
                 "Show the whole chain: requirement, analysis, sign-off, testing, result."],
    },
    "consultant": {
        "headline": "Consultant with [N] years advising [type of client] on [growth / operations / strategy]",
        "core": ["Client management", "Problem solving", "Market research", "Competitive analysis", "Financial modeling",
                 "Business case", "Process improvement", "Change management", "Stakeholder management", "Presentations",
                 "Excel", "PowerPoint", "Project management", "Digital transformation"],
        "bullets": [
            ["Helped clients improve operations",
             "Diagnosed [problem] for a [size, sector] client and redesigned [process], cutting [cost or time] by [N]%"],
            ["Prepared presentations for clients",
             "Built the business case and presented it to [level] at [client type]; [decision] approved, worth [amount]"],
        ],
        "tips": ["Structure bullets as problem, what you did, result. Reviewers read for that order.",
                 "Give client size and sector when the name is confidential.",
                 "Advising customers in an in-house job counts. Describe it as client work if it truly was."],
    },
    "strategist": {
        "headline": "Strategy and operations professional with [N] years driving [growth / expansion / planning] in [sector]",
        "core": ["Strategic planning", "Growth strategy", "Market research", "Competitive analysis", "Financial modeling",
                 "Business case", "P&L", "Unit economics", "Pricing", "Forecasting", "KPIs", "Go-to-market",
                 "Cross-functional", "Presentations"],
        "bullets": [
            ["Worked on company strategy",
             "Sized the [market] opportunity at [amount] and led entry into [segment], reaching [result] in [N] months"],
            ["Tracked company performance",
             "Set up the KPI review for [N] teams; surfaced [issue] and led the fix, improving [metric] by [N]%"],
        ],
        "tips": ["Name the decision your analysis changed, and what happened after.",
                 "Include numbers you owned: budget, revenue, headcount, markets.",
                 "For founder's office roles, show range: one bullet each for analysis, execution and stakeholders."],
    },
}
