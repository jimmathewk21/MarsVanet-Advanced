"""Portable, bounded RF inference. Fitting code and dependencies are offline."""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from struct import pack, unpack

from .evidence import number

MODEL_SCHEMA = "marsnet.stage5.forest.v1"
FEATURES = {
    "alpha": ("incident_rate_per_1000_hours", "exposure_hours"),
    "beta": ("long_stability", "routine_coverage", "valid_ratio"),
}
TARGETS = {"alpha": (.01, .33), "beta": (-.05, .05)}
MAX_TREES = 16
MAX_DEPTH = 5
MAX_BYTES = 262144


@dataclass(frozen=True, slots=True)
class Tree:
    nodes: tuple

    def predict(self, inputs):
        index = 0
        while True:
            feature, threshold, left, right = self.nodes[index]
            if feature == -1:
                return threshold
            index = left if inputs[feature] <= threshold else right


@dataclass(frozen=True, slots=True)
class Forest:
    target: str
    trees: tuple
    ranges: tuple

    def predict(self, values):
        if (len(values) != len(self.ranges)
                or not all(number(v, low, high) for v, (low, high) in zip(values, self.ranges))):
            return None
        fmt = f"={len(values)}f"
        inputs = unpack(fmt, pack(fmt, *values))
        return sum(tree.predict(inputs) for tree in self.trees)/len(self.trees)


@dataclass(frozen=True, slots=True)
class Models:
    version: str
    forests: tuple

    def has(self, target):
        return any(forest.target == target for forest in self.forests)

    def predict(self, target, values):
        return next((forest.predict(values) for forest in self.forests if forest.target == target), None)


def read_tree(raw, target):
    if type(raw) is not list or not 1 <= len(raw) <= 2**(MAX_DEPTH+1)-1:
        raise ValueError("Invalid tree size")
    visited = set()
    nodes = [None]*len(raw)

    def validate(index, depth):
        if type(index) is not int or not 0 <= index < len(raw) or index in visited or depth > MAX_DEPTH:
            raise ValueError("Malformed or excessive model tree")
        visited.add(index)
        row = raw[index]
        if type(row) is not list or len(row) != 4 or type(row[0]) is not int:
            raise ValueError("Invalid model node")
        feature, threshold, left, right = row
        if feature == -1:
            if not number(threshold, *TARGETS[target]) or left is not None or right is not None:
                raise ValueError("Invalid model leaf")
        else:
            if not 0 <= feature < len(FEATURES[target]) or not number(threshold, 0, 1e12):
                raise ValueError("Invalid model split")
            validate(left, depth+1)
            validate(right, depth+1)
        nodes[index] = tuple(row)
    validate(0, 0)
    if len(visited) != len(raw):
        raise ValueError("Unreachable model nodes")
    return Tree(tuple(nodes))


def load_models(path, *, now=None):
    now = now if now is not None else datetime.now(timezone.utc).timestamp()
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Model artifact exceeds the byte limit")
    obj = json.loads(raw)
    if (type(obj) is not dict or obj.get("schema") != MODEL_SCHEMA or type(obj.get("version")) is not str
            or not 0 < len(obj["version"]) <= 80 or not number(obj.get("created_utc"), 0, now)
            or not number(obj.get("expires_utc"), now, obj["created_utc"]+365*86400) or obj["expires_utc"] <= now
            or not isinstance(obj.get("provenance"), str) or not obj["provenance"].strip()
            or type(obj.get("models")) is not dict or not obj["models"] or obj["models"].keys()-FEATURES.keys()):
        raise ValueError("Invalid, unsupported or stale Stage 5 model artifact")
    forests = []
    for target, fields in obj["models"].items():
        if (type(fields) is not dict or fields.get("features") != list(FEATURES[target])
                or type(fields.get("ranges")) is not list or len(fields["ranges"]) != len(FEATURES[target])
                or type(fields.get("trees")) is not list or not 1 <= len(fields["trees"]) <= MAX_TREES):
            raise ValueError("Model does not match the Stage 5 feature contract")
        ranges = []
        for bounds in fields["ranges"]:
            if type(bounds) is not list or len(bounds) != 2 or not number(bounds[1], 0, 1e12) or not number(bounds[0], 0, bounds[1]):
                raise ValueError("Invalid model support range")
            ranges.append(tuple(bounds))
        forests.append(Forest(target, tuple(read_tree(tree, target) for tree in fields["trees"]), tuple(ranges)))
    return Models(obj["version"], tuple(forests))
