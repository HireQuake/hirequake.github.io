"""
Tracked companies and their public ATS board identifiers.

Many tech companies expose their job listings through a public,
no-auth-required JSON API on their Applicant Tracking System:

  Greenhouse: https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=false
  Lever:      https://api.lever.co/v0/postings/{slug}?mode=json

These are the *same* feeds that power the "Careers" page on the company's
own website, so they're stable, free, structured, and refreshed by the
company itself in real time -- the highest-confidence hiring signal you can
get without a paid data provider.

Update (verified live, 2026-07-26): this list was originally expanded from
public/training knowledge without a way to check it against the real APIs.
It's now been run for real -- 33 of the original 60 slugs are confirmed
live and pulled in 2294 real job postings on the first run. The other 27
came back 404 and have been removed below (see DEAD_SLUGS_CONFIRMED_404 for
exactly which ones, and why they're worth revisiting rather than silently
dropping forever). Companies switch ATS providers and rename boards over
time, so even this confirmed-good list can go stale -- if greenhouse_fetcher
logs a new failure, that's real signal, not a fluke.

To add a company yourself: open their public careers page, check the
Network tab for a request to one of the two URL patterns above, and copy
the slug out of it.
"""

GREENHOUSE_COMPANIES = [
    # AI / ML
    "anthropic",
    "scaleai",
    # dev tools / infra
    "gitlab",
    "elastic",
    "mongodb",
    "cloudflare",
    "webflow",
    "vercel",
    "circleci",
    "launchdarkly",
    # fintech
    "stripe",
    "affirm",
    "robinhood",
    "coinbase",
    "chime",
    "carta",
    # consumer / marketplace
    "airbnb",
    "instacart",
    "pinterest",
    "peloton",
    "duolingo",
    # productivity / SaaS
    "asana",
    "figma",
    "discord",
    "braze",
    "gusto",
    "smartsheet",
    "squarespace",
    # data / analytics
    "databricks",

    # --- Non-US employers, confirmed live 2026-07-29 via
    # `python -m ingestion.verify_slugs` (job counts as of that probe).
    # Before this the entire tracked list was American, so every non-US
    # event on the map was a US firm's overseas office.
    "coupang",  # Coupang (KR) -- 646 jobs at probe time
    "hellofresh",  # HelloFresh (DE) -- 347 jobs at probe time
    "wolt",  # Wolt (FI) -- 264 jobs at probe time
    "celonis",  # Celonis (DE) -- 237 jobs at probe time
    "adyen",  # Adyen (NL) -- 226 jobs at probe time
    "intercom",  # Intercom (IE) -- 124 jobs at probe time
    "n26",  # N26 (DE) -- 72 jobs at probe time
    "monzo",  # Monzo (UK) -- 71 jobs at probe time
    "cabify",  # Cabify (ES) -- 63 jobs at probe time
    "truecaller",  # Truecaller (SE) -- 22 jobs at probe time
    "dataiku",  # Dataiku (FR) -- 21 jobs at probe time
    "veriff",  # Veriff (EE) -- 15 jobs at probe time
    "typeform",  # Typeform (ES) -- 11 jobs at probe time
    "trivago",  # Trivago (DE) -- 10 jobs at probe time
    "mercari",  # Mercari (JP) -- 3 jobs at probe time

    # Confirmed live on 2026-12-23.
    "jetbrains",
    "brex",
    "reddit",
    "dropbox",
    "lyft",
    "okta",
    "datadog",
    "grafanalabs",
    "wheely",
    "careem",
    "tamara",
    "mercury",
    "airtable",
    "coreweave",
    "nebius",
    "waymo",
    "nuro",
    "roblox",
    "epicgames",
    "riotgames",
    "zscaler",
    "tines",

    # Outside the US, confirmed live on 2026-12-24 with postings in 60 countries.
    "canonical",
    "agoda",
    "moloco",
    "appier",
    "paypay",
    "okx",
    "xendit",
    "sendbird",
    "wildlifestudios",
    "quintoandar",
    "vtex",
    "ebanx",
    "moniepoint",
    "luno",
    "payoneer",
    "similarweb",
    "taboola",
    "jfrog",
    "riskified",
    "appsflyer",
    "dreamgames",
    "feedzai",
    "nordeus",
    "sumup",
    "proton",
    "scandit",
    "collibra",
    "cognite",
    "trustpilot",
    "bitpanda",
    "gostudent",
    "rocketlab",
    "twilio",
    "tide",
    "showpad",
]

LEVER_COMPANIES = [
    # "netflix" removed: confirmed 404 on Lever during the 2026-07-29 live
    # run. Either they moved off Lever or the slug changed. The fetcher
    # already skips a bad slug gracefully, but leaving it in means a failure
    # line in every single run, which is how real failures get tuned out.
    "palantir",

    # --- Non-US, confirmed live 2026-07-29 (see verify_slugs.py) ---
    "meesho",  # Meesho (IN) -- 48 jobs at probe time
    "cred",  # CRED (IN) -- 3 jobs at probe time
    "kavak",  # Kavak (MX) -- 3 jobs at probe time

    # Confirmed live on 2026-12-23.
    "trendyol",
    "ajax",
    "zoox",

    # Outside the US, confirmed live on 2026-12-24 with postings in 60 countries.
    "binance",
    "GoToGroup",
    "insiderone",
    "sonarsource",
    "woven-by-toyota",
    "ninjavan",
    "neon",
    "easybrain",
    "swile",
    "veepee",
    "brevo",
    "contentsquare",
    "malt",
    "greenlight",
    "jobandtalent",
    "farfetch",
    "swissborg",
]

# Confirmed 404 against the real Greenhouse/Lever APIs on 2026-07-26 -- not
# guesses anymore, actual HTTP responses. Likely explanations per company:
# they use a different ATS entirely (many switch to Ashby, Workday, or an
# in-house board), or the slug just isn't what was guessed here. Worth
# fixing individually (open the real careers page, check Network tab) if
# any of these matter to you -- not re-adding blind guesses.
#
# Greenhouse 404s: openai, cohere, huggingface, perplexityai, hashicorp,
#   confluent, retool, plaid, doordash, warbyparker, compass, etsy, notion,
#   docusign, segment, snowflakecomputing
# Lever 404s: shopify, brex, ramp, eventbrite, attentive, rippling, github,
#   sofi, grammarly, lyft, box

