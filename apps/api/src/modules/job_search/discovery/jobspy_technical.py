"""Classify positive technical and engineering-degree evidence in JobSpy rows."""

import re
from typing import Literal

from ..providers.contracts import RawJobPosting
from .company_classification import role_category

TECHNICAL_TITLE = re.compile(
    r"\b(?:developers?|programmers?|engineering|engineers?|sde|sdet|devops|sre|"
    r"data (?:analyst|scientist|science|engineering)|machine learning|cyber\s*security|"
    r"(?:systems?|network|database|cloud|linux|sap) (?:admin\w*|analyst|specialist)|"
    r"qa|quality assurance|software test\w*|technical support|robotics|"
    r"electronics|vlsi|firmware|embedded|telecom|cad|bim|gis|technicians?|"
    r"(?:web|software|cloud|solutions?|technical|enterprise) architect|"
    r"(?:it|desktop|help ?desk|service desk|application|infrastructure) support|"
    r"(?:help ?desk|service desk) (?:analyst|specialist)|"
    r"(?:soc|security operations|bi|business intelligence) (?:analyst|specialist)|"
    r"(?:network|systems?|security|database|cloud|linux|it|salesforce|servicenow) admin\w*|"
    r"(?:cnc|vmc|plc) (?:operator|machinist|programmer)|"
    r"(?:field service|industrial maintenance|instrumentation|automation) (?:specialist|technologist)|"
    r"(?:continuous integration|quality control) (?:specialist|inspector))\b",
    re.IGNORECASE,
)
NON_TECHNICAL_TITLE = re.compile(
    r"\b(?:sales|marketing|recruit\w*|talent acquisition|human resources|business development|"
    r"real estate|content writer|account executive)\b",
    re.IGNORECASE,
)
PRODUCTION_TITLE = re.compile(
    r"\b(?:production|manufacturing|maintenance|plant)\s+"
    r"(?:supervisor|incharge|in charge|lead|specialist)\b", re.IGNORECASE,
)
TECHNICAL_PRODUCTION_DUTIES = re.compile(
    r"\b(?:troubleshoot\w*|program\w*|calibrat\w*|configur\w*|repair\w*|set\s*up)\b"
    r"[^.!?\n]{0,65}\b(?:cnc|vmc|plc|scada|robot\w*|machinery|instrumentation|"
    r"electrical panels?|industrial equipment|control systems?)\b", re.IGNORECASE,
)
ENGINEERING_DEGREE = re.compile(
    r"\b(?:b[.\s-]*tech\b|b\s*\.\s*e\b|"
    r"(?-i:BE)\b|bachelor(?:[’']s|s)?(?: degree)?\s+(?:in|of)\s+"
    r"(?:(?:\w+\s+){0,4}engineering|technology|computer science))",
    re.IGNORECASE,
)
OPTIONAL_DEGREE = re.compile(
    r"\b(?:preferred|desirable|nice to have|not (?:required|mandatory)|no degree required|"
    r"degree (?:is )?optional)\b", re.IGNORECASE,
)
DEGREE_CONTEXT = re.compile(
    r"\b(?:qualifications?|eligibility|education|degree|required|mandatory|must|minimum|"
    r"candidates?|graduate|completed|holders?|bachelor)\b", re.IGNORECASE,
)


def technical_degree_requirement(
    posting: RawJobPosting,
) -> Literal["btech_or_equivalent_listed", "unknown"] | None:
    """Return the degree evidence for a technical listing, or None for other roles."""
    title = " ".join(re.sub(r"[^\w]+", " ", posting.title).split())
    if NON_TECHNICAL_TITLE.search(title):
        return None
    description = re.sub(r"<[^>]*>", "\n", posting.description_html_or_text)
    if not (
        role_category(title) == "technical"
        or TECHNICAL_TITLE.search(title)
        or (PRODUCTION_TITLE.search(title) and TECHNICAL_PRODUCTION_DUTIES.search(description))
    ):
        return None
    for line in re.split(r"[\n;]+", description):
        match = ENGINEERING_DEGREE.search(line)
        if match is None or OPTIONAL_DEGREE.search(line):
            continue
        prefix = line[:match.start()].strip(" \t#*-•")
        if not prefix or DEGREE_CONTEXT.search(line):
            return "btech_or_equivalent_listed"
    return "unknown"
