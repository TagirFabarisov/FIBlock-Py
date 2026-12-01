"""Never: no event of its own; the fault activates only through the trigger input or an explicit ``activate`` call."""
from __future__ import annotations

from dataclasses import dataclass

from ..core import FaultEvent, register


@register
@dataclass
class Never(FaultEvent):
    """Never activates by itself: only through the trigger input or an explicit activation."""