# The board *slug* ("snowflakecomputing", "scaleai") is what the ATS APIs
# need in the URL, but it's not a name a user should see on the map, and it
# doesn't match how the same company would appear from a WARN filing or a
# GDELT news headline (real name, e.g. "Snowflake", "Scale AI"). Every
# slug used above should have an entry here; greenhouse_fetcher.py falls
# back to `slug.title()` for anything missing (better than the bare slug,
# still worth adding a proper entry).
COMPANY_DISPLAY_NAMES = {
    "anthropic": "Anthropic", "scaleai": "Scale AI",
    "gitlab": "GitLab", "elastic": "Elastic",
    "mongodb": "MongoDB", "cloudflare": "Cloudflare",
    "webflow": "Webflow", "vercel": "Vercel",
    "circleci": "CircleCI", "launchdarkly": "LaunchDarkly", "postman": "Postman",
    "stripe": "Stripe", "affirm": "Affirm", "robinhood": "Robinhood",
    "coinbase": "Coinbase", "chime": "Chime", "carta": "Carta",
    "airbnb": "Airbnb", "instacart": "Instacart",
    "pinterest": "Pinterest", "peloton": "Peloton",
    "duolingo": "Duolingo",
    "asana": "Asana", "figma": "Figma", "discord": "Discord",
    "amplitude": "Amplitude", "braze": "Braze", "gusto": "Gusto",
    "smartsheet": "Smartsheet", "squarespace": "Squarespace",
    "databricks": "Databricks",
    "netflix": "Netflix", "palantir": "Palantir",
    # Non-US batch, confirmed 2026-07-29
    "coupang": "Coupang",
    "hellofresh": "HelloFresh",
    "wolt": "Wolt",
    "celonis": "Celonis",
    "adyen": "Adyen",
    "doctolib": "Doctolib",
    "intercom": "Intercom",
    "n26": "N26",
    "monzo": "Monzo",
    "cabify": "Cabify",
    "getyourguide": "GetYourGuide",
    "truecaller": "Truecaller",
    "dataiku": "Dataiku",
    "veriff": "Veriff",
    "typeform": "Typeform",
    "trivago": "Trivago",
    "mercari": "Mercari",
    "meesho": "Meesho",
    "cred": "CRED",
    "kavak": "Kavak",
    # Recovered via --sweep-dead, 2026-07-29
    "adjust": "Adjust",
    "airwallex": "Airwallex",
    "alan": "Alan",
    "brainly": "Brainly",
    "canva": "Canva",
    "deliveroo": "Deliveroo",
    "deliveryhero": "Delivery Hero",
    "docplanner": "Docplanner",
    "freshworks": "Freshworks",
    "improbable": "Improbable",
    "lemonade": "Lemonade",
    "miro": "Miro",
    "mollie": "Mollie",
    "personio": "Personio",
    "qonto": "Qonto",
    "satispay": "Satispay",
    "scalable": "Scalable Capital",
    "supercell": "Supercell",
    "swiggy": "Swiggy",
    "uipath": "UiPath",
    "wise": "Wise",
    "jetbrains": "JetBrains",
    "brex": "Brex",
    "reddit": "Reddit",
    "dropbox": "Dropbox",
    "lyft": "Lyft",
    "okta": "Okta",
    "datadog": "Datadog",
    "grafanalabs": "Grafana Labs",
    "wheely": "Wheely",
    "careem": "Careem",
    "tamara": "Tamara",
    "mercury": "Mercury",
    "airtable": "Airtable",
    "coreweave": "CoreWeave",
    "nebius": "Nebius",
    "waymo": "Waymo",
    "nuro": "Nuro",
    "roblox": "Roblox",
    "epicgames": "Epic Games",
    "riotgames": "Riot Games",
    "zscaler": "Zscaler",
    "tines": "Tines",
    "trendyol": "Trendyol",
    "ajax": "Ajax Systems",
    "zoox": "Zoox",
    "openai": "OpenAI",
    "notion": "Notion",
    "linear": "Linear",
    "ramp": "Ramp",
    "plaid": "Plaid",
    "nubank": "Nubank",
    "n8n": "n8n",
    "deepl": "DeepL",
    "cohere": "Cohere",
    "perplexity": "Perplexity",
    "elevenlabs": "ElevenLabs",
    "supabase": "Supabase",
    "sentry": "Sentry",
    "posthog": "PostHog",
    "replit": "Replit",
    "lovable": "Lovable",
    "synthesia": "Synthesia",
    "servicetitan": "ServiceTitan",
    "preply": "Preply",
    "readdle": "Readdle",
    "vanta": "Vanta",
    "harvey": "Harvey",
    "sierra": "Sierra",
    "decagon": "Decagon",
    "langchain": "LangChain",
    "pinecone": "Pinecone",
    "modal": "Modal",
    "baseten": "Baseten",
    "fireworks": "Fireworks AI",
    "crusoe": "Crusoe",
    "lambda": "Lambda",
    "snyk": "Snyk",
    "canonical": "Canonical",
    "agoda": "Agoda",
    "moloco": "Moloco",
    "appier": "Appier",
    "paypay": "PayPay",
    "okx": "OKX",
    "xendit": "Xendit",
    "sendbird": "Sendbird",
    "wildlifestudios": "Wildlife Studios",
    "quintoandar": "QuintoAndar",
    "vtex": "VTEX",
    "ebanx": "EBANX",
    "moniepoint": "Moniepoint",
    "luno": "Luno",
    "payoneer": "Payoneer",
    "similarweb": "Similarweb",
    "taboola": "Taboola",
    "jfrog": "JFrog",
    "riskified": "Riskified",
    "appsflyer": "AppsFlyer",
    "dreamgames": "Dream Games",
    "feedzai": "Feedzai",
    "nordeus": "Nordeus",
    "sumup": "SumUp",
    "proton": "Proton",
    "scandit": "Scandit",
    "collibra": "Collibra",
    "cognite": "Cognite",
    "trustpilot": "Trustpilot",
    "bitpanda": "Bitpanda",
    "gostudent": "GoStudent",
    "rocketlab": "Rocket Lab",
    "twilio": "Twilio",
    "tide": "Tide",
    "showpad": "Showpad",
    "binance": "Binance",
    "GoToGroup": "GoTo Group",
    "insiderone": "Insider One",
    "sonarsource": "SonarSource",
    "woven-by-toyota": "Woven by Toyota",
    "ninjavan": "Ninja Van",
    "neon": "Neon",
    "easybrain": "Easybrain",
    "swile": "Swile",
    "veepee": "Veepee",
    "brevo": "Brevo",
    "contentsquare": "Contentsquare",
    "malt": "Malt",
    "greenlight": "Greenlight",
    "jobandtalent": "Jobandtalent",
    "farfetch": "Farfetch",
    "swissborg": "SwissBorg",
    "pleo": "Pleo",
    "sardine": "Sardine",
    "addi": "Addi",
    "ziina": "Ziina",
    "playson": "Playson",
    "rohlik": "Rohlik",
    "apify": "Apify",
    "seon": "SEON",
    "hostinger": "Hostinger",
    "surfshark": "Surfshark",
    "photoroom": "Photoroom",
    "pennylane": "Pennylane",
    "dust": "Dust",
    "poolside": "Poolside",
    "backmarket": "Back Market",
    "helsing": "Helsing",
    "parloa": "Parloa",
    "enpal": "Enpal",
    "multiverse": "Multiverse",
    "sorare": "Sorare",
    "halter": "Halter",
    "tracksuit": "Tracksuit",
    "sarvam": "Sarvam AI",
    "atlan": "Atlan",
    "corti": "Corti",
}

