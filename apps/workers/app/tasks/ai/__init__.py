"""AI tasks package."""
from app.tasks.ai.tasks import (
    analyze_job_description,
    generate_cover_letter,
    generate_resume_tailoring,
)

__all__ = ["generate_resume_tailoring", "generate_cover_letter", "analyze_job_description"]
