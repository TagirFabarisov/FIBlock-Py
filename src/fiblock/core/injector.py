"""The fault injector: the mechanism that combines a fault type, a fault event
and a fault effect at one injection point.

This is the Python counterpart of one FIBlock block instance. It owns the
run-time state (the error flag, activation times, counters), polls the fault
event while dormant, polls the fault effect while active, applies the fault
type to injected values, and reports records to a recorder. It knows nothing
about concrete fault types, events or effects beyond their base interfaces,
and nothing about other injectors: wiring several injectors together (chained
faults, injection point names, one seed for all) is the campaign's job.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from .context import InjectionContext
from .fault_effect import FaultEffect
from .fault_event import FaultEvent
from .fault_type import FaultType
from .missing import MISSING
from .outcome import Outcome
from .ownership import owner_of, private_copy, set_owner
from .records import ACTIVATION, DEACTIVATION, InjectionRecord, Recorder
from .rng import derived_rng
from .spec import Spec, register, to_plain
from .trigger import Trigger

_OWN_OBJECTS = ("fault", "event", "effect", "trigger")     # the objects that keep state for one injector


@register
class FaultInjector(Spec):
    """One injection point: ``fault`` (what) + ``event`` (when) + ``effect`` (how long),
    plus an optional ``trigger`` input that overrules the event (chained faults).

    Standalone use::

        inj = FaultInjector(Bias(0.3), Deterministic(120.0), ConstantTime(30.0), seed=1)
        for t in times:
            inj.step(t)
            reading = inj.inject(reading).value

    Inside a :class:`fiblock.Campaign` the campaign calls ``step``/``inject``
    and supplies the seed, the name, the recorder and the chaining.

    The fault type, event, effect and trigger objects keep state for one
    injector. An injector uses the objects it is given; if one of them is
    already in use by another injector (a shared ``dict(event=..., effect=...)``,
    say), that other injector continues with a copy of its own, so two
    injectors never disturb each other. ``injector.fault``, ``.event``,
    ``.effect`` and ``.trigger`` are always the objects the injector really uses.
    """

    def __init__(self, fault: FaultType, event: FaultEvent, effect: FaultEffect, *,
                 trigger: Optional[Trigger] = None, name: Optional[str] = None, enabled: bool = True,
                 max_activations: Optional[int] = None, seed=None, recorder: Optional[Recorder] = None):
        self.fault = fault
        self.event = event
        self.effect = effect
        self.trigger = trigger
        self.name = name
        self.enabled = bool(enabled)
        self.max_activations = max_activations
        self.recorder = recorder
        self.point: Optional[str] = None
        self.rng: Optional[np.random.Generator] = None
        self.seed_info: Optional[Dict[str, int]] = None
        self.t = 0.0
        self.dt = 0.0
        self._started = False
        self._reset_state()
        self._take_ownership()
        if seed is not None:
            self.reset(seed=seed)

    # -------------------------------------------------------------- ownership
    def _take_ownership(self) -> None:
        """Make sure no other injector uses this injector's fault type, event, effect or trigger object.

        An object that another injector also holds stays with this injector;
        the other one continues with a copy taken now, state included. This
        runs when the injector is created, when it is restored from a copy or
        a pickle, and at every reset, so it also covers an object assigned
        later (``b.event = a.event``). It draws no random number.
        """
        for role in _OWN_OBJECTS:
            obj = getattr(self, role, None)
            if obj is None:
                continue
            other = owner_of(obj)
            if other is self:
                continue
            if other is not None:
                for other_role in _OWN_OBJECTS:
                    if getattr(other, other_role, None) is obj:
                        theirs = private_copy(obj, keep=_injectors_referred_to(obj))
                        setattr(other, other_role, theirs)
                        set_owner(theirs, other)
            set_owner(obj, self)

    def __setstate__(self, state) -> None:          # restored by copy.deepcopy or pickle: the copy owns its objects
        self.__dict__.update(state)
        self._take_ownership()

    # ------------------------------------------------------------------ state
    def _reset_state(self):
        self.error_flag = False                 # FIBlock's Fflag: the fault is active
        self.activation_count = 0
        self.t_activated: Optional[float] = None
        self.t_deactivated: Optional[float] = None
        self.injection_points: List[float] = []  # FIBlock's FInjectionPoints: activation times
        self.last_sampled: Dict[str, Any] = {}

    @property
    def active(self) -> bool:
        return self.error_flag

    def eligible(self) -> bool:
        if not self.enabled or self.error_flag:
            return False
        return self.max_activations is None or self.activation_count < self.max_activations

    def context(self, host=None) -> InjectionContext:
        return InjectionContext(t=self.t, dt=self.dt, rng=self.rng, injector=self, host=host)

    # ------------------------------------------------------------------ seeds
    def seed_from(self, root_seed: int, key: Optional[str] = None) -> None:
        """Derive this injector's stream from a root seed and a stable key (its name)."""
        self.rng, name_key = derived_rng(root_seed, key if key is not None else (self.name or ""))
        self.seed_info = {"root_seed": int(root_seed), "name_key": name_key}

    def reset(self, seed=None, t0: float = 0.0, host=None) -> "FaultInjector":
        if seed is not None:
            self.rng = np.random.default_rng(int(seed))
            self.seed_info = {"seed": int(seed)}
        if self.rng is None:
            raise ValueError("injector has no random stream: pass seed=... or attach it to a Campaign")
        self._take_ownership()
        self.t = float(t0)
        self.dt = 0.0
        self._started = False
        self._reset_state()
        self.fault.reset()
        self.event.reset(self.context(host))
        if self.trigger is not None:
            self.trigger.reset(self.context(host))
        return self

    # --------------------------------------------------------------- stepping
    def step(self, t: float, host=None) -> List[InjectionRecord]:
        """Move the clock to ``t``: end an expired effect, then ask the trigger input and the fault event once."""
        t = float(t)
        if self.rng is None:
            raise ValueError("injector has no random stream: pass seed=... or attach it to a Campaign")
        if self._started and t < self.t:
            raise ValueError(f"time must not go backwards (was {self.t}, got {t})")
        self.dt = (t - self.t) if self._started else 0.0
        self.t = t
        self._started = True
        records: List[InjectionRecord] = []
        if self.error_flag and self.effect.expired(self.context(host)):
            records.append(self.deactivate(source="expired", host=host))
        rec = self.poll(host)
        if rec is not None:
            records.append(rec)
        return records

    def poll(self, host=None) -> Optional[InjectionRecord]:
        """Ask the trigger input, then the fault event, whether to activate now (no clock change).

        ``step`` calls this once per step. Every call asks the fault event, and
        an event that draws a random number per step (``FailureProbability``,
        ``FailureRate``) draws one on each call, so it must not be called more
        than once per step. To look only at the trigger input, as the campaign
        does when it resolves chained faults, use :meth:`poll_trigger`.
        """
        rec = self.poll_trigger(host)
        if rec is not None or not self.eligible():
            return rec
        sampled = self.event.poll(self.context(host))
        if sampled is None:
            return None
        return self.activate(sampled=sampled, source=type(self.event).__name__, host=host)

    def poll_trigger(self, host=None) -> Optional[InjectionRecord]:
        """Ask only the trigger input whether to activate now; the fault event is not asked.

        This draws no random number, so it may be called any number of times
        within a step without changing what the fault event does.
        """
        if self.trigger is None or not self.eligible():
            return None
        sampled = self.trigger.poll(self.context(host))
        if sampled is None:
            return None
        return self.activate(sampled=sampled, source=f"trigger:{sampled['trigger_source']}", host=host)

    def activate(self, sampled: Optional[dict] = None, source: str = "manual", host=None) -> InjectionRecord:
        """Raise the error flag now (an activation record is produced)."""
        ctx = self.context(host)
        self.error_flag = True
        self.activation_count += 1
        self.t_activated = self.t
        self.t_deactivated = None
        self.injection_points.append(self.t)
        merged = {"activation_time": self.t}
        merged.update(sampled or {})
        merged.update(self.effect.start(ctx) or {})
        merged.update(self.fault.on_activate(ctx) or {})
        self.last_sampled = merged
        return self._record(ACTIVATION, merged, source)

    def deactivate(self, source: str = "manual", host=None) -> InjectionRecord:
        """Lower the error flag now (a deactivation record is produced)."""
        ctx = self.context(host)
        self.error_flag = False
        self.t_deactivated = self.t
        self.fault.on_deactivate(ctx)
        self.event.on_deactivated(ctx)
        return self._record(DEACTIVATION, {}, source)

    def notify(self, record: InjectionRecord, host=None) -> None:
        """Deliver a campaign record to the trigger input (chained faults listen here)."""
        if self.trigger is not None:
            self.trigger.notify(record, self.context(host))

    # -------------------------------------------------------------- injecting
    def inject(self, value, host=None) -> Outcome:
        """Pass a value through this injection point: the fault type is applied while the error flag is up."""
        ctx = self.context(host)
        self.fault.observe(value, ctx)
        if not self.error_flag or value is MISSING:
            return Outcome(value=value, t=self.t, point=self.point)
        out = self.fault.apply(value, ctx)
        return Outcome(value=out, t=self.t, point=self.point, active=(self.name or type(self.fault).__name__,))

    # ---------------------------------------------------------------- records
    def _record(self, kind: str, sampled: dict, source: str) -> InjectionRecord:
        rec = InjectionRecord(kind=kind, time=self.t, injector=self.name or type(self.fault).__name__,
                              fault_type=type(self.fault).__name__, point=self.point,
                              parameters=to_plain(self.fault.parameters()), sampled=to_plain(sampled),
                              source=source, seed=dict(self.seed_info) if self.seed_info else None)
        if self.recorder is not None:
            self.recorder.record(rec)
        return rec

    # ------------------------------------------------------------------- spec
    def spec(self) -> Dict[str, Any]:
        return {"kind": "FaultInjector", "name": self.name, "enabled": self.enabled,
                "max_activations": self.max_activations, "fault": self.fault.spec(), "event": self.event.spec(), "effect": self.effect.spec(),
                "trigger": None if self.trigger is None else self.trigger.spec()}

    @classmethod
    def from_spec_kwargs(cls, kwargs, classes=None):
        return cls(kwargs.pop("fault"), kwargs.pop("event"), kwargs.pop("effect"), **kwargs)

    def __repr__(self):
        state = "active" if self.error_flag else "dormant"
        trig = f", trigger={self.trigger!r}" if self.trigger is not None else ""
        return f"FaultInjector({self.fault!r}, {self.event!r}, {self.effect!r}{trig}) [{self.name}, {state}]"


def _injectors_referred_to(obj) -> List[FaultInjector]:
    """The injectors a trigger names as its sources: a copy of the trigger refers to the same injectors."""
    by = getattr(obj, "by", None)
    items = by if isinstance(by, (list, tuple)) else [by]
    return [b for b in items if isinstance(b, FaultInjector)]
