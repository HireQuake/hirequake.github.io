"""
Which technologies a job ad names.

Read from the title and the full text when an ad is downloaded; only the names
are stored, never the text. A skill in an ad is not always required for the
job: companies also list what they use.

Words that are also plain English ("Go", "R", "Swift", "Spring", "Spark") count
only as written by a programmer: with the right capitals and next to another
technology or a word like "in" or "using".
"""
import html
import re

# name -> spellings, matched as whole words in any case
_PLAIN = {
    "Python": "python", "Java": "java", "JavaScript": "javascript|ecmascript", "TypeScript": "typescript",
    "C++": r"c\+\+|cpp", "C#": r"c#|c-sharp", ".NET": r"\.net|dotnet|asp\.net", "Go": "golang", "Rust": "rustlang",
    "Ruby": "ruby", "Rails": r"ruby on rails|rails (?:developer|engineer|framework|backend|app|api|monolith)s?", "PHP": "php", "Laravel": "laravel", "Kotlin": "kotlin", "Scala": "scala",
    "Elixir": "elixir", "Erlang": "erlang", "Haskell": "haskell", "Clojure": "clojure", "Perl": "perl", "MATLAB": "matlab",
    "Bash": r"bash|shell script(?:s|ing)?", "PowerShell": "powershell", "COBOL": "cobol", "Solidity": "solidity",
    "SQL": r"sql|t-sql|pl/sql", "GraphQL": "graphql", "Swift": "swiftui", "Objective-C": "objective-c", "Dart": "dart",
    "React": r"react\.?js", "React Native": "react[ -]native", "Angular": r"angular(?:\.?js)?", "Vue": r"vue(?:\.?js)?",
    "Svelte": "svelte(?:kit)?", "Next.js": r"next\.?js", "Node.js": r"node\.?js", "NestJS": r"nest\.?js",
    "Django": "django", "Flask": "flask", "FastAPI": "fastapi", "Spring": r"spring[ -]?boot|spring framework",
    "Flutter": "flutter", "Android": "android", "iOS": "ios", "Unity": "unity3d", "Unreal": "unreal(?: engine)?",
    "HTML/CSS": r"html5?|css3?|sass|scss", "Tailwind": "tailwind(?: ?css)?",
    "AWS": r"aws|amazon web services", "Azure": "azure", "Google Cloud": r"gcp|google cloud(?: platform)?",
    "Kubernetes": r"kubernetes|k8s", "Docker": "docker", "Terraform": "terraform", "Ansible": "ansible", "Helm": "helm charts?",
    "Jenkins": "jenkins", "GitHub Actions": "github actions", "GitLab CI": r"gitlab[ -]ci(?:/cd)?", "Argo CD": r"argo ?cd",
    "CI/CD": r"ci ?/ ?cd", "Linux": "linux", "Windows Server": "windows server", "VMware": "vmware",
    "Prometheus": "prometheus", "Grafana": "grafana", "Datadog": "datadog", "Splunk": "splunk", "Elasticsearch": r"elastic ?search|opensearch",
    "PostgreSQL": r"postgres(?:ql)?", "MySQL": r"mysql|mariadb", "SQL Server": r"sql server|mssql", "Oracle": r"oracle (?:db|database)",
    "MongoDB": "mongodb", "Redis": "redis", "Cassandra": "cassandra", "DynamoDB": "dynamodb", "ClickHouse": "clickhouse",
    "Snowflake": "snowflake", "Databricks": "databricks", "BigQuery": "bigquery", "Redshift": "redshift", "dbt": "dbt",
    "Airflow": "airflow", "Kafka": "kafka", "RabbitMQ": "rabbitmq", "Spark": r"pyspark|apache spark|spark sql",
    "Flink": "flink", "Hadoop": "hadoop", "Tableau": "tableau", "Power BI": r"power ?bi", "Looker": "looker",
    "PyTorch": "pytorch", "TensorFlow": "tensorflow", "JAX": "jax", "scikit-learn": r"scikit-learn|sklearn", "pandas": "pandas",
    "NumPy": "numpy", "LangChain": r"langchain|langgraph", "Hugging Face": r"hugging ?face", "CUDA": "cuda",
    "LLM": r"llms?|large language models?", "Machine learning": r"machine learning|deep learning", "Computer vision": "computer vision",
    "NLP": r"nlp|natural language processing",
    "SAP": r"sap(?: s/4 ?hana| hana)?|abap", "Salesforce": "salesforce", "ServiceNow": "servicenow", "Jira": "jira", "Figma": "figma",
    "Selenium": "selenium", "Cypress": r"cypress(?:\.io)?", "Playwright": "playwright",
    "Verilog": r"(?:system ?)?verilog", "VHDL": "vhdl", "FPGA": "fpgas?", "ROS": r"ros ?2", "PLC": (r"plcs|plc[ -](?:program\w*|engineers?|technicians?|logic|controls?|software|automation)|programmable logic controllers?|"
        r"plc ?(?:/|,|and|&|or) ?(?:scada|hmi)|scada ?(?:/|,|and|&|or) ?plc|hmi ?(?:/|,|and|&|or) ?plc|siemens plc|bradley plc"), "AUTOSAR": "autosar",
    "Embedded": r"embedded (?:c|software|systems|linux)|inbyggda system", "gRPC": "grpc", "Microservices": r"micro-?services?",
    "SIEM": "siem", "Penetration testing": r"penetration test(?:ing|s|er)?|pentest(?:ing|s|er)?",
}
# name -> pattern in the exact case; {near} means "a technology or a list next to it"
_CASED = {
    "React": r"React(?! (?:to|quickly|fast|swiftly|promptly|when|as|in real)\b)", "Swift": "Swift", "Rust": "Rust", "Unity": "Unity",
    "Go": "Go", "R": "R", "C": "C", "Spark": "Spark", "Spring": "Spring", "Helm": "Helm", "ROS": "ROS",
    "Rails": "Rails",
}
_NEEDS_COMPANY = {"Rails", "Go", "R", "C", "Spark", "Spring", "Swift", "Unity", "Helm"}

