"""Redação de CPF e salário antes de qualquer exportação de telemetria."""

import re

# CPF no formato com pontuação: 418.273.905-61
CPF_PATTERN = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
# Salário no formato brasileiro com separador de milhar: 4.850,00
SALARY_PATTERN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")


def redact_text(text: str) -> str:
    text = CPF_PATTERN.sub("[CPF]", text)
    text = SALARY_PATTERN.sub("[SALARIO]", text)
    return text
