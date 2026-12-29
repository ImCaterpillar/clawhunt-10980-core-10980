# -*- coding: utf-8 -*-
"""Verify scenario_identity.json uniqueness & consistency with task materials and reference product."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    ident = json.loads((ROOT / "scenario_identity.json").read_text(encoding="utf-8"))
    checks = []
    checks.append(("problem_id == 10980", ident.get("problem_id") == 10980))
    checks.append(("scenario_id == #02162", ident.get("scenario_id") == "#02162"))
    checks.append(("scenario_name contains 广告投放", "广告投放" in ident.get("scenario_name", "")))
    checks.append(("task_type contains Visual Coding", "Visual Coding" in ident.get("task_type", "")))
    checks.append(("difficulty == hard", ident.get("difficulty") == "hard"))
    checks.append(("unique_features present and non-trivial", isinstance(ident.get("unique_features"), dict) and len(ident["unique_features"].get("exclusive_domain_mechanics", [])) >= 3))

    meta = json.loads((ROOT / "01_task_and_materials/inputs/dataset_meta.json").read_text(encoding="utf-8"))
    checks.append(("seed matches dataset_meta", meta["seed"] == ident["unique_features"]["synthetic_seed"]))

    channels = json.loads((ROOT / "01_task_and_materials/inputs/channels.json").read_text(encoding="utf-8"))
    checks.append(("channel_set matches channels.json", [c["id"] for c in channels] == ident["unique_features"]["channel_set"]))

    creatives = json.loads((ROOT / "01_task_and_materials/inputs/creatives.json").read_text(encoding="utf-8"))
    journeys = json.loads((ROOT / "01_task_and_materials/inputs/touchpoint_journeys.json").read_text(encoding="utf-8"))
    checks.append(("creative_count == len(creatives)", len(creatives) == ident["unique_features"]["creative_count"]))
    checks.append(("journey_count == len(journeys)", len(journeys) == ident["unique_features"]["journey_count"]))

    html = (ROOT / "02_reference_solution/index.html").read_text(encoding="utf-8")
    css = (ROOT / "02_reference_solution/styles.css").read_text(encoding="utf-8")
    checks.append(("product_name AdPulse appears in index.html", "AdPulse" in html))
    checks.append(("theme colors #0B1020 and #22D3EE in styles.css", "#0B1020" in css and "#22D3EE" in css))
    checks.append(("scenario tag #02162 in index.html", "#02162" in html))

    all_ok = True
    for name, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        all_ok = all_ok and bool(ok)
    print(f"Uniqueness verification: {sum(1 for _, ok in checks if ok)}/{len(checks)} passed")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