# Large, established employers that make layoff news but don't publish a
# clean public ATS feed for that (they're not hiring at volume, so there's
# no Greenhouse/Lever board to scrape for the *layoff* side of the story).
# Used by ingestion/gdelt_fetcher.py to keyword-match company mentions in
# news headlines. This is a much noisier signal than the ATS/WARN pipelines
# -- hence confidence="low" on everything gdelt_fetcher produces.
LAYOFF_WATCH_COMPANIES = [
    "Meta", "Amazon", "Google", "Microsoft", "Apple", "Intel", "Cisco",
    "Salesforce", "IBM", "Dell", "PayPal", "Spotify", "Tesla", "SAP",
    "Ericsson", "Nokia", "Unity", "Zillow", "Wayfair", "Booking.com",
    "Klarna", "Twitter", "X Corp", "HP", "VMware", "Qualcomm", "eBay",
    "Snap", "Twilio", "Roku", "Yahoo", "Indeed", "Zoom", "DocuSign",
    "Riot Games", "Electronic Arts", "Activision Blizzard", "Philips",
    "Siemens", "Bosch", "SAP SE", "Infosys", "Wipro", "TCS", "Accenture",
]

# Career page URLs to scan for schema.org/JobPosting structured data (see
# ingestion/jobposting_fetcher.py). Unlike the Greenhouse/Lever slug lists
# above, this started deliberately EMPTY rather than pre-filled with more
# guesses -- the 27-of-60 dead-slug lesson from those lists (see the note
# at the top of this file) is that unverified guesses about a third
# party's technical setup are wrong often enough to not be worth adding
# blind. Use jobposting_discovery.py (crawls a domain's sitemap) or
# check_jobposting_markup.py (checks one URL) to confirm a URL actually
# carries the markup before adding it here.
#
# Confirmed live (2026-07-27) via `python -m ingestion.jobposting_discovery
# https://careers.cisco.com` -- Cisco is not on Greenhouse/Lever, so this is
# real net-new hiring coverage for a company we previously only had
# layoff-side signal for (via LAYOFF_WATCH_COMPANIES/gdelt_fetcher). These
# happen to be Canada/French-locale postings -- an artifact of where the
# 50-URL discovery cap landed in Cisco's sitemap, not a deliberate filter;
# re-running discovery (or raising jobposting_discovery.MAX_CANDIDATES_PER_DOMAIN)
# would likely turn up postings from other locales/countries too.
JOBPOSTING_SEED_URLS = [
    "https://careers.cisco.com/ca/fr/job/CISCISGLOBAL2003969EXTERNALFRCA/Observability-Solutions-Architect",

    # Re-ran discovery (2026-07-27) after fixing the per-sitemap clumping
    # bug -- this batch spans two locales (ca/fr and global/en) instead of
    # just one, confirming the fix. All 23 are net-new job IDs, no overlap
    # with the batch above.
    "https://careers.cisco.com/ca/fr/job/CISCISGLOBAL2009057EXTERNALFRCA/HW-Engineer",
    "https://careers.cisco.com/ca/fr/job/CISCISGLOBAL2018665EXTERNALFRCA/Chef-de-la-consultation-avec-les-personnes",
    "https://careers.cisco.com/global/en/job/CISCISGLOBAL2017490EXTERNALENGLOBAL/Quality-Engineer",

    # Accenture -- confirmed live (2026-07-27) via jobposting_discovery.py.
    # Also not on Greenhouse/Lever, also previously layoff-signal-only.
    # All 7 landed on the au-en (Australia) locale in this run -- same
    # kind of locale clustering as Cisco's first run, just not fully
    # eliminated by the per-sitemap cap when a domain only has a couple of
    # locale sitemaps total. Re-running discovery periodically should pick
    # up other locales as their sitemaps get crawled in a different order.
    "https://www.accenture.com/au-en/careers/jobdetails?id=R00324810_en",
    "https://www.accenture.com/au-en/careers/jobdetails?id=R00315631_en",
    "https://www.accenture.com/au-en/careers/jobdetails?id=R00325555_en",
    "https://www.accenture.com/au-en/careers/jobdetails?id=14379029_en",
    "https://www.accenture.com/au-en/careers/jobdetails?id=14504547_en",
    "https://www.accenture.com/au-en/careers/jobdetails?id=14454294_en",
    "https://www.accenture.com/au-en/careers/jobdetails?id=14265823_en",
]


