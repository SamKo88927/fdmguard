"""Compare print options: function gates first, print quality second.

Input (YAML or JSON)::

    print_metrics: [support_pct, hole_error_mm, print_time_min]   # lower is better (optional; this is the default)
    gates: {max_extra_hardware: 4, max_geometry_change: major}   # optional
    options:
      - name: original
        original: true              # exactly the author's geometry; required in the file
        geometry_change: none       # none | minor | major
        extra_hardware: 0           # screws, pins, inserts added
        insertion: pass             # pass | fail | unknown, or a check spec (see README)
        necks: pass
        strips: pass
        stability: pass             # printable without toppling (bed contact)
        support_pct: 22
        print_time_min: 95

Rules:
1. A gate value that is missing or "unknown" is UNVERIFIED, never a pass.
2. Only options that pass every function gate are ranked.
3. The recommendation defaults to the least-change passing option (geometry
   change, then extra hardware). Another option replaces it only if it is no
   worse on function cost AND better or equal on every print metric and
   strictly better on at least one (Pareto).
4. The table is always shown. A human makes the decision.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GATES = ("insertion", "necks", "strips", "stability")  # stability = printable without toppling
CHANGE_RANK = {"none": 0, "minor": 1, "major": 2}
DEFAULT_METRICS = ["support_pct", "hole_error_mm", "print_time_min"]


class TradeoffError(ValueError):
    pass


@dataclass
class Option:
    name: str
    original: bool
    geometry_change: str
    extra_hardware: int
    gates: dict[str, str]  # PASS / FAIL / UNVERIFIED
    metrics: dict[str, float | None]
    gate_notes: list[str] = field(default_factory=list)

    @property
    def change_rank(self) -> int:
        return CHANGE_RANK[self.geometry_change]

    @property
    def function_cost(self) -> tuple[int, int]:
        return (self.change_rank, self.extra_hardware)

    def gate_status(self, limits: dict[str, Any]) -> str:
        vals = list(self.gates.values())
        if limits.get("max_extra_hardware") is not None and self.extra_hardware > limits["max_extra_hardware"]:
            return "FAIL"
        mgc = limits.get("max_geometry_change")
        if mgc is not None and self.change_rank > CHANGE_RANK[mgc]:
            return "FAIL"
        if "FAIL" in vals:
            return "FAIL"
        if "UNVERIFIED" in vals:
            return "UNVERIFIED"
        return "PASS"


def _gate_value(value: Any, base: Path, notes: list[str]) -> str:
    if isinstance(value, bool):
        return "PASS" if value else "FAIL"
    if value is None:
        return "UNVERIFIED"
    if isinstance(value, str):
        v = value.strip().lower()
        return {"pass": "PASS", "fail": "FAIL"}.get(v, "UNVERIFIED")
    if isinstance(value, dict):
        ok, note = run_check_spec(value, base)
        notes.append(note)
        return "PASS" if ok else "FAIL"
    return "UNVERIFIED"


def _spec_path(path, base: Path):
    """A path in an options file: a list of legs, or a file name relative to the options file."""
    if isinstance(path, str) and path.strip()[:1] not in "[{":
        return str(base / path)
    return path


def run_check_spec(spec: dict, base: Path) -> tuple[bool, str]:
    """Run a check described in the options file. Paths are relative to the file."""
    from .geometry import load_mesh

    kind = spec.get("check")
    if kind == "insertion":
        from .insertion import Box, check_insertion

        moving = load_mesh(base / spec["moving"])
        fixed = {Path(p).stem: load_mesh(base / p) for p in spec["fixed"]}
        allowed = [Box.parse(b) for b in spec.get("allowed", [])]
        r = check_insertion(
            moving,
            fixed,
            spec.get("direction", [0, 0, -1]),
            float(spec.get("travel", 20)),
            float(spec.get("step", 0.25)),
            float(spec.get("grow", 0.1)),
            allowed,
            spec.get("grow_mode", "inplane"),
            float(spec.get("max_snap_length", 12.0)),
            path=_spec_path(spec.get("path"), base),
        )
        return (
            r.passed,
            f"insertion: seated-only {'PASS' if r.seated_pass else 'FAIL'}, path {'PASS' if r.passed else 'FAIL'}",
        )
    if kind == "necks":
        from .necks import check_necks

        r = check_necks(load_mesh(base / spec["mesh"]), float(spec.get("radius", 0.7)))
        return r.passed, f"necks: {r.status} ({r.chunks} chunks / {r.components} bodies)"
    if kind == "strips":
        from .strips import check_strips

        r = check_strips(load_mesh(base / spec["mesh"]), float(spec.get("width", 1.6)), up=spec.get("up", "z"))
        return r.passed, f"strips: {'PASS' if r.passed else 'FAIL'} ({r.thin_fraction:.0%} thin)"
    if kind == "stability":
        from .stability import check_stability

        r = check_stability(
            load_mesh(base / spec["mesh"]),
            up=spec.get("up", "z"),
            min_contact=float(spec.get("min_contact", 20)),
            max_slenderness=float(spec.get("max_slenderness", 10)),
        )
        return r.passed, (
            f"stability: {'PASS' if r.passed else 'FAIL'} (bed contact {r.first_layer:.1f} mm^2, "
            f"height {r.height:.1f} mm, height/width {r.slenderness:.1f})"
        )
    raise TradeoffError(f"unknown check {kind!r} (use insertion, necks, strips or stability)")


def load_options(path: str | Path) -> tuple[list[Option], dict[str, Any], list[str]]:
    path = Path(path)
    text = path.read_text()
    if path.suffix.lower() == ".json":
        data = json.loads(text)
    else:
        import yaml

        data = yaml.safe_load(text)
    if not isinstance(data, dict) or not data.get("options"):
        raise TradeoffError("file needs an 'options' list")
    metrics = list(data.get("print_metrics") or DEFAULT_METRICS)
    limits = dict(data.get("gates") or {})
    opts: list[Option] = []
    for raw in data["options"]:
        if "name" not in raw:
            raise TradeoffError("every option needs a name")
        gc = str(raw.get("geometry_change", "none" if raw.get("original") else "major")).lower()
        if gc not in CHANGE_RANK:
            raise TradeoffError(f"{raw['name']}: geometry_change must be none, minor or major")
        notes: list[str] = []
        gates = {g: _gate_value(raw.get(g), path.parent, notes) for g in GATES}
        mvals = {m: (float(raw[m]) if raw.get(m) is not None else None) for m in metrics}
        opts.append(
            Option(
                raw["name"],
                bool(raw.get("original", False)),
                gc,
                int(raw.get("extra_hardware", 0)),
                gates,
                mvals,
                notes,
            )
        )
    if not any(o.original for o in opts):
        raise TradeoffError("no option is marked 'original: true'. Always include the unchanged author geometry.")
    return opts, limits, metrics


def _dominates(a: Option, b: Option, metrics: list[str]) -> bool:
    better = False
    for m in metrics:
        va, vb = a.metrics.get(m), b.metrics.get(m)
        if va is None or vb is None:
            return False
        if va > vb:
            return False
        if va < vb:
            better = True
    return better


@dataclass
class Decision:
    table: str
    recommended: Option | None
    reason: str
    passing: list[Option]


def decide(opts: list[Option], limits: dict[str, Any], metrics: list[str]) -> Decision:
    status = {o.name: o.gate_status(limits) for o in opts}
    passing = [o for o in opts if status[o.name] == "PASS"]
    passing.sort(key=lambda o: (o.function_cost, not o.original))
    reasons: list[str] = []
    original = next(o for o in opts if o.original)
    if status[original.name] != "PASS":
        failed = [g for g, v in original.gates.items() if v != "PASS"]
        reasons.append(
            f"The unchanged original does not pass the function gates ({status[original.name]}: {', '.join(failed) or 'limits'})."
        )
    rec: Option | None = None
    if passing:
        rec = passing[0]
        reasons.append(f"'{rec.name}' is the least-change option that passes every function gate.")
        for o in passing[1:]:
            if o.function_cost <= rec.function_cost and _dominates(o, rec, metrics):
                reasons.append(
                    f"'{o.name}' is no worse on function cost and better on print metrics, so it is preferred."
                )
                rec = o
        others = [o.name for o in passing if o is not rec]
        if others:
            reasons.append(
                f"Also passing: {', '.join(others)}. They change more or are not better on every print metric."
            )
    else:
        reasons.append("No option passes every function gate. Do not print any of them as-is.")

    # print rank: passing options only, by print metrics in the listed priority order (lower is better)
    by_print = sorted(passing, key=lambda o: [(o.metrics[m] is None, o.metrics[m] or 0.0) for m in metrics])
    head = ["option", *GATES, "extra hardware", "geometry change", "function gates"]
    head += metrics + ["print rank", "suggested"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    order = passing + [o for o in opts if o not in passing]
    for o in order:
        rank = str(by_print.index(o) + 1) if o in passing else "- (gated out)"
        cells = [
            o.name + (" (original)" if o.original and "original" not in o.name.lower() else ""),
            *(o.gates[g] for g in GATES),
        ]
        cells += [str(o.extra_hardware), o.geometry_change, status[o.name]]
        cells += ["" if o.metrics[m] is None else f"{o.metrics[m]:g}" for m in metrics]
        cells += [rank, "yes" if o is rec else ""]
        lines.append("| " + " | ".join(cells) + " |")
    notes = [f"- {o.name}: {n}" for o in opts for n in o.gate_notes]
    table = "\n".join(lines) + ("\n\nChecks run:\n" + "\n".join(notes) if notes else "")
    reasons.append("This is a suggestion. Show this table to a human and let them decide.")
    return Decision(table, rec, " ".join(reasons), passing)
