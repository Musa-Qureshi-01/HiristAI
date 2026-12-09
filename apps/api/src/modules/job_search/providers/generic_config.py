"""Declarative, bounded configuration for public employer listing pages."""

import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

GENERIC_PROVIDER = "generic_career"
SELECTOR = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.# -]{1,120}$")]
PATH = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}(\.[a-zA-Z0-9_-]{1,64}){0,7}$")]
_OBJECT_PATH = re.compile(r"[a-zA-Z0-9_-]{1,64}(?:\.[a-zA-Z0-9_-]{1,64}){0,7}")
_CSS_COMPOUND = re.compile(r"(?:[a-zA-Z][a-zA-Z0-9-]*)?(?:[.#][a-zA-Z_][a-zA-Z0-9_-]*)*")


class Strategy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["xhr", "jsonld", "html", "browser"]
    path: str | None = Field(default=None, max_length=500)
    items: PATH | None = None
    rows: SELECTOR | None = None
    title: SELECTOR | None = None
    url: SELECTOR | None = None
    location: SELECTOR | None = None
    description: SELECTOR | None = None
    total: SELECTOR
    next_page: SELECTOR | None = None

    @model_validator(mode="after")
    def check_strategy(self):
        if self.path:
            parts = urlsplit(self.path)
            if not self.path.startswith("/") or self.path.startswith("//") or parts.netloc or parts.fragment or "\\" in self.path:
                raise ValueError("Listing path must be relative to the confirmed employer origin.")
        if self.kind == "jsonld":
            if any((self.items, self.rows, self.title, self.url, self.location, self.description)):
                raise ValueError("JSON-LD uses standard JobPosting fields.")
        elif not (self.title and self.url):
            raise ValueError("Title and URL mappings are required.")
        if self.kind == "xhr":
            if self.rows:
                raise ValueError("XHR strategies use an items path instead of a row selector.")
            for value in (self.title, self.url, self.location, self.description, self.total, self.next_page):
                if value and not _OBJECT_PATH.fullmatch(value):
                    raise ValueError("XHR mappings use dotted object keys.")
        else:
            if self.items or (self.kind in {"html", "browser"} and not self.rows):
                raise ValueError("HTML and browser strategies require a row selector.")
            for selector in (self.rows, self.title, self.url, self.location, self.description, self.total, self.next_page):
                if selector:
                    parts = selector.split()
                    if not 1 <= len(parts) <= 4 or not all(_CSS_COMPOUND.fullmatch(part) for part in parts):
                        raise ValueError("Invalid CSS selector. Use up to four tag, class or ID components.")
        return self


class GenericConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    strategies: list[Strategy] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def check_order(self):
        priority = {"xhr": 0, "jsonld": 1, "html": 2, "browser": 3}
        order = [priority[item.kind] for item in self.strategies]
        if order != sorted(set(order)):
            raise ValueError("Use each strategy once, in XHR, JSON-LD, HTML and browser order.")
        return self
