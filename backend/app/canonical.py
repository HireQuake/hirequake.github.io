"""
Lightweight company-name canonicalization.

The gap this closes: three ingestion sources name the same company
differently. Greenhouse/Lever fetchers used to store the raw board *slug*
("snowflakecomputing", "scaleai") as the company name -- not even a real
display name. WARN CSV exports carry full legal names ("Meta Platforms,
Inc.", "Cisco Systems"). GDELT matching uses short display names ("Meta",
"Cisco") from LAYOFF_WATCH_COMPANIES. Without normalization, `/api/companies`
would treat "snowflakecomputing", "Meta Platforms, Inc.", and "Meta" as three
(or more) unrelated companies instead of recognizing overlap.

This is intentionally a heuristic, not a real entity-resolution system: it
strips common corporate suffixes and known slug artifacts, nothing more. A
company whose real short name legitimately ends in one of these words (rare,
but possible) would get over-stripped. Good enough for a pet project; a
proper fix would be a company alias/canonical-ID table once this needs to
be authoritative.
"""
import re

# Order matters: longer/more specific phrases first, so "Inc." doesn't get
# stripped before ", Inc." is tried as a whole (avoids a dangling comma).
_SUFFIXES = [
    "incorporated", "corporation", "technologies", "enterprises",
    "holdings", "platforms", "solutions", "systems", "company",
    "group", "corp.", "corp", "inc.", "inc", "llc", "ltd.", "ltd", "co.",
]

_SUFFIX_PATTERN = re.compile(
    r"[,\s]+(?:" + "|".join(re.escape(s) for s in _SUFFIXES) + r")\.?\s*$",
    re.IGNORECASE,
)


def canonicalize_company(raw: str, max_strips: int = 3) -> str:
    """
    "Meta Platforms, Inc."  -> "Meta"
    "Cisco Systems"         -> "Cisco"
    "Intel Corporation"     -> "Intel"
    "Salesforce, Inc."      -> "Salesforce"
    "Anthropic"             -> "Anthropic"   (no-op, nothing to strip)

    Strips at most `max_strips` trailing suffixes (handles compound cases
    like "Meta Platforms, Inc." needing two passes: ", Inc." then
    " Platforms") without looping forever on a name that just happens to be
    short after one pass.
    """
    if not raw:
        return raw
    name = raw.strip()
    for _ in range(max_strips):
        stripped = _SUFFIX_PATTERN.sub("", name).strip()
        if stripped == name or not stripped:
            break
        name = stripped
    return name


# One employer under several names, checked by hand: its boards carry the same
# ads, or the name only adds a country or a legal form. Other capitals alone
# prove nothing: CARTA and Carta, EON and Eon are different companies.
_ALIASES = {
    "Academic Work Sweden AB": ["ACADEMIC WORK SWEDEN AB"], "ABM": ["ABM UK"], "Agil Arbetskraft": ["Agil arbetskraft Sverige GF AB"],
    "Alleima": ["Alleima AB"], "Allwyn": ["Allwyn UK"], "AlphaSense": ["AlphaSense India"],
    "Artefact": ["Artefact North America", "LinkedIn Job Wrapping", "Welcome to the Jungle"],      # boards that feed other sites
    "Astek Sweden AB": ["ASTEK SWEDEN AB"], "Atoms": ["ATOMS"], "Axis Communications": ["Axis Communications Aktiebolag"],
    "Azerconnect": ["AzerConnect"], "Blenheim Chalcot": ["Blenheim Chalcot India"], "Charlie Health": ["Charlie Health Engineering, Product & Design"],
    "Cisco": ["CISCO"], "Cobblestone Energy": ["Cobblestone Energy.", "Cobblestone Energy`"], "CoreWeave": ["CoreWeave Europe"],
    "Decathlon Digital": ["Decathlon Digital EN", "Decathlon Digital FR"], "Definitive Healthcare": ["Definitive Healthcare, India", "Definitive Healthcare, US"],
    "DoorDash": ["DoorDash USA", "DoorDash India", "DoorDash Canada"], "Elastic": ["Referral Board"], "Episode Six": ["Episode Six US"],
    "Ericsson": ["ERICSSON", "Ericsson AB"], "Etraveli": ["Etraveli Group AB"], "Filed": ["Filed AB"], "Flender": ["Flender GmbH"], "Forvia": ["Faurecia"],
    "Fresenius Kabi": ["Fresenius Kabi AB"], "Grupo Moura": ["Grupomoura"], "Guerbet": ["GUERBET"], "Hacksaw Studios": ["Hacksaw Studios AB"],
    "Huawei": ["Huawei Technologies Canada", "Huawei Japan", "Huawei Europe", "Huawei Sweden"], "Ingrid Capacity": ["Ingrid Capacity AB"],
    "Insurity": ["Insurity India"], "Ipsos": ["IPSOS"], "Kandou AI": ["KandouAI"], "KRAFTON": ["KRAFTON INDIA"], "Legora": ["Legora AB"], "Loka": ["Loka®"],
    "LTK": ["LTK USA", "LTK UK"], "Lyten": ["Lyten AB"], "Manabie": ["Manabie Japan"], "Microsoft": ["MICROSOFT"], "Modulai": ["Modulai AB"],
    "monday.com": ["Monday.com"], "Nexer": ["Nexer AB"], "Nexer Infrastructure": ["Nexer Infrastructure AB"], "Nordea": ["Nordea Bank Abp, filial i Sverige"],
    "NVIDIA": ["Nvidia"], "Ogilvy": ["Ogilvy UK"], "PHENOGY": ["PHENOGY Europe"], "Precisely": ["Precisely International", "Precisely US"],
    "Sierra": ["Sierra Japan"], "Skydweller": ["Skydweller US"], "Snowprint Studios": ["Snowprint Studios AB"], "Snyk": ["Snyk, Inc.(USA)"],
    "Softhouse": ["Softhouse Nordic AB"], "Stats Perform": ["STATS Perform"], "Takealot": ["takealot.com"], "Tandem Health": ["Tandem Health AB"],
    "TP-Link": ["TP-Link Deutschland"], "Truecaller": ["Truecaller AB"], "Vivicta": ["Vivicta AB"], "WSP": ["WSP France"], "Xometry": ["Xometry Europe"],
}
ALIASES = {other: name for name, others in _ALIASES.items() for other in others}


def known_as(name):
    """The name under which this employer is stored."""
    return ALIASES.get(name, name)
