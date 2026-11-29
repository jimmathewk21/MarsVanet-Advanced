"""Validated regional trust profiles and an offline SQLite publisher."""
import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sqlite3
import time


from backend.paths import PROFILE_DB as DB_PATH


def bounded(name, value, low, high, *, integer=False):
    types = (int,) if integer else (int, float)
    if type(value) not in types or not low <= value <= high:
        raise ValueError(f"{name} must be {'an integer ' if integer else ''}between {low} and {high}")
    return value


@dataclass(frozen=True)
class Profile:
    zone: str
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    alpha: float
    beta: float
    k: int
    prior: float
    source: str
    synthetic: bool
    observed_at: int
    expires_at: int
    confidence: float
    version: int
    model_version: str
    updated_at: int

    def __post_init__(self):
        for name in ("zone", "source", "model_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or len(value) > 160:
                raise ValueError(f"Invalid profile {name}")
        if self.zone == "fallback" and self.source != "Built-in safe defaults":
            raise ValueError("The fallback zone is reserved")
        if type(self.synthetic) is not bool:
            raise ValueError("synthetic must be Boolean")
        if self.synthetic and not self.source.startswith("Synthetic:"):
            raise ValueError("Synthetic profiles must have a 'Synthetic:' source label")
        for name in ("xmin", "ymin", "xmax", "ymax"):
            bounded(name, getattr(self, name), -1e6, 1e6)
        if self.xmin >= self.xmax or self.ymin >= self.ymax:
            raise ValueError("Profile bounds must form a nonempty rectangle")
        for name, low, high in (("alpha", .01, .33), ("beta", .02, .25),
                                ("prior", .50, .95), ("confidence", 0, 1)):
            bounded(name, getattr(self, name), low, high)
        bounded("k", self.k, 1, 1000, integer=True)
        bounded("version", self.version, 1, 2**31-1, integer=True)
        for name in ("observed_at", "updated_at", "expires_at"):
            bounded(name, getattr(self, name), 0, 2**53-1, integer=True)
        if not self.observed_at <= self.updated_at < self.expires_at:
            raise ValueError("Expected observed_at <= updated_at < expires_at")

    def contains(self, x, y):
        return self.xmin <= x < self.xmax and self.ymin <= y < self.ymax

    def fresh(self, as_of):
        return self.updated_at <= as_of < self.expires_at

    def evidence(self):
        return dict(zone=self.zone, alpha=self.alpha, beta=self.beta, k=self.k,
                    prior=self.prior, source=self.source, synthetic=self.synthetic,
                    profile_confidence=self.confidence, profile_version=self.version,
                    model_version=self.model_version, observed_at=self.observed_at,
                    expires_at=self.expires_at, updated_at=self.updated_at)


FALLBACK = Profile("fallback", -1e6, -1e6, 1e6, 1e6, .12, .02, 5, .75,
                   "Built-in safe defaults", False, 0, 2**53-1, 0, 1, "static-1", 0)


def synthetic_profiles(now):
    return (
        Profile("west", 0, 0, 550, 660, .16, .04, 5, .70,
                "Synthetic: modeled west example", True, now, now+90*86400, .50, 1, "synthetic-1", now),
        Profile("east", 550, 0, 1100, 660, .20, .03, 6, .80,
                "Synthetic: modeled east example", True, now, now+90*86400, .50, 1, "synthetic-1", now),
    )


@dataclass(frozen=True)
class Catalog:
    profiles: tuple = ()
    as_of: int = 0
    problem: str | None = None

    def lookup(self, x, y):
        for profile in self.profiles:
            if profile.contains(x, y):
                if profile.fresh(self.as_of):
                    return profile, None
                return FALLBACK, f"Profile {profile.zone} is stale or future dated"
        return FALLBACK, self.problem or "No validated regional profile for this position"


SYNTHETIC_CATALOG = Catalog(tuple(sorted(synthetic_profiles(0), key=lambda p: p.zone)))
SCHEMA = """CREATE TABLE IF NOT EXISTS regional_profiles (
    zone TEXT PRIMARY KEY NOT NULL,
    xmin REAL NOT NULL, ymin REAL NOT NULL, xmax REAL NOT NULL, ymax REAL NOT NULL,
    alpha REAL NOT NULL CHECK(alpha BETWEEN .01 AND .33),
    beta REAL NOT NULL CHECK(beta BETWEEN .02 AND .25),
    k INTEGER NOT NULL CHECK(k BETWEEN 1 AND 1000),
    prior REAL NOT NULL CHECK(prior BETWEEN .50 AND .95),
    source TEXT NOT NULL, synthetic INTEGER NOT NULL CHECK(synthetic IN (0, 1)),
    observed_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
    confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
    version INTEGER NOT NULL CHECK(version > 0), model_version TEXT NOT NULL,
    updated_at INTEGER NOT NULL
)"""
COLUMNS = ", ".join(Profile.__dataclass_fields__)
INSERT = f"INSERT INTO regional_profiles ({COLUMNS}) VALUES ({', '.join('?' for _ in Profile.__dataclass_fields__)})"


def decode_row(row):
    if row["synthetic"] not in (0, 1):
        raise ValueError("Invalid synthetic marker")
    return Profile(**dict(row, synthetic=bool(row["synthetic"])))


def read_catalog(path, *, as_of):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(f"SELECT {COLUMNS} FROM regional_profiles ORDER BY zone")
        # Any corrupt row invalidates this snapshot. The application uses safe
        # defaults instead of guessing which parts of a corrupt publish to use.
        return Catalog(tuple(decode_row(row) for row in rows), as_of)


def publish_profiles(path, profiles, *, as_of):
    """Validate a complete snapshot, then commit all zones in one transaction."""
    profiles = tuple(profiles)
    if not profiles or any(not isinstance(p, Profile) or p.zone == "fallback"
                           or not p.fresh(as_of) for p in profiles):
        raise ValueError("Publish a nonempty set of fresh, validated regional profiles")
    if len({p.zone for p in profiles}) != len(profiles):
        raise ValueError("Duplicate zone")
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        db.execute(SCHEMA)
        previous = {row["zone"]: row for row in db.execute(f"SELECT {COLUMNS} FROM regional_profiles")}
        for profile in profiles:
            old = previous.get(profile.zone)
            if old and profile.version <= old["version"] and profile != decode_row(old):
                raise ValueError(f"Changed profile {profile.zone} requires a higher version")
        db.execute("DELETE FROM regional_profiles")
        db.executemany(INSERT, [tuple(asdict(p).values()) for p in profiles])


def load_local_catalog(path=DB_PATH):
    as_of = int(time.time())
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            publish_profiles(path, synthetic_profiles(as_of), as_of=as_of)
        return read_catalog(path, as_of=as_of)
    except (OSError, ValueError, TypeError, sqlite3.Error):
        return Catalog(as_of=as_of, problem="Local profile database could not be loaded or validated")


def main():
    parser = argparse.ArgumentParser(description="Publish validated offline regional profiles")
    parser.add_argument("profile_json", type=Path, help="JSON array of complete regional profiles")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()
    try:
        rows = json.loads(args.profile_json.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError("Expected a JSON array of profiles")
        profiles = [Profile(**row) for row in rows]
        publish_profiles(args.db, profiles, as_of=int(time.time()))
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(f"Published {len(profiles)} regional profiles to {args.db}")


if __name__ == "__main__":
    main()