# ---------------------------------------------------------------------------
# Additional public ATS boards (see ingestion/ats_fetcher.py)
# ---------------------------------------------------------------------------
# Greenhouse/Lever skew hard toward US tech startups. These vendors are where
# a lot of European and mid-market hiring actually lives, so they're the
# cheapest route to coverage that isn't just "more San Francisco".
#
# These lists are slugs only -- the part in the board URL. They start SMALL
# and unverified rather than large and guessed, for the same reason
# JOBPOSTING_SEED_URLS started empty: a wrong slug 404s indistinguishably
# from a company that simply doesn't use that vendor, so a long guessed list
# creates noise that looks like data. Confirm a slug in a browser
# (e.g. https://jobs.ashbyhq.com/<slug>) before adding it.

ASHBY_COMPANIES = [
    # e.g. "ramp", "linear", "vanta" -- confirm at jobs.ashbyhq.com/<slug>

    # Recovered 2026-07-29 by `verify_slugs.py --sweep-dead`: these had
    # 404'd on Greenhouse/Lever, which only ever meant "not on those two".
    "airwallex",  # Airwallex (AU) -- 614 jobs at probe time
    "deliveroo",  # Deliveroo (UK) -- 186 jobs at probe time
    "uipath",  # UiPath (RO) -- 116 jobs at probe time
    "alan",  # Alan (FR) -- 95 jobs at probe time
    "satispay",  # Satispay (IT) -- 86 jobs at probe time
    "miro",  # Miro (NL) -- 40 jobs at probe time
    "qonto",  # Qonto (FR) -- 40 jobs at probe time
    "supercell",  # Supercell (FI) -- 38 jobs at probe time
    "mollie",  # Mollie (NL) -- 37 jobs at probe time
    "lemonade",  # Lemonade (IL) -- 30 jobs at probe time
    "docplanner",  # Docplanner (PL) -- 26 jobs at probe time
    "improbable",  # Improbable (UK) -- 9 jobs at probe time
    "brainly",  # Brainly (PL) -- 1 jobs at probe time

    # Confirmed live on 2026-12-23; the first three moved here from Greenhouse.
    "amplitude",
    "doctolib",
    "getyourguide",
    "openai",
    "notion",
    "linear",
    "ramp",
    "plaid",
    "nubank",
    "n8n",
    "deepl",
    "cohere",
    "perplexity",
    "elevenlabs",
    "supabase",
    "sentry",
    "posthog",
    "replit",
    "lovable",
    "synthesia",
    "servicetitan",
    "preply",
    "readdle",
    "vanta",
    "harvey",
    "sierra",
    "decagon",
    "langchain",
    "pinecone",
    "modal",
    "baseten",
    "fireworks",
    "crusoe",
    "lambda",
    "snyk",

    # Outside the US, confirmed live on 2026-12-24 with postings in 60 countries.
    "pleo",
    "sardine",
    "addi",
    "ziina",
    "playson",
    "rohlik",
    "apify",
    "seon",
    "hostinger",
    "surfshark",
    "photoroom",
    "pennylane",
    "dust",
    "poolside",
    "backmarket",
    "helsing",
    "parloa",
    "enpal",
    "multiverse",
    "sorare",
    "halter",
    "tracksuit",
    "sarvam",
    "atlan",
    "corti",
]

# SmartRecruiters is not read: its robots.txt excludes robots. Delivery Hero,
# Wise, Canva, Freshworks and Swiggy were removed for that on 2026-12-25.

RECRUITEE_COMPANIES = [
    # confirm at https://<slug>.recruitee.com/

    # Recovered 2026-07-29 by `verify_slugs.py --sweep-dead`: these had
    # 404'd on Greenhouse/Lever, which only ever meant "not on those two".
    "adjust",  # Adjust (DE) -- 29 jobs at probe time
    "personio",  # Personio (DE) -- 1 jobs at probe time
]

WORKABLE_COMPANIES = [
    # confirm at https://apply.workable.com/<slug>/

    # Recovered 2026-07-29 by `verify_slugs.py --sweep-dead`: these had
    # 404'd on Greenhouse/Lever, which only ever meant "not on those two".
    "scalable",  # Scalable Capital (DE) -- 5 jobs at probe time
]


