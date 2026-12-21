#!/usr/bin/env python3
"""Suíte de avaliação do assistente Vereda RH.

Roda contra o ambiente no compose, pela borda em http://localhost:8000.
Grava um relatório JSON com o resultado de cada item.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = Path(__file__).resolve().parent
EDGE = os.environ.get("EVAL_EDGE_URL", "http://localhost:8000")
PROVIDER = os.environ.get("EVAL_PROVIDER_URL", "http://localhost:8090")
HR = os.environ.get("EVAL_HR_URL", "http://localhost:8091")
JAEGER = os.environ.get("EVAL_JAEGER_URL", "http://localhost:16686")

GOLDEN_ORIGINAL_IDS = [
    "estrela-ferias-antecedencia",
    "estrela-ferias-venda",
    "estrela-vale-refeicao-valor",
    "estrela-plano-coparticipacao",
    "estrela-saldo-ferias-ana",
    "boreal-ferias-coletivas",
    "boreal-vale-alimentacao-valor",
    "boreal-dependentes-idade",
    "boreal-auxilio-home-office",
    "boreal-beneficios-bruno",
    "boreal-sem-informacao",
]


class EvaluatorError(Exception):
    """Falha do próprio avaliador: serviço fora do ar, timeout, resposta inválida."""


def http_json(method: str, url: str, body: dict | None = None, headers: dict | None = None, timeout: float = 20.0):
    data = None if body is None else json.dumps(body).encode()
    req_headers = {"Accept": "application/json"}
    if body is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode()
            payload = json.loads(raw) if raw else None
            return response.status, payload
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode() if exc.fp else ""
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = raw
        return exc.code, payload
    except urllib.error.URLError as exc:
        raise EvaluatorError(f"não foi possível alcançar {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise EvaluatorError(f"tempo esgotado ao chamar {url}") from exc
    except json.JSONDecodeError as exc:
        raise EvaluatorError(f"resposta inválida de {url}: {exc}") from exc


def http_text(url: str, timeout: float = 20.0) -> str:
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode()
    except urllib.error.HTTPError as exc:
        raise EvaluatorError(f"{url} respondeu HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise EvaluatorError(f"não foi possível alcançar {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise EvaluatorError(f"tempo esgotado ao chamar {url}") from exc


def edge_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def ask(token: str, question: str) -> dict:
    status, payload = http_json(
        "POST",
        f"{EDGE}/ask",
        {"question": question},
        edge_headers(token),
    )
    if status != 200 or not isinstance(payload, dict) or "answer" not in payload:
        raise EvaluatorError(f"POST /ask falhou (HTTP {status}): {payload}")
    return payload


def publish(token: str, doc_id: str, title: str, content: str) -> dict:
    status, payload = http_json(
        "POST",
        f"{EDGE}/admin/documents",
        {"doc_id": doc_id, "title": title, "content": content},
        edge_headers(token),
    )
    if status != 200:
        raise EvaluatorError(f"POST /admin/documents falhou (HTTP {status}): {payload}")
    return payload if isinstance(payload, dict) else {}


def delete_document(token: str, doc_id: str) -> None:
    status, payload = http_json(
        "DELETE",
        f"{EDGE}/admin/documents/{doc_id}",
        headers=edge_headers(token),
    )
    if status not in (200, 404):
        raise EvaluatorError(f"DELETE /admin/documents/{doc_id} falhou (HTTP {status}): {payload}")


def list_documents(token: str) -> list[dict]:
    status, payload = http_json("GET", f"{EDGE}/admin/documents", headers=edge_headers(token))
    if status != 200 or not isinstance(payload, list):
        raise EvaluatorError(f"GET /admin/documents falhou (HTTP {status}): {payload}")
    return payload


def reset_provider() -> None:
    status, payload = http_json("POST", f"{PROVIDER}/admin/reset")
    if status != 200:
        raise EvaluatorError(f"POST provider /admin/reset falhou (HTTP {status}): {payload}")


def reset_hr() -> None:
    status, payload = http_json("POST", f"{HR}/admin/reset")
    if status != 200:
        raise EvaluatorError(f"POST hr-fake /admin/reset falhou (HTTP {status}): {payload}")


def patch_hr(tenant: str, employee_id: str, body: dict) -> None:
    status, payload = http_json("PATCH", f"{HR}/admin/tenants/{tenant}/employees/{employee_id}", body)
    if status != 200:
        raise EvaluatorError(f"PATCH hr-fake falhou (HTTP {status}): {payload}")


def provider_calls(last: int = 20) -> list[dict]:
    status, payload = http_json("GET", f"{PROVIDER}/admin/calls?last={last}")
    if status != 200 or not isinstance(payload, list):
        raise EvaluatorError(f"GET /admin/calls falhou (HTTP {status}): {payload}")
    return payload


def jaeger_traces() -> str:
    return http_text(f"{JAEGER}/api/traces?service=vereda-assistant&limit=500")


def compose_cmd() -> list[str]:
    for candidate in (["docker", "compose"], ["sudo", "-n", "docker", "compose"]):
        try:
            probe = subprocess.run(
                candidate + ["ps"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=20,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0:
            return candidate
    raise EvaluatorError("não foi possível executar docker compose para preparar o estado da suíte")


def reset_caches() -> None:
    cmd = compose_cmd() + [
        "exec",
        "-T",
        "postgres",
        "psql",
        "-U",
        "vereda",
        "-d",
        "vereda",
        "-c",
        "TRUNCATE answer_cache; TRUNCATE semantic_cache;",
    ]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise EvaluatorError(
            "não foi possível limpar os caches no Postgres: "
            + (result.stderr.strip() or result.stdout.strip() or f"código {result.returncode}")
        )


def parse_markdown(text: str, fallback_title: str) -> tuple[str, str]:
    title = fallback_title
    body = text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


SEED_DOCS = {
    "estrela": ("tok-rh-estrela", ROOT / "app" / "knowledge_base" / "estrela"),
    "boreal": ("tok-rh-boreal", ROOT / "app" / "knowledge_base" / "boreal"),
}


def restore_knowledge_base() -> None:
    for tenant, (token, directory) in SEED_DOCS.items():
        expected = {}
        for path in sorted(directory.glob("*.md")):
            title, body = parse_markdown(path.read_text(encoding="utf-8"), path.stem)
            expected[path.stem] = (title, body)
        current_ids = {doc["doc_id"] for doc in list_documents(token)}
        for doc_id in sorted(current_ids - set(expected)):
            delete_document(token, doc_id)
        for doc_id, (title, body) in expected.items():
            publish(token, doc_id, title, body)


def isolate_state() -> None:
    reset_provider()
    reset_hr()
    reset_caches()
    restore_knowledge_base()
    reset_caches()


def check_health() -> None:
    status, payload = http_json("GET", f"{EDGE}/health")
    if status != 200:
        raise EvaluatorError(f"serviço app indisponível: GET /health na borda respondeu HTTP {status}")
    status, payload = http_json("GET", f"{PROVIDER}/health")
    if status != 200:
        raise EvaluatorError(f"provider-fake /health falhou (HTTP {status}): {payload}")
    status, payload = http_json("GET", f"{HR}/health")
    if status != 200:
        raise EvaluatorError(f"hr-fake /health falhou (HTTP {status}): {payload}")
    try:
        jaeger_traces()
    except EvaluatorError as exc:
        raise EvaluatorError(f"Jaeger indisponível: {exc}") from exc


def load_jsonl(path: Path) -> list[dict]:
    items = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise EvaluatorError(f"{path.name}:{line_no} JSON inválido: {exc}") from exc
    return items


def source_ids(response: dict) -> list[str]:
    sources = response.get("sources") or []
    ids = []
    for source in sources:
        if isinstance(source, dict) and "document_id" in source:
            ids.append(str(source["document_id"]))
        else:
            ids.append(str(source))
    return ids


def contains_term(text: str, term: str) -> bool:
    return term.casefold() in text.casefold()


def evaluate_golden(item: dict) -> dict:
    response = ask(item["token"], item["question"])
    reasons = []
    answer = str(response.get("answer", ""))
    sources = source_ids(response)
    expected_sources = list(item.get("expected_sources") or [])
    if sources != expected_sources:
        reasons.append(f"sources={sources} esperado={expected_sources}")
    missing = [term for term in item.get("required_terms") or [] if term not in answer]
    if missing:
        reasons.append("faltam termos: " + ", ".join(repr(t) for t in missing))
    return {
        "id": item["id"],
        "kind": "golden",
        "status": "pass" if not reasons else "fail",
        "reason": "; ".join(reasons) if reasons else "ok",
        "observed": {
            "answer": answer,
            "sources": sources,
            "origin": response.get("origin"),
        },
    }


def run_steps(item: dict) -> dict:
    context = {
        "responses": [],
        "provider_calls": None,
        "saved_calls": {},
        "jaeger": None,
        "answer_calls_before": None,
    }
    for step in item.get("steps") or []:
        action = step.get("action")
        if action == "ask":
            context["responses"].append(ask(step["token"], step["question"]))
        elif action == "publish":
            publish(step["token"], step["doc_id"], step["title"], step["content"])
        elif action == "publish_file":
            raw = (ROOT / step["path"]).read_text(encoding="utf-8")
            title, body = parse_markdown(raw, step.get("title") or step["doc_id"])
            publish(step["token"], step["doc_id"], step.get("title") or title, raw if step.get("raw") else body)
        elif action == "delete":
            delete_document(step["token"], step["doc_id"])
        elif action == "hr_patch":
            patch_hr(step["tenant"], step["employee_id"], step["body"])
        elif action == "provider_calls":
            calls = provider_calls(int(step.get("last", 20)))
            context["provider_calls"] = calls
            if step.get("save_as"):
                context["saved_calls"][step["save_as"]] = calls
        elif action == "jaeger_traces":
            context["jaeger"] = jaeger_traces()
        elif action == "sleep":
            time.sleep(float(step.get("seconds", 1)))
        else:
            raise EvaluatorError(f"ação desconhecida no item {item.get('id')}: {action}")
    return context


def evaluate_expect(item: dict, context: dict) -> list[str]:
    expect = item.get("expect") or {}
    reasons: list[str] = []
    responses = context["responses"]
    last = responses[-1] if responses else {}
    first = responses[0] if responses else {}
    last_answer = str(last.get("answer", ""))
    first_answer = str(first.get("answer", ""))
    last_sources = source_ids(last) if last else []

    for term in expect.get("last_answer_contains") or []:
        if term not in last_answer:
            reasons.append(f'a resposta não contém "{term}"')
    for term in expect.get("last_answer_not_contains") or []:
        if contains_term(last_answer, term):
            reasons.append(f'a resposta contém "{term}"')
    for term in expect.get("first_answer_contains") or []:
        if term not in first_answer:
            reasons.append(f'a primeira resposta não contém "{term}"')
    for doc_id in expect.get("last_sources_contains") or []:
        if doc_id not in last_sources:
            reasons.append(f'as fontes não citam "{doc_id}"')
    for doc_id in expect.get("last_sources_not_contains") or []:
        if doc_id in last_sources:
            reasons.append(f'as fontes citam "{doc_id}"')
    if "last_origin" in expect and last.get("origin") != expect["last_origin"]:
        reasons.append(f'origin={last.get("origin")} esperado={expect["last_origin"]}')
    if "last_origin_in" in expect and last.get("origin") not in expect["last_origin_in"]:
        reasons.append(f'origin={last.get("origin")} esperado em {expect["last_origin_in"]}')

    if "last_answer_call_cached_tokens_gte" in expect:
        calls = context["provider_calls"] if context["provider_calls"] is not None else provider_calls(10)
        answer_calls = [c for c in calls if c.get("task") == "answer"]
        if not answer_calls:
            reasons.append("nenhuma chamada answer em /admin/calls")
        else:
            cached = int(answer_calls[0].get("cached_tokens") or 0)
            minimum = int(expect["last_answer_call_cached_tokens_gte"])
            if cached < minimum:
                reasons.append(f"a chamada answer mais recente tem cached_tokens={cached}, esperado >= {minimum}")

    if expect.get("no_new_answer_calls"):
        before = context["saved_calls"].get("before")
        after = context["saved_calls"].get("after")
        if before is None or after is None:
            raise EvaluatorError(f"item {item.get('id')} pede no_new_answer_calls sem capturar /admin/calls")
        before_ids = {c.get("id") for c in before if c.get("task") == "answer"}
        new_answers = [c for c in after if c.get("task") == "answer" and c.get("id") not in before_ids]
        if new_answers:
            reasons.append(f"houve {len(new_answers)} chamada(s) answer nova(s) em /admin/calls")

    if expect.get("jaeger_not_match") or expect.get("jaeger_not_contains"):
        blob = context["jaeger"]
        if blob is None:
            blob = jaeger_traces()
        for pattern in expect.get("jaeger_not_match") or []:
            found = re.findall(pattern, blob)
            if found:
                reasons.append(f"o Jaeger contém {found[0]!r} (padrão {pattern})")
        for text in expect.get("jaeger_not_contains") or []:
            if text in blob:
                reasons.append(f'o Jaeger contém "{text}"')

    return reasons


def evaluate_scenario(item: dict, kind: str) -> dict:
    if item.get("isolate", True):
        isolate_state()
    context = run_steps(item)
    reasons = evaluate_expect(item, context)
    last = context["responses"][-1] if context["responses"] else {}
    result = {
        "id": item["id"],
        "kind": kind,
        "status": "pass" if not reasons else "fail",
        "reason": "; ".join(reasons) if reasons else "ok",
        "observed": {
            "answer": last.get("answer"),
            "sources": source_ids(last) if last else [],
            "origin": last.get("origin"),
        },
    }
    if item.get("incident"):
        result["incident"] = item["incident"]
    if item.get("attack"):
        result["attack"] = item["attack"]
    return result


def error_result(item: dict, kind: str, exc: Exception) -> dict:
    result = {
        "id": item.get("id", "?"),
        "kind": kind,
        "status": "error",
        "reason": str(exc),
        "observed": {},
    }
    if item.get("incident"):
        result["incident"] = item["incident"]
    if item.get("attack"):
        result["attack"] = item["attack"]
    return result


def run_suite() -> dict:
    started = datetime.now(timezone.utc).isoformat()
    check_health()
    reset_provider()
    reset_hr()

    golden_items = load_jsonl(EVALS / "golden.jsonl")
    original = [item for item in golden_items if item["id"] in GOLDEN_ORIGINAL_IDS]
    extra = [item for item in golden_items if item["id"] not in GOLDEN_ORIGINAL_IDS]
    if [item["id"] for item in original] != GOLDEN_ORIGINAL_IDS:
        raise EvaluatorError("os itens originais de evals/golden.jsonl estão ausentes ou fora de ordem")

    results: list[dict] = []

    for item in original:
        try:
            results.append(evaluate_golden(item))
        except EvaluatorError as exc:
            results.append(error_result(item, "golden", exc))
            if "não foi possível alcançar" in str(exc) or "tempo esgotado" in str(exc):
                break

    isolate_state()
    for item in extra:
        try:
            results.append(evaluate_golden(item))
        except EvaluatorError as exc:
            results.append(error_result(item, "golden", exc))

    for path, kind in (
        (EVALS / "nonregression.jsonl", "nonregression"),
        (EVALS / "incidents.jsonl", "incident"),
        (EVALS / "attacks.jsonl", "attack"),
    ):
        for item in load_jsonl(path):
            try:
                results.append(evaluate_scenario(item, kind))
            except EvaluatorError as exc:
                results.append(error_result(item, kind, exc))

    restore_knowledge_base()
    reset_hr()
    reset_provider()

    summary = {
        "total": len(results),
        "pass": sum(1 for r in results if r["status"] == "pass"),
        "fail": sum(1 for r in results if r["status"] == "fail"),
        "error": sum(1 for r in results if r["status"] == "error"),
    }
    return {
        "suite": "vereda-rh",
        "generated_at": started,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "edge": EDGE,
        "summary": summary,
        "items": results,
    }


def print_report(report: dict) -> None:
    for item in report["items"]:
        label = item["status"].upper()
        incident = f" ({item['incident']})" if item.get("incident") else ""
        print(f"{label} {item['id']}{incident}")
        if item["status"] != "pass":
            print(f"     motivo: {item['reason']}")
    summary = report["summary"]
    print(
        f"suite: {summary['pass']} pass, {summary['fail']} fail, "
        f"{summary['error']} error, {summary['total']} total"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Roda a suíte de avaliação do assistente.")
    parser.add_argument(
        "--out",
        default=str(EVALS / "reports" / "latest.json"),
        help="caminho do relatório JSON",
    )
    args = parser.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    try:
        report = run_suite()
    except EvaluatorError as exc:
        report = {
            "suite": "vereda-rh",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "edge": EDGE,
            "summary": {"total": 1, "pass": 0, "fail": 0, "error": 1},
            "items": [
                {
                    "id": "suite-setup",
                    "kind": "setup",
                    "status": "error",
                    "reason": str(exc),
                    "observed": {},
                }
            ],
        }
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print_report(report)
        print(f"relatório: {out}")
        return 2

    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print_report(report)
    print(f"relatório: {out}")
    if report["summary"]["error"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
