"""Which injector a fault type, fault event, fault effect or trigger object belongs to.

These objects keep run-time state of their own: a ``Deterministic`` event
remembers that it has fired, a ``MeanTimeToRepair`` effect the duration it
drew, a ``Freeze`` type the value it holds, a ``Trigger`` the activations it
has scheduled. One such object must therefore serve one injector only. If the
same object is given to two injectors, for example through a shared
``dict(event=..., effect=...)``, they would silently disturb each other: with a
shared ``Deterministic`` event the second injector never activates.

The rule that prevents this is kept by :class:`fiblock.FaultInjector`:

    An injector uses the objects it is given. If one of them is already in
    use by another injector, that other injector continues with a copy of its
    own, taken at that moment together with its state.

This module only keeps the table that says which injector an object belongs
to. The table holds weak references, so it keeps no object alive, adds no
attribute to any object, and does not take part in copying or pickling.
"""
from __future__ import annotations

import copy
import weakref
from typing import Any, Dict, Optional, Tuple

_OWNERS: Dict[int, Tuple[Any, Any]] = {}     # id(object) -> (weak reference to the object, weak reference to its injector)


def owner_of(obj) -> Optional[Any]:
    """The injector ``obj`` belongs to, or ``None`` (never given to an injector, or that injector no longer exists)."""
    entry = _OWNERS.get(id(obj))
    if entry is None or entry[0]() is not obj:
        return None
    return entry[1]()


def set_owner(obj, injector) -> None:
    """Note that ``obj`` now belongs to ``injector``."""
    key = id(obj)

    def forget(ref, key=key, owners=_OWNERS):        # the object no longer exists: drop its line of the table
        entry = owners.get(key)
        if entry is not None and entry[0] is ref:
            del owners[key]

    try:
        _OWNERS[key] = (weakref.ref(obj, forget), weakref.ref(injector))
    except TypeError:                                # an object that cannot be weakly referenced is not followed
        pass


def private_copy(obj, keep=()):
    """An independent copy of ``obj`` with its state. The objects listed in ``keep`` are referred to, not copied."""
    memo = {id(k): k for k in keep}
    try:
        return copy.deepcopy(obj, memo)
    except Exception as e:
        raise TypeError(f"{obj!r} is used by two injectors and could not be copied ({e}); "
                        "give each injector an object of its own") from e