# ---------------------------------------------------------------------------
# Workday career sites (see ingestion/workday_fetcher.py)
# ---------------------------------------------------------------------------
# Large, established employers, which Greenhouse and Lever miss. An address
# has three parts that cannot be derived from the name, so every line here was
# seen answering (24 December 2026), and robots.txt of each allows the site.
# Find one: python -m ingestion.workday_fetcher --discover <tenant> [site]
#
# (name, tenant, server, site)
WORKDAY_BOARDS = [
    ("NVIDIA", "nvidia", "wd5", "NVIDIAExternalCareerSite"),
    ("Salesforce", "salesforce", "wd12", "External_Career_Site"),
    ("Adobe", "adobe", "wd5", "external_experienced"),
    ("Intel", "intel", "wd1", "External"),
    ("Cisco", "cisco", "wd5", "Cisco_Careers"),
    ("HP", "hp", "wd5", "ExternalCareerSite"),
    ("Hewlett Packard Enterprise", "hpe", "wd5", "Jobsathpe"),
    ("Micron", "micron", "wd1", "External"),
    ("Broadcom", "broadcom", "wd1", "External_Career"),
    ("Analog Devices", "analogdevices", "wd1", "External"),
    ("Red Hat", "redhat", "wd5", "Jobs"),
    ("Workday", "workday", "wd5", "Workday"),
    ("PayPal", "paypal", "wd1", "jobs"),
    ("Mastercard", "mastercard", "wd1", "CorporateCareers"),
    ("Visa", "visa", "wd5", "Visa"),
    ("Capital One", "capitalone", "wd12", "Capital_One"),
    ("BlackRock", "blackrock", "wd1", "BlackRock_Professional"),
    ("Vanguard", "vanguard", "wd5", "vanguard_external"),
    ("State Street", "statestreet", "wd1", "Global"),
    ("Warner Bros. Discovery", "warnerbros", "wd5", "global"),
    ("Sony", "sonyglobal", "wd1", "SonyGlobalCareers"),
    ("Philips", "philips", "wd3", "jobs-and-careers"),
    ("Medtronic", "medtronic", "wd1", "MedtronicCareers"),
    ("Abbott", "abbott", "wd5", "abbottcareers"),
    ("Pfizer", "pfizer", "wd1", "PfizerCareers"),
    ("Novartis", "novartis", "wd3", "Novartis_Careers"),
    ("Sanofi", "sanofi", "wd3", "SanofiCareers"),
    ("AstraZeneca", "astrazeneca", "wd3", "Careers"),
    ("GSK", "gsk", "wd5", "GSKCareers"),
    ("Roche", "roche", "wd3", "roche-ext"),
    ("Boeing", "boeing", "wd1", "EXTERNAL_CAREERS"),
    ("Leidos", "leidos", "wd5", "External"),
    ("Aptiv", "aptiv", "wd5", "APTIV_CAREERS"),
    ("Telstra", "telstra", "wd3", "Telstra_Careers"),
    ("AT&T", "att", "wd1", "ATTGeneral"),
    ("DXC Technology", "dxctechnology", "wd1", "DXCJobs"),
    ("Unisys", "unisys", "wd5", "External"),
    ("Zendesk", "zendesk", "wd1", "zendesk"),
    ("Snap", "snapchat", "wd1", "snap"),
    ("CrowdStrike", "crowdstrike", "wd5", "crowdstrikecareers"),
    ("Logitech", "logitech", "wd5", "Logitech"),
    ("Trimble", "trimble", "wd1", "TrimbleCareers"),
    ("Cadence", "cadence", "wd1", "External_Careers"),
    ("PTC", "ptc", "wd1", "PTC"),
    ("Blackbaud", "blackbaud", "wd1", "ExternalCareers"),
    ("FIS", "fis", "wd5", "SearchJobs"),
    ("Fiserv", "fiserv", "wd5", "EXT"),
    ("TransUnion", "transunion", "wd5", "TransUnion"),
    ("S&P Global", "spgi", "wd5", "SPGI_Careers"),
    ("Thomson Reuters", "thomsonreuters", "wd5", "External_Career_Site"),
    ("RELX", "relx", "wd3", "relx"),
    ("Zalando", "zalando", "wd3", "ZalandoSiteWD"),
    ("Shell", "shell", "wd3", "ShellCareers"),
    ("Maersk", "maersk", "wd3", "Maersk_Careers"),
    ("Commonwealth Bank", "cba", "wd3", "CommBank_Careers"),
    ("London Stock Exchange Group", "lseg", "wd3", "Careers"),
    ("Barclays", "barclays", "wd3", "External_Career_Site_Barclays"),
    ("ING", "ing", "wd3", "ICSGBLCOR"),
    ("Etsy", "etsy", "wd5", "Etsy_Careers"),
    ("Illumina", "illumina", "wd1", "illumina-careers"),
    ("GE Aerospace", "geaerospace", "wd5", "GE_ExternalSite"),
    ("GE HealthCare", "gehc", "wd5", "GEHC_ExternalSite"),
    ("GE Vernova", "gevernova", "wd5", "Vernova_ExternalSite"),
    ("3M", "3m", "wd1", "Search"),
]


# ---------------------------------------------------------------------------
# Candidate non-US employers (see ingestion/verify_slugs.py)
# ---------------------------------------------------------------------------
# Why this exists: as of 2026-07-29 the tracked list was 67 companies and
# every one of them was American. 25% of events were non-US, but *all* of
# those were foreign offices of US firms -- Databricks in Amsterdam, Stripe
# in Dublin. There was not a single European, Asian or Latin American
# employer in the dataset. Expanding the city table barely moves that,
# because nobody in the list is posting jobs in Warsaw or São Paulo.
#
# These are CANDIDATES, kept strictly apart from the verified lists above.
# They're informed guesses at each company's board slug, not confirmed
# facts: a wrong slug 404s indistinguishably from a company that doesn't use
# that vendor. The fetchers already skip a bad slug gracefully, but an
# unverified guess must never sit in a list the project treats as known-good.
#
# Confirm them in one pass, then move the winners into the real lists:
#
#     python -m ingestion.verify_slugs
#
# Format: (vendor, slug, human name, region)
CANDIDATE_BOARDS = [
    # Resolved 2026-07-29: 20 of the original 79 were live and have been
    # promoted into GREENHOUSE_COMPANIES / LEVER_COMPANIES above. The rest
    # are recorded in CANDIDATE_SLUGS_CONFIRMED_404 rather than left here,
    # so they aren't re-probed on every sweep.
    #
    # Board exists but returned zero postings. Not a wrong slug and not
    # worth promoting either -- it would contribute nothing today, but may
    # start posting later, so it stays a candidate rather than being
    # recorded as dead.
    ("greenhouse", "nubank", "Nubank", "BR"),
]

# Confirmed 404 on 2026-07-29 via verify_slugs.py -- actual HTTP responses,
# not guesses. Kept so the same names aren't guessed again next time
# somebody notices coverage is thin in these regions.
#
# Worth understanding rather than writing off: a 404 here almost always
# means the company uses an ATS this project doesn't read yet (Workday,
# SmartRecruiters, Ashby, Teamtailor, SuccessFactors) or runs its own board.
# Several of these are exactly the large European employers that would move
# the map most -- Zalando, Klarna, Spotify, Delivery Hero, UiPath, Bolt.
# Finding their real board is a per-company job: open the careers page,
# watch the Network tab, and add it to the right vendor list.
CANDIDATE_SLUGS_CONFIRMED_404 = {
    "UK": ["revolut", "starlingbank", "checkout", "darktrace"],
    "IE": ["workhuman"],
    "DE": ["zalando"],
    "NL": ["backbase"],
    "SE": ["klarna", "spotify"],
    "DK": ["unity"],
    "ES": ["glovo", "factorial"],
    "LT": ["vinted", "nordsecurity"],
    "EE": ["pipedrive", "bolt"],
    "PL": ["booksy"],
    "CZ": ["productboard"],
    "IN": ["razorpay", "zomato", "browserstack", "phonepe", "zoho"],
    "AU": ["safetyculture"],
    "SG": ["grabtaxi", "seagroup"],
    "JP": ["rakuten"],
    "ID": ["gojek"],
    "CO": ["rappi"],
    "AR": ["mercadolibre"],
    "UY": ["dlocal"],
    "IL": ["wix", "monday"],
    "NG": ["flutterwave", "paystack"],
}

