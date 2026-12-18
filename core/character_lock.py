from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class CharacterLock:
    character_id: str
    required_refs: tuple[str, ...]

    def validate(self, shot_asset_refs: Iterable[str]) -> list[str]:
        bound = set(shot_asset_refs)
        missing = [ref for ref in self.required_refs if ref not in bound]
        return [f"{self.character_id}: missing locked reference {ref}" for ref in missing]
