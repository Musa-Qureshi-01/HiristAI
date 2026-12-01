from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class ClerkEmail(BaseModel):
    id: str
    email_address: str


class ClerkUserData(BaseModel):
    id: Annotated[str, Field(pattern=r"^user_.+")]
    updated_at: Annotated[int, Field(ge=0)] | None = None
    primary_email_address_id: str | None = None
    email_addresses: list[ClerkEmail] = Field(default_factory=list)


class ClerkUserEvent(BaseModel):
    type: Literal["user.created", "user.updated", "user.deleted"]
    timestamp: Annotated[int, Field(ge=0)]
    data: ClerkUserData


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Experience = Literal[
    "Fresher / first job",
    "Under 1 year",
    "1 to under 3 years",
    "3 to under 5 years",
    "5 or more years",
]
Arrangement = Literal["Remote", "Hybrid", "On-site"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_roles: list[Text] = Field(min_length=1, max_length=20)
    experience: Experience
    arrangements: list[Arrangement] = Field(min_length=1, max_length=3)
    remote_country: Text | None = None
    cities: list[Text] = Field(default_factory=list, max_length=20)
    open_to_relocation: bool = False

    @model_validator(mode="after")
    def validate_locations(self):
        if "Remote" in self.arrangements and not self.remote_country:
            raise ValueError("Choose a remote work country.")
        if any(a != "Remote" for a in self.arrangements) and not (
            self.cities or self.open_to_relocation
        ):
            raise ValueError("Enter preferred cities or choose open to relocation.")
        return self
