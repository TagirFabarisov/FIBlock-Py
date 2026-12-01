"""The catalogue: which fault types, fault events, fault effects and distributions are available.

::

    import fiblock
    print(fiblock.catalogue())                       # a table: name, parameters, one line of description
    fiblock.catalogue()["fault types"]["Bias"]       # the class itself

The same table is printed by ``python -m fiblock``. The catalogue is read from
the registry of classes that a stored campaign can name
(:func:`fiblock.registry`), so a class of your own decorated with
:func:`fiblock.register` appears in it as well.
"""
from __future__ import annotations

import inspect
from typing import Dict

from .core import FaultEffect, FaultEvent, FaultType, registry
from .distributions import Distribution

__all__ = ["catalogue", "Catalogue"]

_GROUPS = (("fault types", FaultType, "what the error looks like"),
           ("fault events", FaultEvent, "when the fault activates"),
           ("fault effects", FaultEffect, "how long the fault stays active"),
           ("distributions", Distribution, "random times, durations, delays and noise"))


def signature(cls) -> str:
    """``Name(parameter, parameter=default, ...)`` as the class is constructed."""
    parts = []
    for p in inspect.signature(cls.__init__).parameters.values():
        if p.name == "self" or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        parts.append(p.name if p.default is p.empty else f"{p.name}={p.default!r}")
    return f"{cls.__name__}({', '.join(parts)})"


def summary(cls) -> str:
    """The first sentence of the class description."""
    doc = inspect.getdoc(cls) or ""
    if doc.startswith(cls.__name__ + "("):           # the text Python generates for a class without a description
        return ""
    paragraph = " ".join(doc.split("\n\n")[0].split()).replace("``", "")
    end = paragraph.find(". ")
    return paragraph if end < 0 else paragraph[:end + 1]


class Catalogue(dict):
    """``{group: {name: class}}`` for the groups ``"fault types"``, ``"fault events"``,
    ``"fault effects"`` and ``"distributions"``; printing it gives a table."""

    def __str__(self):
        lines = []
        for group, _, role in _GROUPS:
            lines.append(f"{group} ({role})")
            width = max((len(signature(c)) for c in self[group].values()), default=0)
            for cls in self[group].values():
                lines.append(f"  {signature(cls):<{width}}  {summary(cls)}".rstrip())
            lines.append("")
        return "\n".join(lines).rstrip("\n")


def catalogue() -> Catalogue:
    """The available fault types, fault events, fault effects and distributions.

    Returns a dictionary ``{group: {name: class}}``; ``print(fiblock.catalogue())``
    shows each entry with its parameters and one line of description. Classes
    registered by the user with :func:`fiblock.register` are included.
    """
    classes: Dict[str, type] = registry()
    return Catalogue((group, {name: cls for name, cls in sorted(classes.items()) if issubclass(cls, base)})
                     for group, base, _ in _GROUPS)
