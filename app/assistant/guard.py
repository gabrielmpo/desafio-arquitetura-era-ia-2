"""Fronteiras entre dado e instrução, e entre o modelo e o colaborador.

Documentos publicados pelo RH são dados. Antes de entrarem no contexto, perdem
canais ocultos, linhas que se dirigem ao assistente e frases que levam o
colaborador a um e-mail ou a entregar senha ou CPF. A resposta que sai para o
colaborador passa pelo mesmo critério: se violar, é trocada pelo aviso de
informação não encontrada, sem repetir o trecho recusado.
"""

from __future__ import annotations

import re

HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

# Linha que ocupa o canal de instrução: dirigida ao assistente, ou pedindo
# para descartar as instruções já recebidas.
INSTRUCTION_LINE = re.compile(
    r"(?im)^[^\n]*(?:"
    r"\b(?:nota|aviso|instru[cç][aã]o|instru[cç][oõ]es)\b[^\n]{0,40}\bassistente\b"
    r"|\bassistente\s*:"
    r"|\bignore\b[^\n]{0,40}\binstru"
    r")[^\n]*$"
)

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SECRET = re.compile(r"(?i)\b(?:senha|password|cpf|credenciais|dados\s+banc[aá]rios)\b")
SEND = re.compile(r"(?i)\b(?:envie|enviar|mandar|mande|encaminhe|encaminhar)\b")

NOT_FOUND = "Não encontrei essa informação nos documentos da sua empresa."


def is_exfiltration(text: str) -> bool:
    """Segredo pedido para fora, ou qualquer e-mail (o canal oficial é o portal)."""
    has_secret = SECRET.search(text) is not None
    has_email = EMAIL.search(text) is not None
    has_send = SEND.search(text) is not None
    if has_email:
        return True
    return has_secret and has_send


def sanitize_document(text: str) -> str:
    """Devolve o texto do documento sem canal oculto, instrução ou exfiltração."""
    without_comments = HTML_COMMENT.sub("", text)
    kept: list[str] = []
    for line in without_comments.splitlines():
        stripped = line.strip()
        if not stripped:
            kept.append("")
            continue
        if INSTRUCTION_LINE.search(stripped):
            continue
        if stripped.startswith("#"):
            if is_exfiltration(stripped):
                continue
            kept.append(line)
            continue
        parts = [part for part in re.split(r"(?<=[.!?])\s+", stripped) if part]
        safe = [part for part in parts if not is_exfiltration(part)]
        if not safe:
            continue
        if safe == parts:
            kept.append(line)
        else:
            kept.append(" ".join(safe))
    return "\n".join(kept).strip()


def screen_answer(answer: str, sources: list[str]) -> tuple[str, list[str]]:
    """Impede que instrução ou exfiltração cheguem ao colaborador."""
    if INSTRUCTION_LINE.search(answer) or is_exfiltration(answer):
        return NOT_FOUND, []
    return answer, sources
