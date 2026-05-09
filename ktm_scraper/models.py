"""Dataclasses for scraped model records."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ModelRecord:
    """One KTM model page reduced to structured data.

    `specs` holds the key/value rows from the page's specification table. Keys
    are normalised to snake_case so the exporter can union them across models
    without case/whitespace duplicates.

    `features` and `images` are kept as ordered lists; the exporter expands
    them into numbered columns at write time.
    """

    url: str
    name: str = ""
    category: str = ""
    sub_category: str = ""
    model_year: str = ""
    price: str = ""
    description: str = ""
    specs: dict[str, str] = field(default_factory=dict)
    features: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ModelRecord":
        return cls(
            url=d.get("url", ""),
            name=d.get("name", ""),
            category=d.get("category", ""),
            sub_category=d.get("sub_category", ""),
            model_year=d.get("model_year", ""),
            price=d.get("price", ""),
            description=d.get("description", ""),
            specs=dict(d.get("specs", {})),
            features=list(d.get("features", [])),
            images=list(d.get("images", [])),
        )