_EDGE_L, _EDGE_R = r"(?<![\w.+#-])", r"(?![\w+#]|\.\w|-\w)"


def _anchors(pattern):
    """
    Letters each spelling starts with: "postgres(?:ql)?" -> "postgres". Looking
    for them first is ten times faster than trying 110 patterns on every text.
    """
    for spelling in re.split(r"\|(?![^(]*\))", pattern):
        plain = re.sub(r"\(\?:[^)]*\)\?", "", spelling).replace("\\", "")
        yield re.match(r"[^\w]*(\w+?)(?=\w\?|\W|$)", plain)[1]


_SPELLINGS = [(name, tuple(_anchors(p)), re.compile(f"{_EDGE_L}(?:{p}){_EDGE_R}")) for name, p in _PLAIN.items()]
_ALL_CASED = re.compile(r"\b(?<![\w.+#&-])(?=[A-Z])(?:" + "|".join(f"(?P<c{i}>{p})" for i, p in enumerate(_CASED.values())) + r")(?![\w+#&]|\.\w|-\w| ?& ?\w)")
_CASED_NAMES = list(_CASED)

_JOINT = r"\s*(?:,|/|;|\||\(|\)|•|\bor\b|\band\b|\bund\b|\boch\b|\bou\b|&)+\s*(?:(?:or|and|und|och|ou)\s+)?"
_KNOWN = (r"(?:python|java|javascript|typescript|c\+\+|c#|c|\.net|go|golang|rust|ruby|php|kotlin|scala|swift|sql|r|sas|stata|matlab|julia|"
          r"node(?:\.?js)?|react|spark|hadoop|kafka|flink|airflow|hive|databricks|spring(?: ?boot)?|hibernate|docker|kubernetes|terraform|"
          r"unreal|objective-c|elixir|perl|bash|shell|zig|haskell|pytorch|tensorflow|android|ios|linux|aws|gcp|azure|argo ?cd|helm|unity|godot|rails|django|postgres(?:ql)?|flask|vue|angular)")
_BEFORE = re.compile(rf"(?:\b{_KNOWN}|(?<=[+#])){_JOINT}$", re.I)
_BEFORE_WORD = re.compile(r"\b(?:in|with|using|like|e\.g\.,?|language|languages:?|knowledge of|experience in|apache|senior|backend|på|med)\s*[:(]?\s*$", re.I)
_AFTER = re.compile(rf"^{_JOINT}{_KNOWN}(?![\w])", re.I)
_AFTER_WORD = re.compile(r"^\s*(?:developers?|engineers?|programming|language|programmer|utvecklare|entwickler|backend|services?|codebase|MVC|Security|Streaming|Cloud)\b")
# "in C" and "with R" are safe; "in Spring" and "with Unity" are not.
_ENGLISH = {"Spring", "Unity", "Helm", "Spark"}


# "Cisco IOS XE" runs routers. In capitals only next to its sibling or a role.
_APPLE = re.compile(r"(?<!Cisco )\b(?:iOS|ios)\b(?![- ]?X[ER]\b)|\bIOS\W{1,3}(?:and |or )?(?:Android|Swift)|"
                    r"(?:Android|Swift)\W{1,3}(?:and |or )?IOS\b|(?<!Cisco )\bIOS (?i:app|developer|engineer|mobile)")


def _is_technology(name, text, start, end):
    before, after = text[max(0, start - 40):start], text[end:end + 40]
    if before.endswith("(") and after.startswith(")") and name != "C":
        return True         # "Backend Engineer (Go)"
    if _BEFORE.search(before) or _AFTER.match(after) or _AFTER_WORD.match(after):
        return True
    return name not in _ENGLISH and bool(_BEFORE_WORD.search(before))


def plain_text(markup):
    """Text of an HTML fragment. Greenhouse escapes it once more."""
    text = markup or ""
    if "&lt;" in text:
        text = html.unescape(text)
    return html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</(li|p|div|h\d)>|<br ?/?>", " ; ", text)))


def extract(title, *texts):
    """The skills named, sorted, as one string: "AWS|Go|Python". Empty when none are."""
    text = " ; ".join(t for t in (title, *texts) if t)
    lower = text.lower()
    found = {name for name, anchors, rule in _SPELLINGS if any(a in lower for a in anchors) and rule.search(lower)}
    for m in _ALL_CASED.finditer(text):
        name = _CASED_NAMES[int(m.lastgroup[1:])]
        if name not in found and (name not in _NEEDS_COMPANY or _is_technology(name, text, m.start(), m.end())):
            found.add(name)
    if "iOS" in found and not _APPLE.search(text):
        found.discard("iOS")
    if "React Native" in found and not re.search(r"\bReact(?:\.?js)?\b(?! ?-?Native)", text, re.I):
        found.discard("React")
    return "|".join(sorted(found, key=str.lower))


SKILLS = sorted({*_PLAIN, *_CASED}, key=str.lower)
