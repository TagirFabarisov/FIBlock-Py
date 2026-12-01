"""FIBlock built into a simulator that somebody else uses.

The simulator below (a tank whose level is held by a pump: level sensor ->
link -> controller -> pump) knows nothing about any particular fault. It
names its injection points once and passes every value through them at every
step. An experiment is then only a description of faults at those points.

The script shows the arrangements that keep such an application sound:

* the simulator checks an experiment against the points it really has;
* every run gets a campaign of its own, built from the description and a seed;
* the receiver decides what to do when nothing arrives (``MISSING``);
* the evidence of a run is summarised from the log and the outcomes;
* the campaign and its log are saved to files, and the run is repeated from the file.
"""
import copy
import json
import tempfile
from pathlib import Path

from fiblock import (MISSING, Bias, Campaign, ConstantTime, Deterministic, FailureRate, FaultInjector, Gain,
                     MeanTimeToRepair, PacketLoss)


class TankSimulator:
    """Level control of a tank with a constant outflow. One run is ``simulate(faults, seed)``."""

    POINTS = ("level_sensor", "sensor_link", "pump_command", "pump_capacity")     # the injection points of this model
    STEP = 1.0                                                                    # seconds

    def simulate(self, faults=None, seed=0, duration=240):
        campaign = self.campaign(faults, seed)
        level, pump_on, received = 5.0, False, 5.0
        wrong_values, worst = 0, 0.0
        for k in range(int(duration / self.STEP)):
            campaign.advance(k * self.STEP)                                # once per step, before any value is handed over
            reading = campaign.inject("level_sensor", level)               # sensor
            message = campaign.inject("sensor_link", reading.value)        # link to the controller
            if message.value is not MISSING:                               # the receiver's own rule: keep the last reading
                received = message.value
            pump_on = received < 5.0 if not pump_on else received < 5.5    # controller with hysteresis
            command = campaign.inject("pump_command", pump_on)             # link to the pump
            capacity = campaign.apply("pump_capacity", 0.3)                # a parameter of the pump, also a point
            level += (capacity if command.value else 0.0) * self.STEP - 0.1 * self.STEP
            wrong_values += reading.data_error + message.data_error + command.data_error
            worst = max(worst, abs(level - 5.25))
        return {"campaign": campaign, "worst_deviation": worst, "wrong_values": wrong_values}

    def campaign(self, faults, seed):
        """A campaign of its own for one run: what the caller gave is copied, never used directly."""
        if isinstance(faults, Campaign):                # a ready campaign, e.g. rebuilt from a file: it carries its seed
            campaign = copy.deepcopy(faults).reset()
        else:                                           # a description: {point: injector or list of injectors}
            campaign = Campaign(copy.deepcopy(faults or {}), seed=seed, record_data_errors=True)
        unknown = sorted(set(campaign.points()) - set(self.POINTS))
        if unknown:
            raise ValueError(f"no such injection point: {unknown}; this simulator has {list(self.POINTS)}")
        return campaign


def experiment():
    """The description of one experiment: which fault at which point. Written by the user of the simulator."""
    return {
        "level_sensor": FaultInjector(Bias(-1.5), Deterministic(60.0), ConstantTime(40.0), name="sensor_reads_low"),
        "sensor_link": FaultInjector(PacketLoss(0.7), FailureRate(0.01), MeanTimeToRepair(20.0), name="link_loss"),
        "pump_capacity": FaultInjector(Gain(0.5), Deterministic(150.0), ConstantTime(60.0), name="pump_worn"),
    }


def time_under_fault(log, name, end):
    """Total time during which the fault of one injector was active, from its activation and deactivation records."""
    total, started = 0.0, None
    for record in log.filter(injector=name).faults():
        if record.kind == "activation":
            started = record.time
        elif started is not None:
            total, started = total + record.time - started, None
    return total if started is None else total + end - started


simulator = TankSimulator()
description = experiment()

print("without faults: worst deviation of the level = %.2f" % simulator.simulate()["worst_deviation"])
print()
print("seed  worst deviation  wrong values  link_loss: activations, time active")
for seed in (1, 2, 3):
    result = simulator.simulate(description, seed=seed)
    log = result["campaign"].log
    activations = len(log.filter(kind="activation", injector="link_loss"))
    print(f"{seed:>4}  {result['worst_deviation']:15.2f}  {result['wrong_values']:12d}  "
          f"{activations:>22d}, {time_under_fault(log, 'link_loss', end=240.0):5.0f} s")

print("\nthe description was never run itself:", all(inj.activation_count == 0 for inj in description.values()))

try:
    simulator.simulate({"presure_sensor": FaultInjector(Bias(1.0), Deterministic(0.0), ConstantTime(1.0))})
except ValueError as error:
    print("a misspelt point is caught by the simulator:", error)

# --- save the campaign and the evidence of one run, then repeat the run from the file -----
result = simulator.simulate(description, seed=2)
with tempfile.TemporaryDirectory() as folder:
    campaign_file, log_file = Path(folder) / "campaign.json", Path(folder) / "log.json"
    campaign_file.write_text(result["campaign"].to_json(indent=1), encoding="utf-8")
    log_file.write_text(result["campaign"].log.to_json(indent=1), encoding="utf-8")
    saved = json.loads(campaign_file.read_text(encoding="utf-8"))
    stored_records = json.loads(log_file.read_text(encoding="utf-8"))

    again = simulator.simulate(Campaign.from_json(campaign_file.read_text(encoding="utf-8")))

print(f"\nsaved campaign: seed {saved['seed']}, written by fiblock {saved['fiblock']}, {len(stored_records)} records in the log")
print("run repeated from the file is identical:",
      again["worst_deviation"] == result["worst_deviation"] and again["campaign"].log.to_dicts() == result["campaign"].log.to_dicts())

print("\nthe faults of the run with seed 2:")
for record in result["campaign"].log.faults():
    print(" ", record)
