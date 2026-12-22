"""Who may see what. The same rules Snowflake enforces with masking and row access policies
(snowflake/10_governance.sql), applied again here because the console serves from its own copy of the marts.

Every query that returns accounts, clients, transactions, alerts or loans goes through `Scope`: a region filter
for the rows and masking for the columns. Nothing reaches a response unscoped.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import StrEnum

REGIONS = (
    "Prague",
    "central Bohemia",
    "east Bohemia",
    "north Bohemia",
    "north Moravia",
    "south Bohemia",
    "south Moravia",
    "west Bohemia",
)


class Role(StrEnum):
    ANALYST = "analyst"
    REGIONAL_ANALYST = "regional_analyst"
    COMPLIANCE = "compliance"


@dataclass(frozen=True)
class Persona:
    id: str
    name: str
    title: str
    role: Role
    region: str | None = None  # set for regional analysts only


# Demo sign-in: in production these come from the bank's identity provider (OIDC claims map to the same roles).
PERSONAS: dict[str, Persona] = {
    p.id: p
    for p in (
        Persona("jnovak", "Jana Novák", "Transaction monitoring analyst", Role.ANALYST),
        Persona(
            "pdvorak",
            "Petr Dvořák",
            "Transaction monitoring analyst, Brno branch",
            Role.REGIONAL_ANALYST,
            "south Moravia",
        ),
        Persona("esvobodova", "Eva Svobodová", "Compliance officer (MLRO)", Role.COMPLIANCE),
        Persona("tcerny", "Tomáš Černý", "Compliance officer", Role.COMPLIANCE),
    )
}


@dataclass(frozen=True)
class Scope:
    persona: Persona

    @property
    def role(self) -> Role:
        return self.persona.role

    @property
    def sees_personal_data(self) -> bool:
        return self.role is Role.COMPLIANCE

    @property
    def regions(self) -> tuple[str, ...]:
        return (self.persona.region,) if self.persona.region else REGIONS

    def can_see_region(self, region: str | None) -> bool:
        return region in self.regions

    def region_filter(self, column: str = "region") -> tuple[str, list]:
        """SQL predicate and parameters limiting rows to this persona's regions."""
        if self.persona.region:
            return f"{column} = ?", [self.persona.region]
        return "true", []

    # Column masking, mirroring the Snowflake policies.
    def birth_date(self, value: dt.date | None) -> dt.date | None:
        if value is None or self.sees_personal_data:
            return value
        return dt.date(value.year, 1, 1)

    def gender(self, value: str | None) -> str | None:
        return value if self.sees_personal_data else None

    def account_number(self, value: str | None) -> str | None:
        if value is None or self.sees_personal_data:
            return value
        return "*****" + value[-3:]
