"""Resume tasks package."""
from app.tasks.resume.tasks import generate_resume_pdf, parse_resume_file

__all__ = ["parse_resume_file", "generate_resume_pdf"]
