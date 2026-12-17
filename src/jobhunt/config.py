"""Default search settings. The Fetch jobs tab saves changes to data/config.json, which overrides these."""

SOURCES = {
    "jobspy": "JobSpy (Indeed, LinkedIn, Naukri, Glassdoor)",
    "jobscraper": "python-job-scraper (Indeed, LinkedIn)",
    "companies": "Company careers boards",
    "remote_boards": "Remote boards (Remotive, RemoteOK, Himalayas, Jobicy)",
    "hn": "Hacker News Who is hiring",
}

# Public careers feeds checked in Dec 2026 to have India or remote roles. Add more as "ats:slug:Name".
_COMPANIES = [
    ("greenhouse", "razorpaysoftwareprivatelimited", "Razorpay"), ("greenhouse", "groww", "Groww"),
    ("greenhouse", "inmobi", "InMobi"), ("greenhouse", "hackerrank", "HackerRank"), ("greenhouse", "druva", "Druva"),
    ("greenhouse", "rubrik", "Rubrik"), ("greenhouse", "databricks", "Databricks"), ("greenhouse", "stripe", "Stripe"),
    ("greenhouse", "twilio", "Twilio"), ("greenhouse", "okta", "Okta"), ("greenhouse", "mongodb", "MongoDB"),
    ("greenhouse", "zscaler", "Zscaler"), ("greenhouse", "samsara", "Samsara"), ("greenhouse", "coinbase", "Coinbase"),
    ("greenhouse", "gitlab", "GitLab"), ("greenhouse", "elastic", "Elastic"), ("greenhouse", "sumologic", "Sumo Logic"),
    ("greenhouse", "agoda", "Agoda"), ("greenhouse", "datadog", "Datadog"), ("greenhouse", "intercom", "Intercom"),
    ("lever", "paytm", "Paytm"), ("lever", "meesho", "Meesho"), ("lever", "zeta", "Zeta"),
    ("lever", "mindtickle", "Mindtickle"), ("lever", "fampay", "FamPay"), ("lever", "cred", "CRED"),
    ("lever", "pocketfm", "Pocket FM"),
    ("ashby", "sarvam", "Sarvam AI"), ("ashby", "atlan", "Atlan"), ("ashby", "plane", "Plane"),
    ("ashby", "composio", "Composio"), ("ashby", "posthog", "PostHog"), ("ashby", "supabase", "Supabase"),
    ("ashby", "linear", "Linear"), ("ashby", "replit", "Replit"), ("ashby", "langchain", "LangChain"),
    ("ashby", "pinecone", "Pinecone"), ("ashby", "openai", "OpenAI"), ("ashby", "cohere", "Cohere"),
    ("ashby", "notion", "Notion"), ("ashby", "elevenlabs", "ElevenLabs"), ("ashby", "perplexity", "Perplexity"),
    ("ashby", "clickup", "ClickUp"), ("ashby", "lovable", "Lovable"),
]

DEFAULT_CONFIG = {
    "search_terms": ["python developer", "backend engineer", "AI engineer", "machine learning engineer",
                     "software engineer fresher"],
    "locations": ["Hyderabad", "Bengaluru", "Gurugram", "Noida"],
    "include_remote": True,
    "results_per_search": 15,
    # python-job-scraper's Glassdoor parser returned nothing in Dec 2026 tests, so Glassdoor goes through JobSpy.
    "sites": {"jobspy": ["indeed", "linkedin", "naukri", "glassdoor"], "jobscraper": ["indeed", "linkedin"]},
    "keep_days": 30,
    "companies": [{"ats": a, "slug": s, "name": n} for a, s, n in _COMPANIES],
}