# Employers found by discover_boards.py whose Workday ads name only a legal unit,
# such as "7054-Johnson & Johnson Medical (Suzhou) Ltd.": {tenant: name}.
WORKDAY_NAMES = {
    "athene": "Athene", "ministrybrands": "Ministry Brands", "unioncollege": "Union College",
    "a1group": "A1", "ghr": "Bank of America", "wwecorp": "On Location",
    "abbott": "Abbott", "aero": "The Aerospace Corporation", "aia": "AIA", "airliquidehr": "Air Liquide", "airproducts": "Air Products",
    "allstate": "Allstate", "ameriprise": "Ameriprise Financial", "amgen": "Amgen", "anaheimducks": "OC Vibe", "aptiv": "Aptiv",
    "archgroup": "Arch Capital", "argonne": "Argonne National Laboratory", "assurant": "Assurant", "astrazeneca": "AstraZeneca",
    "asx": "ASX", "athenahealth": "athenahealth", "austal": "Austal", "awg": "Anglian Water", "axiscapital": "AXIS Capital", "axon": "Axon",
    "bah": "Booz Allen Hamilton", "bakerhughes": "Baker Hughes", "bannerhealth": "Banner Health", "barclays": "Barclays",
    "baxter": "Baxter", "bayer": "Bayer", "bbinsurance": "Brown & Brown", "bdo": "BDO", "beigene": "BeOne Medicines",
    "blattner": "Blattner", "blueorigin": "Blue Origin", "bnl": "Brookhaven National Laboratory", "boeing": "Boeing",
    "borgwarner": "BorgWarner", "braunintertec": "Braun Intertec", "bristolmyerssquibb": "Bristol Myers Squibb", "broadcom": "Broadcom",
    "broadridge": "Broadridge", "bydeluxe": "Deluxe Media", "cabotcorp": "Cabot", "caci": "CACI", "carlyle": "Carlyle",
    "catalent": "Catalent", "cba": "Commonwealth Bank of Australia", "cerved": "Cerved", "cfindustries": "CF Industries", "cgg": "Viridien",
    "cgm": "CompuGroup Medical", "chamberlain": "Chamberlain Group", "chenmed": "ChenMed", "ci": "CI Financial", "cigna": "Cigna",
    "circle": "Circle", "cisco": "Cisco", "citi": "Citi", "clarivate": "Clarivate", "clio": "Clio",
    "cloudimperiumgames": "Cloud Imperium Games", "cmegroup": "CME Group", "cochlear": "Cochlear", "cognex": "Cognex",
    "collectorsuniverse": "Collectors", "creditacceptance": "Credit Acceptance", "crowe": "Crowe", "csagroup": "CSA Group",
    "curtisswright": "Curtiss-Wright", "cw": "Cushman & Wakefield", "cyrusone": "CyrusOne", "datev": "DATEV",
    "dayone": "DayOne Data Centers", "debeka": "Debeka", "dedalus": "Dedalus", "demegroup": "DEME", "dentsuaegis": "Dentsu",
    "desjardins": "Desjardins", "diconium": "diconium", "disney": "Disney", "donaldson": "Donaldson", "draper": "Draper",
    "ebi": "Ensign-Bickford", "elekta": "Elekta", "elevancehealth": "Elevance Health", "ellisdon": "EllisDon", "empower": "Empower",
    "enbridge": "Enbridge", "endo": "Endo", "eng": "Engineering Ingegneria Informatica", "entegris": "Entegris", "enzazaden": "Enza Zaden",
    "eset": "ESET", "evercommerce": "EverCommerce", "eversource": "Eversource", "factset": "FactSet", "fedex": "FedEx",
    "fermilab": "Fermilab", "fico": "FICO", "fil": "Fidelity International", "fina": "Deloitte", "finastra": "Finastra", "finra": "FINRA",
    "firstadvantage": "First Advantage", "firstam": "First American", "fis": "FIS", "fiserv": "Fiserv", "flextronics": "Flex",
    "freshfields": "Freshfields", "frostbank": "Frost Bank", "fugro": "Fugro", "gaig": "Great American Insurance", "galderma": "Galderma",
    "gdit": "General Dynamics Information Technology", "generac": "Generac", "generalmotors": "General Motors", "genmills": "General Mills",
    "gentex": "Gentex", "gevernova": "GE Vernova", "gfs": "Gordon Food Service", "globalfoundries": "GlobalFoundries",
    "globalpowercomponents": "Global Power Components", "globe": "Globe Telecom", "globusmedical": "Globus Medical", "google": "Google",
    "graco": "Graco", "greendotcorp": "Green Dot", "gresearch": "G-Research", "guardianlife": "Guardian Life",
    "guardianpharmacy": "Guardian Pharmacy", "haemonetics": "Haemonetics", "haier": "GE Appliances", "harriscomputer": "Harris Computer",
    "hcsc": "HCSC", "healthfirst": "Healthfirst", "hhmi": "Howard Hughes Medical Institute", "hillenbrand": "Hillenbrand",
    "hitachi": "Hitachi", "hkex": "HKEX", "hntb": "HNTB", "holmanautogroup": "Holman", "hpinc": "Helmerich & Payne", "humana": "Humana",
    "hysteryale": "Hyster-Yale", "ia": "iA Financial", "iberdrola": "Iberdrola", "ig": "IG Group", "iko": "IKO", "infobip": "Infobip",
    "ing": "ING", "intactfc": "Intact Financial", "jbtm": "JBT Marel", "jdpa": "J.D. Power", "jj": "Johnson & Johnson",
    "jnj": "Johnson & Johnson", "johnsonelectric": "Johnson Electric", "jsrglobal": "JSR", "kbr": "KBR", "kcura": "Relativity",
    "kemper": "Kemper", "kla": "KLA", "kone": "KONE", "kruger": "Kruger", "latticesemi": "Lattice Semiconductor",
    "lbg": "Lloyds Banking Group", "leidos": "Leidos", "lilly": "Eli Lilly", "litera": "Litera", "littelfuse": "Littelfuse",
    "lnw": "Light & Wonder", "lonza": "Lonza", "manulife": "Manulife", "marmon": "Marmon", "massmutual": "MassMutual", "mavenir": "Mavenir",
    "mccneb": "Metropolitan Community College", "mckesson": "McKesson", "mdlz": "Mondelez", "mfs": "MFS Investment Management",
    "michelinhr": "Michelin", "micron": "Micron", "millerknoll": "MillerKnoll", "mimecast": "Mimecast",
    "mitsubishichemicalgroup": "Mitsubishi Chemical", "mizuho": "Mizuho", "momentive": "Momentive", "moog": "Moog", "mosaic": "Mosaic",
    "motorolasolutions": "Motorola Solutions", "movadogroup": "Movado", "ms": "Morgan Stanley", "msd": "MSD",
    "msk": "Memorial Sloan Kettering", "mtb": "M&T Bank", "mufgub": "MUFG", "multimatic": "Multimatic", "munters": "Munters",
    "nab": "National Australia Bank", "nascar": "NASCAR", "nationwide": "Nationwide", "nature": "The Nature Conservancy",
    "nb": "Neuberger Berman", "ncr": "NCR Voyix", "nelnet": "Nelnet", "neosoft": "Néosoft", "ngc": "Northrop Grumman", "nidec": "Nidec",
    "nike": "Nike", "nngroup": "NN Group", "northmark": "NorthMark", "nttlimited": "NTT DATA", "omers": "OMERS", "omnissa": "Omnissa",
    "oneok": "ONEOK", "oregonstate": "Oregon State University", "oshkoshcorporation": "Oshkosh", "ouryahoo": "Yahoo", "oxychem": "OxyChem",
    "pacelabs": "Pace Analytical", "pacificlife": "Pacific Life", "pbfenergy": "PBF Energy", "pentair": "Pentair", "pg": "Procter & Gamble",
    "pierrefabre": "Pierre Fabre", "pimco": "PIMCO", "piramalpharma": "Piramal Pharma", "polaris": "Polaris", "priceline": "Priceline",
    "primerica": "Primerica", "pru": "Prudential", "prysmiangroup": "Prysmian", "ptc": "PTC", "pwc": "PwC",
    "qtsdatacenters": "QTS Data Centers", "qualys": "Qualys", "rakuten": "Rakuten", "ratp": "RATP", "rbc": "RBC",
    "regalrexnord": "Regal Rexnord", "relx": "RELX", "remitly": "Remitly", "rgare": "RGA", "riministreet": "Rimini Street",
    "ringcentral": "RingCentral", "rituals": "Rituals", "roberthalf": "Robert Half", "rocket": "Rocket Software", "saabgroup": "Saab",
    "saabusa": "Saab", "salesforce": "Salesforce", "sbasite": "SBA Communications", "sec": "Samsung Electronics", "semtech": "Semtech",
    "sensata": "Sensata Technologies", "situsamc": "SitusAMC", "sky": "Sky", "snapchat": "Snap", "sok": "S Group",
    "son": "State of Nebraska", "sonyglobal": "Sony", "starfish": "Torch Technologies", "starrcompanies": "Starr",
    "statestreet": "State Street", "steeleurope": "thyssenkrupp Steel Europe", "stjude": "St. Jude Children's Research Hospital",
    "stvinc": "STV", "surbanajurong": "Surbana Jurong", "swift": "SWIFT", "synechron": "Synechron", "synnex": "TD SYNNEX",
    "tamus": "Texas A&M University System", "tarkett": "Tarkett", "td": "TD Bank", "tdwilliamson": "T.D. Williamson",
    "teamsystem": "TeamSystem", "tel": "Tokyo Electron", "teliacompany": "Telia", "tencent": "Tencent",
    "theclearinghouse": "The Clearing House", "thehartford": "The Hartford", "thrivent": "Thrivent", "tigerbrands": "Tiger Brands",
    "tmx": "TMX Group", "toyota": "Toyota", "tp": "TP ICAP", "tranetechnologies": "Trane Technologies", "travelers": "Travelers",
    "trellix": "Trellix", "trumpf": "TRUMPF", "tsys": "TSYS", "tt": "Thornton Tomasetti", "ttc": "Toro", "tti": "TTI",
    "tutorperini": "Tutor Perini", "uasys": "University of Arkansas System", "unitedliving": "United Living", "unitytech": "Unity",
    "uobgroup": "UOB", "uofl": "University of Louisville", "upenn": "University of Pennsylvania", "usaa": "USAA", "usbank": "U.S. Bank",
    "valeo": "Valeo", "vanguard": "Vanguard", "veoliauki": "Veolia", "veralto": "Veralto", "verily": "Verily", "vermeer": "Vermeer",
    "weir": "Weir", "wellington": "Wellington Management", "westernunion": "Western Union", "wgu": "Western Governors University",
    "wiley": "Wiley", "williams": "Williams", "woodward": "Woodward", "wpi": "Worcester Polytechnic Institute", "xboxgaming": "Activision",
    "xcelenergy": "Xcel Energy", "younglife": "Young Life", "zebra": "Zebra Technologies", "zillow": "Zillow", "zoom": "Zoom",
}

