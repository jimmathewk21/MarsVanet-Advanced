"""Bounded dependence grouping from roots, sources and trusted annotations."""
from collections import Counter

from .assessment import EvidenceGroup, LineageKind, LineageLink


def root_order(key):
    return key.run_id, key.source_id, key.episode, key.capture_id


def normalize_lineage(links, run_id):
    accepted = {}
    for link in links:
        if type(link) is not LineageLink or link.root.run_id != run_id:
            raise ValueError("Invalid trusted lineage annotation")
        key = link.root, link.kind
        prior = accepted.setdefault(key, link)
        if prior != link:
            raise ValueError("Conflicting trusted lineage annotations")
    return tuple(sorted(accepted.values(), key=lambda link: (root_order(link.root), link.kind.value)))


def group_evidence(evidence, links):
    """Group eligible, deduplicated evidence in near-linear time before sorting."""
    roots = {item.observation.capture.key: item for item in evidence}
    parent = {root: root for root in roots}
    size = dict.fromkeys(roots, 1)
    label_roots = {}
    by_root = {}

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def join_label(label, root):
        a, b = find(root), find(label_roots.setdefault(label, root))
        if a == b:
            return
        if size[a] < size[b]:
            a, b = b, a
        parent[b] = a
        size[a] += size[b]

    for root in roots:
        join_label(("source", root.source_id), root)
    for link in links:
        if link.root in roots:
            join_label((link.kind.value, link.lineage_id), link.root)
            by_root.setdefault(link.root, []).append(link)

    connected = {}
    for root in roots:
        connected.setdefault(find(root), []).append(root)

    def rank(root):
        item = roots[root]
        capture = item.observation.capture
        return -(capture.quality * item.freshness), -capture.captured_at, root_order(root)

    groups = []
    for members in connected.values():
        ordered = tuple(sorted(members, key=root_order))
        reference = min(ordered, key=rank)
        item = roots[reference]
        quality = item.observation.capture.quality
        lineage = tuple(link for root in ordered for link in by_root.get(root, ()))
        label_counts = Counter((link.kind, link.lineage_id) for link in lineage)
        reasons = ["CAPTURE_ROOT"]
        if len({root.source_id for root in ordered}) < len(ordered):
            reasons.append("REPEATED_SOURCE")
        for kind, reason in ((LineageKind.CAPTURE_CHAIN, "SHARED_CAPTURE_LINEAGE"),
                             (LineageKind.SENSOR_INSTALLATION, "SHARED_SENSOR_INSTALLATION")):
            if any(label == kind and count > 1 for (label, _), count in label_counts.items()):
                reasons.append(reason)
        if any(roots[root].observation.relays for root in ordered):
            reasons.append("RELAYS_PRESERVED")
        signs = {roots[root].direction for root in ordered
                 if roots[root].observation.capture.quality * roots[root].freshness > 0}
        disputed = len(signs) > 1
        groups.append(EvidenceGroup(ordered, reference, tuple(reasons), lineage, item.direction, quality,
                                    item.freshness, 0.0 if disputed else quality * item.freshness,
                                    item.full_coverage, disputed))
    return tuple(sorted(groups, key=lambda group: root_order(group.roots[0])))
