"""Calendar for historical comparisons. Dates proxy for observation availability."""
from dataclasses import dataclass, asdict
from datetime import date

from feeds import DAY, START

GAP = 2
FIT_END = date(2022, 12, 31)
CAL_END = date(2023, 12, 31)


@dataclass(frozen=True)
class Window:
    cutoff: date
    horizon: int
    fit_last_target: date = FIT_END
    calibration_last_target: date | None = None

    @property
    def issue(self):
        return self.cutoff + GAP * DAY

    @property
    def first_target(self):
        return self.issue + DAY

    @property
    def last_target(self):
        return self.issue + self.horizon * DAY

    def eligible(self, start, end):
        if self.horizon < 1 or self.fit_last_target > self.cutoff:
            return False
        if self.calibration_last_target and self.calibration_last_target > self.cutoff:
            return False
        return start <= self.first_target and self.last_target < end

    def record(self):
        fields = dict(asdict(self), issue=self.issue, first_target=self.first_target,
                      last_target=self.last_target)
        return {k: str(v) if isinstance(v, date) else v for k, v in fields.items()}


def select(indices, start, end, horizon, offset=0):
    """Each index identifies a cutoff day relative to START + offset."""
    start, end = date(start, 1, 1), date(end, 1, 1)
    # Selection and seasonal calibration use 2023 only, including for 2026.
    calibration = CAL_END if start > CAL_END else None
    selected = []
    for i in indices:
        w = Window(START + (int(i) + offset) * DAY, horizon, FIT_END, calibration)
        if w.eligible(start, end):
            selected.append((int(i), w))
    if not selected:
        raise ValueError("No eligible forecast windows")
    return [i for i, _ in selected], dict(first=selected[0][1].record(),
                                         last=selected[-1][1].record(), n=len(selected))
