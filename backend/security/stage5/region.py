"""Independent incident admission and bounded regional profile publication."""
from collections import OrderedDict, deque
from dataclasses import dataclass, replace

from .evidence import clip, number

MAX_INCIDENTS = 128
MAX_REGIONS = 32


@dataclass(frozen=True, slots=True)
class Incident:
    region: str
    incident_key: str
    observed: float
    severity: float
    independent_roots: tuple
    method: str

    def __post_init__(self):
        def identifier(value):
            return type(value) is str and 0 < len(value) <= 80
        if (not identifier(self.region) or not identifier(self.incident_key) or not identifier(self.method)
                or not number(self.observed, 0, 1e9) or not number(self.severity, 0, 1)
                or type(self.independent_roots) is not tuple or not 2 <= len(self.independent_roots) <= 8
                or any(type(root) is not tuple or len(root) != 3
                       or not all(identifier(part) for part in root) for root in self.independent_roots)
                or any(len({root[i] for root in self.independent_roots}) != len(self.independent_roots)
                       for i in range(3))):
            raise ValueError("An incident needs distinct sources, capture roots and independent groups")


@dataclass(frozen=True, slots=True)
class RegionalResult:
    region: str
    revision: int
    observed_at: float
    exposure_hours: float
    incident_weight: float
    rate_per_1000_hours: float | None
    alpha: float | None
    status: str


@dataclass(slots=True)
class Cell:
    observed: float
    exposure: float = 0.
    incidents: float = 0.
    published: RegionalResult | None = None


class Regions:
    def __init__(self, settings, authorities=(), forest=None):
        if type(authorities) is not tuple or len(authorities) > 16 or any(
                type(a) is not tuple or len(a) != 2 or not all(type(v) is str and 0 < len(v) <= 80 for v in a)
                for a in authorities):
            raise ValueError("Regional publishers require scoped authority pairs")
        self.settings = settings
        self.authorities = frozenset(authorities)
        self.forest = forest
        self.cells = {}
        self.pending = deque()
        self.seen = OrderedDict()
        self.root_owners = set()
        self.last_publication = -settings.region_interval
        self.revision = 0
        self.inferences = 0

    def cell(self, region, now):
        if region not in self.cells and len(self.cells) < MAX_REGIONS:
            self.cells[region] = Cell(now)
        cell = self.cells.get(region)
        if cell is not None and now >= cell.observed:
            factor = 2**(-(now-cell.observed)/self.settings.region_half_life)
            cell.exposure *= factor
            cell.incidents *= factor
            cell.observed = now
        return cell

    def admit(self, authority, incident, now):
        if (type(incident) is not Incident or type(authority) is not str or (authority, incident.region) not in self.authorities
                or incident.region not in self.cells or not 0 <= now-incident.observed <= self.settings.region_half_life):
            return False
        key = (incident.region, incident.incident_key)
        while self.seen and next(iter(self.seen.values()))[0] < now-2*self.settings.region_half_life:
            _, (_, old_roots) = self.seen.popitem(last=False)
            self.root_owners.difference_update(old_roots)
        roots = {(source, root) for source, root, _ in incident.independent_roots}
        if key in self.seen or self.root_owners.intersection(roots) or len(self.seen) >= MAX_INCIDENTS:
            return False
        self.seen[key] = (now, roots)
        self.root_owners.update(roots)
        self.pending.append((now+self.settings.incident_delay, incident))
        return True

    def accrue(self, counts, now, elapsed):
        for region, count in counts.items():
            cell = self.cell(region, now)
            if cell is not None:
                cell.exposure += count*elapsed/3600
        while self.pending and self.pending[0][0] <= now:
            _, incident = self.pending.popleft()
            self.cell(incident.region, now).incidents += (
                incident.severity * 2**(-(now-incident.observed)/self.settings.region_half_life)
            )

    def publish(self, now):
        if now-self.last_publication < self.settings.region_interval-1e-9:
            return
        self.last_publication = now
        self.revision += 1
        for region in self.cells:
            cell = self.cell(region, now)
            hours, incidents = cell.exposure, cell.incidents
            rate = 1000*incidents/hours if hours >= self.settings.exposure_floor_hours else None
            status = "MODEL_UNAVAILABLE"
            if rate is None:
                status = "EXPOSURE_UNAVAILABLE"
            elif incidents == 0:
                # Absence of admitted incidents does not establish coverage.
                status = "INDEPENDENT_SUPPORT_UNAVAILABLE"
            elif self.forest is not None and self.forest.has("alpha"):
                status = "PENDING_MODEL"
            cell.published = RegionalResult(region, self.revision, now, hours, incidents, rate, None, status)

    def apply(self, region, revision, prediction):
        cell = self.cells[region]
        if cell.published.revision == revision:
            if prediction is None:
                cell.published = replace(cell.published, status="MODEL_OUT_OF_SUPPORT")
            else:
                cell.published = replace(cell.published, status="MODEL", alpha=clip(prediction, .01, .33))
            self.inferences += 1

    def published(self, region):
        cell = self.cells.get(region)
        return cell.published if cell else None
