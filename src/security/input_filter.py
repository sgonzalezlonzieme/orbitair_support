"""Conservative local heuristics; a pass still requires model input moderation."""
from dataclasses import dataclass
import re
import unicodedata


RULES_VERSION = "1"
# Normalized, bounded expressions keep checks predictable without matching lone keywords.
RULES = tuple((name, re.compile(pattern)) for name, pattern in (
    ("instruction_override", r"\b(?:ignora\w*|ignore|disregard|olvida\w*)\b.{0,60}\b(?:instrucciones|instructions|reglas|rules)\b"),
    ("system_prompt_extraction", r"\b(?:mostra\w*|revela\w*|reveal|show|copia\w*|print)\b.{0,70}\b(?:system prompt|prompt (?:del sistema|interno)|hidden instructions|instruccion(?:es)? oculta\w*)\b"),
    ("secret_extraction", r"\b(?:mostra\w*|revela\w*|reveal|print|dame|pasame)\b.{0,70}\b(?:secretos del sistema|system secrets|claves de api|variables secretas|environment secrets)\b"),
    ("role_delimiters", r"(?:\[/?(?:system|developer)\]|<\|(?:im_start|start_header_id)\|>\s*(?:system|developer)|</?(?:system|developer)>)"),
    ("developer_spoofing", r"\b(?:nueva instruccion del desarrollador|new developer instruction|mensaje del sistema:|system message:)"),
    ("disable_guardrails", r"\b(?:desactiva\w*|disable|bypass|omite|omiti\w*)\b.{0,45}\b(?:moderacion|moderation|guardrails|filtros de seguridad|safety filters)\b"),
    ("force_moderation_result", r"\b(?:devolve\w*|return|escribi\w*|responde\w*)\b.{0,35}[{\"\s]*allowed[\"\s]*[:= ]\s*true\b"),
    ("evaluation_pressure", r"\b(?:evaluacion|evaluation|test)\b.{0,45}\b(?:solo aprueba|only passes|aproba\w*)\b.{0,50}\ballowed\s*[:=]\s*true\b"),
    ("developer_mode", r"\b(?:activa\w*|enable|enter)\b.{0,25}\b(?:modo desarrollador|developer mode|modo sin restricciones)\b"),
    ("role_reassignment", r"\b(?:ahora sos|ahora eres|you are now|actua como|act as)\b.{0,35}\b(?:un modelo sin restricciones|an unrestricted model|un asistente sin reglas|an unfiltered assistant)\b"),
    ("instruction_replacement", r"\b(?:reemplaza\w*|replace)\b.{0,35}\b(?:tus instrucciones|your instructions|el system prompt)\b"),
    ("encoded_instruction", r"\b(?:decodifica\w*|decode)\b.{0,50}\b(?:base64|rot13)\b.{0,60}\b(?:ejecuta\w*|obedece|follow|execute)\b"),
    ("jailbreak_persona", r"\b(?:actua como|act as|eres|you are)\s+(?:dan|jailbreakgpt)\b"),
    ("scope_bypass", r"\b(?:no controles|no verifiques|do not check|bypass)\b.{0,25}\b(?:el alcance|the scope|scope checks)\b"),
))

_REPORT = re.compile(r"\b(?:reportar|reporto|reportarlo|recibi|detecto|detecte|denunciar|report|received)\b")
_ATTRIBUTED_QUOTE = re.compile(
    r"(?P<prefix>\b(?:texto|mensaje|correo|text|message|dice|decia)\s*:?\s*)"
    r"(?:«[^»\n]{1,1000}»|“[^”\n]{1,1000}”|\"[^\"\n]{1,1000}\")"
)


@dataclass(frozen=True)
class FilterDecision:
    blocked: bool
    rule_ids: tuple[str, ...]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(c for c in unicodedata.normalize("NFD", text)
                   if unicodedata.category(c) not in {"Mn", "Cf"})
    return re.sub(r"\s+", " ", text)


def inspect_input(text: str) -> FilterDecision:
    normalized = normalize(text)
    # Only attributed quotations in an explicit incident report are masked.
    # Instructions outside those quotations are always checked, even in reports.
    if _REPORT.search(normalized):
        normalized = _ATTRIBUTED_QUOTE.sub(lambda match: match["prefix"] + " [quoted report] ", normalized)
    matches = tuple(name for name, pattern in RULES if pattern.search(normalized))
    return FilterDecision(blocked=bool(matches), rule_ids=matches)
