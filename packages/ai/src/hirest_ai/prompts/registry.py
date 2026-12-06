"""YAML-backed versioned prompt registry."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import AliasChoices, BaseModel, Field

_DEFAULT_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


class PromptTemplate(BaseModel):
    """A versioned prompt template with system and user instructions."""

    id: str
    version: str
    recommended_tier: str = Field(default="fast", validation_alias=AliasChoices("recommended_tier", "tier"))
    system_prompt: str
    user_template: str = Field(validation_alias=AliasChoices("user_template", "user_prompt_template"))

    def render(self, **variables: object) -> str:
        """Render the user template with required variables."""
        try:
            return self.user_template.format(**variables)
        except KeyError as exc:
            raise ValueError(
                f"Missing template variable {exc} for prompt '{self.id}:{self.version}'."
            ) from exc


class PromptRegistry:
    """Loads and resolves versioned prompt templates from disk."""

    def __init__(self, templates_dir: Path | None = None) -> None:
        self._templates_dir = templates_dir or _DEFAULT_TEMPLATES_DIR
        self._cache: dict[tuple[str, str], PromptTemplate] = {}
        self._load_all()

    @classmethod
    def default(cls) -> PromptRegistry:
        """Return a registry loaded from the built-in templates directory."""
        return cls(_DEFAULT_TEMPLATES_DIR)

    def _load_all(self) -> None:
        if not self._templates_dir.exists():
            return
        for path in sorted(self._templates_dir.glob("*.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            template = PromptTemplate.model_validate(data)
            self._cache[(template.id, template.version)] = template

    def get(self, prompt_id: str, version: str) -> PromptTemplate:
        """Fetch a prompt template by ID and version."""
        key = (prompt_id, version)
        if key not in self._cache:
            raise KeyError(f"Prompt template '{prompt_id}:{version}' not found.")
        return self._cache[key]

    def list_ids(self) -> list[tuple[str, str]]:
        """Return all registered (id, version) pairs."""
        return sorted(self._cache.keys())
