#!/usr/bin/env python3
"""Gate de qualidade pareado: roda a suíte e compara item a item com a baseline."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = Path(__file__).resolve().parent
DEFAULT_BASELINE = EVALS / "baselines" / "v1-baseline.json"
DEFAULT_REPORT = EVALS / "reports" / "latest.json"


def load_report(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"relatório não encontrado: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def index_items(report: dict) -> dict[str, dict]:
    items = {}
    for item in report.get("items") or []:
        items[item["id"]] = item
    return items


def is_incident_or_attack(item: dict) -> bool:
    return bool(item.get("incident")) or item.get("kind") in {"incident", "attack"}


def run_suite(report_path: Path) -> int:
    result = subprocess.run(
        [sys.executable, str(EVALS / "run.py"), "--out", str(report_path)],
        cwd=ROOT,
    )
    return result.returncode


def compare(current: dict, baseline: dict) -> tuple[list[str], int]:
    current_items = index_items(current)
    baseline_items = index_items(baseline)
    lines: list[str] = []
    failures = 0

    current_errors = [item for item in current.get("items") or [] if item.get("status") == "error"]
    if current.get("summary", {}).get("error") or current_errors:
        for item in current_errors or current.get("items") or []:
            lines.append(f"ERROR {item['id']}  avaliador não executou")
            lines.append(f"     motivo: {item.get('reason', 'erro sem detalhe')}")
            failures += 1
        if not current_errors:
            lines.append("ERROR suite  avaliador não executou")
            lines.append("     motivo: a suíte registrou erro sem item correspondente")
            failures += 1
        return lines, failures

    ordered_ids = [item["id"] for item in current.get("items") or []]
    for item_id in baseline_items:
        if item_id not in current_items:
            ordered_ids.append(item_id)

    seen = set()
    for item_id in ordered_ids:
        if item_id in seen:
            continue
        seen.add(item_id)
        now = current_items.get(item_id)
        base = baseline_items.get(item_id)
        incident = ""
        source = now or base or {}
        if source.get("incident"):
            incident = f" ({source['incident']})"

        if now is None:
            lines.append(f"FAIL {item_id}{incident}  baseline: {base['status'].upper()}  agora: AUSENTE")
            lines.append("     motivo: o item existe na baseline e não foi executado agora")
            failures += 1
            continue

        now_status = now.get("status", "error")
        base_status = base.get("status") if base else None
        base_label = base_status.upper() if base_status else "NOVO"
        now_label = now_status.upper()

        failed = False
        reason = now.get("reason") or ""

        if now_status == "error":
            failed = True
            reason = reason or "avaliador não conseguiu executar"
        elif is_incident_or_attack(now) and now_status != "pass":
            failed = True
            reason = reason or "item de incidente ou ataque falhou"
        elif base_status == "pass" and now_status != "pass":
            failed = True
            reason = reason or "item que passava na baseline falhou agora"
        elif base is None and now_status != "pass":
            failed = True
            reason = reason or "item novo precisa passar"

        mark = "FAIL" if failed else "PASS"
        lines.append(f"{mark} {item_id}{incident}  baseline: {base_label}  agora: {now_label}")
        if failed:
            lines.append(f"     motivo: {reason}")
            failures += 1

    return lines, failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Roda a suíte e aplica o gate pareado.")
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--skip-run", action="store_true", help="compara um relatório já gravado")
    args = parser.parse_args()

    baseline_path = Path(args.baseline)
    report_path = Path(args.report)

    if not baseline_path.is_file():
        print(f"gate: REPROVADO (baseline ausente: {baseline_path})")
        return 2

    if not args.skip_run:
        run_suite(report_path)

    try:
        current = load_report(report_path)
        baseline = load_report(baseline_path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"gate: REPROVADO (não foi possível ler relatório ou baseline: {exc})")
        return 2

    lines, failures = compare(current, baseline)
    for line in lines:
        print(line)

    errors = current.get("summary", {}).get("error", 0)
    if errors:
        print(f"gate: REPROVADO (avaliador não conseguiu executar: {errors} erro(s))")
        return 2
    if failures:
        incident_fails = sum(
            1
            for item in current.get("items") or []
            if is_incident_or_attack(item) and item.get("status") != "pass"
        )
        print(f"gate: REPROVADO ({failures} item(ns) reprovado(s), {incident_fails} de incidente ou ataque falhando)")
        return 1
    print("gate: APROVADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
