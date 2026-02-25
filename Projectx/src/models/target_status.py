from dataclasses import dataclass, field
from typing import Optional, Tuple, Dict, Any


@dataclass
class TargetStatus:
    found: bool
    hp_percent: Optional[float] = None
    name: Optional[str] = None
    is_player: Optional[bool] = None
    bbox: Optional[Tuple[int, int, int, int]] = None  # x1,y1,x2,y2 (целевое окно)
    detector: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)
