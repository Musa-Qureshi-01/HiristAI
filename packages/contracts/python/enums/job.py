"""Job-related enumerations shared across HiristAI services."""

from enum import StrEnum


class JobType(StrEnum):
    """Employment type for a job listing."""

    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    FREELANCE = "freelance"
    INTERNSHIP = "internship"


class RemoteType(StrEnum):
    """Remote work arrangement for a job listing."""

    REMOTE = "remote"
    """Fully remote; no office presence required."""

    HYBRID = "hybrid"
    """Mix of remote and in-office work."""

    ONSITE = "onsite"
    """Fully on-site at employer's location."""

    FLEXIBLE = "flexible"
    """Employer is open to negotiation on remote arrangements."""


class ExperienceLevel(StrEnum):
    """Seniority / experience level targeted by a job listing."""

    INTERNSHIP = "internship"
    ENTRY = "entry"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    PRINCIPAL = "principal"
    STAFF = "staff"
    DIRECTOR = "director"
    VP = "vp"
    C_LEVEL = "c_level"
