from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

UnitCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16)]
UnitName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class UnitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: UnitCode
    name_ar: UnitName
    name_en: UnitName


class UnitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name_ar: str
    name_en: str