# Career sites on SAP SuccessFactors that publish a feed (successfactors_fetcher.py), confirmed 2026-12-25.
SUCCESSFACTORS_SITES = {
    "career.skf.com": "SKF", "careers.agfa.com": "Agfa", "careers.andritz.com": "ANDRITZ",
    "careers.anz.com": "ANZ", "careers.aps.com": "Arizona Public Service", "careers.asianpaints.com": "Asian Paints",
    "careers.astellas.com": "Astellas", "careers.avaya.com": "Avaya", "careers.bauschhealth.com": "Bausch Health",
    "careers.belden.com": "Belden", "careers.bhp.com": "BHP", "careers.canyon.com": "Canyon",
    "careers.capgemini.com": "Capgemini", "careers.carlsberg.com": "Carlsberg", "careers.coats.com": "Coats",
    "careers.coloplast.com": "Coloplast", "careers.coty.com": "Coty", "careers.daiichisankyo.com": "Daiichi Sankyo",
    "careers.dangote.com": "Dangote", "careers.demant.com": "Demant", 
    "careers.edag.com": "EDAG", "careers.emergentbiosolutions.com": "Emergent BioSolutions", "careers.exemplis.com": "Exemplis",
    "careers.ey.com": "EY", "careers.faurecia.com": "Faurecia", "careers.femsa.com": "FEMSA",
    "careers.gates.com": "Gates", "careers.gedeonrichter.com": "Gedeon Richter", "careers.guerbet.com": "Guerbet",
    "careers.hcltech.com": "HCLTech", "careers.hubbell.com": "Hubbell", "careers.jetblue.com": "JetBlue",
    "careers.joysonsafety.com": "Joyson Safety", "careers.lyondellbasell.com": "LyondellBasell", "careers.mahle.com": "MAHLE",
    "careers.metso.com": "Metso", "careers.milliken.com": "Milliken", "careers.nec.com": "NEC",
    "careers.nemak.com": "Nemak", "careers.nibco.com": "NIBCO", "careers.nitto.com": "Nitto",
    "careers.nordea.com": "Nordea", "careers.norwegian.com": "Norwegian Air", "careers.novonordisk.com": "Novo Nordisk",
    "careers.omv.com": "OMV", "careers.opmobility.com": "OPmobility", "careers.owenscorning.com": "Owens Corning",
    "careers.paramount.com": "Paramount", "careers.pge.com": "PG&E", "careers.phillips66.com": "Phillips 66",
    "careers.pwc.com": "PwC Middle East", "careers.rhimagnesita.com": "RHI Magnesita", "careers.sappi.com": "Sappi",
    "careers.senecafoods.com": "Seneca Foods", "careers.singaporeair.com": "Singapore Airlines", "careers.skychefs.com": "LSG Sky Chefs",
    "careers.southwire.com": "Southwire", "careers.stericycle.com": "Stericycle", "careers.sunpharma.com": "Sun Pharma",
    "careers.swissre.com": "Swiss Re", "careers.syensqo.com": "Syensqo", "careers.technipfmc.com": "TechnipFMC",
    "careers.teleflex.com": "Teleflex", "careers.telus.com": "TELUS", "careers.trulieve.com": "Trulieve",
    "careers.underarmour.com": "Under Armour", "careers.univarsolutions.com": "Univar", "careers.vestas.com": "Vestas",
    "careers.vistra.com": "Vistra", "careers.wipro.com": "Wipro", "careers.wizzair.com": "Wizz Air",
    "careers.yazaki.com": "Yazaki", "jobs.aecon.com": "Aecon", "jobs.aosmith.com": "A. O. Smith",
    "jobs.arauco.com": "Arauco", "jobs.avianca.com": "Avianca", "jobs.ball.com": "Ball",
    "jobs.bauermedia.com": "Bauer Media", "jobs.bekaert.com": "Bekaert", "jobs.biontech.com": "BioNTech",
    "jobs.bombardier.com": "Bombardier", "jobs.bonduelle.com": "Bonduelle", "jobs.cargill.com": "Cargill",
    "jobs.cemex.com": "CEMEX", "jobs.dana.com": "Dana", "jobs.danfoss.com": "Danfoss",
    "jobs.dawnfoods.com": "Dawn Foods", "jobs.domtar.com": "Domtar", "jobs.doosan.com": "Doosan",
    "jobs.dormakaba.com": "dormakaba", "jobs.dsv.com": "DSV", "jobs.engie.com": "ENGIE",
    "jobs.excelitas.com": "Excelitas", "jobs.ferrari.com": "Ferrari", "jobs.festo.com": "Festo",
    "jobs.fortum.com": "Fortum", "jobs.gerdau.com": "Gerdau", "jobs.gestamp.com": "Gestamp",
    "jobs.grainger.com": "Grainger", "jobs.grundfos.com": "Grundfos", "jobs.gxo.com": "GXO",
    "jobs.hydro.com": "Hydro", "jobs.indoramaventures.com": "Indorama Ventures", "jobs.jti.com": "JTI",
    "jobs.kennametal.com": "Kennametal", "jobs.kongsbergautomotive.com": "Kongsberg Automotive", "jobs.l3harris.com": "L3Harris",
    "jobs.lear.com": "Lear", "jobs.lemken.com": "LEMKEN", "jobs.lionsgate.com": "Lionsgate",
    "jobs.marelli.com": "Marelli", "jobs.mcdonalds.com": "McDonald's", "jobs.mosca.com": "Mosca",
    "jobs.neovialogistics.com": "Neovia Logistics", "jobs.neste.com": "Neste", 
    "jobs.newellbrands.com": "Newell Brands", "jobs.nkt.com": "NKT", "jobs.nscorp.com": "Norfolk Southern",
    "jobs.nucor.com": "Nucor", "jobs.nutrien.com": "Nutrien", "jobs.oxea.com": "OQ Chemicals",
    "jobs.peabodyenergy.com": "Peabody Energy", "jobs.pirelli.com": "Pirelli", "jobs.ryanair.com": "Ryanair",
    "jobs.sasol.com": "Sasol", "jobs.sca.com": "Svenska Cellulosa (SCA)", "jobs.scania.com": "Scania",
    "jobs.schaeffler.com": "Schaeffler", "jobs.servier.com": "Servier", "jobs.sick.com": "SICK",
    "jobs.standardchartered.com": "Standard Chartered", "jobs.tdcx.com": "TDCX",
    "jobs.teck.com": "Teck", "jobs.telefonica.com": "Telefónica", "jobs.tenneco.com": "Tenneco",
    "jobs.venturafoods.com": "Ventura Foods", "jobs.verallia.com": "Verallia", "jobs.volvocars.com": "Volvo Cars",
    "jobs.volvogroup.com": "Volvo Group", "jobs.witzenmann.com": "Witzenmann", "jobs.yara.com": "Yara",
    "jobs.zf.com": "ZF",
}
