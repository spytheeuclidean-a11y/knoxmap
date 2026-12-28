"""Build-local diagnostics. Record observations, never feed them back into planning."""
from __future__ import annotations

from collections import Counter


class DecisionLog:
    """Collect final outcomes in placement order, including cached buildings."""

    def __init__(self):
        self.events = []
        self.counts = Counter()

    def record(self, building, subject, stage, outcome, reason=None, **evidence):
        self.counts[subject, outcome] += 1
        self.events.append(dict(building=building, subject=subject, stage=stage,
                                outcome=outcome, reason=reason, evidence=evidence))

    def add_part(self, audit, prefix, mapped_offset):
        """Stitch references in the same order as the part's mapped door rows."""
        for event in audit.get("planning", {}).get("events", ()):
            evidence = dict(event["evidence"])
            if "mapped_index" in evidence:
                evidence["mapped_index"] += mapped_offset
            self.record(prefix + event["building"], event["subject"], event["stage"],
                        event["outcome"], event["reason"], **evidence)

    def report(self):
        counts = {}
        for (subject, outcome), count in self.counts.items():
            counts.setdefault(subject, {})[outcome] = count
        return {"version": 1, "counts": counts, "events": self.events}


def planning_report(decided, results, mapped):
    """Summarise the final worker results without changing the cache or the flat report."""
    log = DecisionLog()
    for building, result in zip(decided, results):
        if result[3]:
            log.record(building[0], "layout", "build", "failed", "building_layout_failed")
        elif result[6]:
            for problem, count in result[6].items():
                log.record(building[0], "layout", "audit", "warning", problem, occurrences=count)

    for index, item in enumerate(mapped):
        evidence = item.get("_planning", {})
        reason = item["reason"]
        stage = "door_match"
        if reason == "building_layout_failed":
            stage = "build"
        elif reason == "mapped_entrance_closed":
            stage = "source"
        elif reason in ("no_facade_near_mapped_point", "facade_is_shared_wall",
                        "mapped_facade_blocked"):
            stage = "facade"
        elif reason == "no_residential_door_on_facade":
            if evidence.get("sections") == []:
                stage, reason = "section", "no_section_assigned"
            elif evidence.get("matching_doors"):
                reason = "door_already_matched"
        elif reason in ("no_matching_ground_business", "no_commercial_space_on_facade"):
            stage = "business"
        log.record(item["building"], "mapped_entrance", stage, item["status"], reason,
                   mapped_index=index, **evidence)
    return log.report()
