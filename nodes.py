"""Node'y grafu LangGraph dla agenta ofertowego B2B."""

import json
import re
from datetime import date

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

import settings
from prompts import default_provider
from helpers import (
    build_node_output,
    get_available_nodes,
    has_missing_config_groups,
    NODE_FIELD_MAP,
)
from tools import (
    pobierz_liste_klientow,
    pobierz_liste_produktow,
    generuj_oferte,
)

# Odwrócona mapa: pole → node_name  (potrzebne przy "update")
_FIELD_NODE_MAP = {v: k for k, v in NODE_FIELD_MAP.items()}

# Etykiety pól w języku polskim (do historia_zmian)
_FIELD_LABELS: dict[str, str] = {
    "id_klienta":       "klient",
    "id_produktu":      "produkt",
    "id_osoby":         "osoba kontaktowa",
    "id_konfiguracji":  "konfiguracja",
    "id_adresu":        "adresy instalacji",
    "ilosc_sztuk":      "ilość sztuk",
    "data_rozpoczecia": "data rozpoczęcia",
    "czas_trwania":     "czas trwania",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _llm(node_key: str) -> ChatOpenAI:
    model = settings.NODE_MODELS.get(node_key, "gpt-4o-mini")
    return ChatOpenAI(model=model, api_key=settings.OPENAI_API_KEY)


def _call_llm(prompt_name: str, user_content: str, config: RunnableConfig) -> str:
    """Woła LLM z system promptem z Langfuse. Callback z config → jeden trace."""
    system = default_provider.get(prompt_name)
    response = _llm(prompt_name).invoke(
        [SystemMessage(content=system), HumanMessage(content=user_content)],
        config=config,
    )
    return response.content


def _parse_json(text: str) -> dict | list | None:
    """Parsuje JSON z odpowiedzi LLM, obsługuje bloki ```json ... ```."""
    text = text.strip()
    # usuń markdown code block jeśli LLM go dodał
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        text = match.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _state_summary(state: dict) -> str:
    """Zwięzłe podsumowanie stanu do wstrzyknięcia w user prompt klasyfikatora."""
    lines = []
    for field in (
        "id_klienta", "id_produktu", "id_osoby",
        "id_konfiguracji", "id_adresu", "etap",
    ):
        val = state.get(field)
        lines.append(f"  {field}: {'<brak>' if val is None else val}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 0. node_intent_start — bramka intencji, odpala się przed classifierem
# ---------------------------------------------------------------------------

def node_intent_start(state: dict, config: RunnableConfig) -> dict:
    """Mały LLM sprawdza czy wiadomość dotyczy oferty B2B.

    Jeśli tak → zwraca {} (state bez zmian, routing idzie do classifier).
    Jeśli nie → ustawia etap='koniec' z komunikatem o hard stop.
    """
    odpowiedz = state.get("ostatnia_odpowiedz") or ""
    pytanie = state.get("ostatnie_pytanie") or ""

    user_content = (
        f"Kontekst (pytanie agenta):\n{pytanie}\n\n"
        f"Wiadomość użytkownika:\n{odpowiedz}"
    )
    raw = _call_llm("intent_start", user_content, config)
    data = _parse_json(raw) or {}

    if data.get("proceed", True):
        return {}  # wszystko OK, nie zmieniaj stanu

    reason = data.get("reason", "Temat poza zakresem.")
    msg = (
        f"Przepraszam, jestem agentem ofertowym B2B i mogę pomóc wyłącznie "
        f"w przygotowaniu oferty handlowej.\n\n{reason}"
    )
    return {
        "etap": "koniec",
        "messages": [{"role": "assistant", "content": msg}],
    }


# ---------------------------------------------------------------------------
# 1. node_fetch_lists
# ---------------------------------------------------------------------------

def node_fetch_lists(state: dict, config: RunnableConfig) -> dict:
    return {
        "lista_klientow": pobierz_liste_klientow(),
        "lista_produktow": pobierz_liste_produktow(),
        "etap": "zbieranie",
    }


# ---------------------------------------------------------------------------
# 2. node_classifier
# ---------------------------------------------------------------------------

def node_classifier(state: dict, config: RunnableConfig) -> dict:
    user_content = (
        f"Ostatnie pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}\n\n"
        f"Aktualny stan:\n{_state_summary(state)}"
    )
    raw = _call_llm("classifier", user_content, config)
    data = _parse_json(raw) or {}

    intencja = data.get("intencja", "unclear")
    pola_do_update = data.get("pola_do_update") or None

    # sanity: pola_do_update tylko przy "update"
    if intencja != "update":
        pola_do_update = None

    return {"intencja": intencja, "pola_do_update": pola_do_update}


# ---------------------------------------------------------------------------
# 3. node_orchestrator
# ---------------------------------------------------------------------------

def node_orchestrator(state: dict, config: RunnableConfig) -> dict:
    intencja = state.get("intencja")

    if intencja == "accept":
        return {"etap": "podsumowanie"}

    if intencja == "exit":
        return {"etap": "koniec"}

    if intencja == "update":
        pola = list(state.get("pola_do_update") or [])
        # Guardrail: classifier myli "answer na pytanie o konfigurację" z "update konfiguracji".
        # Jeśli agent właśnie pytał o brakujące grupy — to nie jest update, to answer.
        if "id_konfiguracji" in pola and has_missing_config_groups(state):
            pola = [p for p in pola if p != "id_konfiguracji"]
        if not pola:
            return {}  # nic do update'u — traktuj jak answer
        merged: dict = {}
        for field in pola:
            node_name = _FIELD_NODE_MAP.get(field)
            if node_name:
                partial = build_node_output(node_name, None)
                merged.update(partial)
        labels = [_FIELD_LABELS.get(p, p) for p in pola]
        merged["historia_zmian"] = [f"Zmiana: {', '.join(labels)}"]
        return merged

    # "answer" | "unclear" → routing zadba o resztę
    return {}


# ---------------------------------------------------------------------------
# 4. node_klient
# ---------------------------------------------------------------------------

def node_klient(state: dict, config: RunnableConfig) -> dict:
    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}\n\n"
        f"Dostępni klienci:\n{json.dumps(state.get('lista_klientow'), ensure_ascii=False)}"
    )
    raw = _call_llm("node_klient", user_content, config)
    data = _parse_json(raw) or {}
    matched_id = data.get("id")
    valid_ids = {k["id"] for k in (state.get("lista_klientow") or [])}
    if matched_id not in valid_ids:
        matched_id = None
    result = build_node_output("node_klient", matched_id)
    if matched_id is None and data.get("attempted"):
        result["_attempted"] = data["attempted"]
    return result


# ---------------------------------------------------------------------------
# 5. node_produkt
# ---------------------------------------------------------------------------

def node_produkt(state: dict, config: RunnableConfig) -> dict:
    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}\n\n"
        f"Dostępne produkty:\n{json.dumps(state.get('lista_produktow'), ensure_ascii=False)}"
    )
    raw = _call_llm("node_produkt", user_content, config)
    data = _parse_json(raw) or {}
    matched_id = data.get("id")
    valid_ids = {p["id"] for p in (state.get("lista_produktow") or [])}
    if matched_id not in valid_ids:
        matched_id = None
    result = build_node_output("node_produkt", matched_id)
    if matched_id is None and data.get("attempted"):
        result["_attempted"] = data["attempted"]
    return result


# ---------------------------------------------------------------------------
# 6. node_osoba
# ---------------------------------------------------------------------------

def node_osoba(state: dict, config: RunnableConfig) -> dict:
    osoby = (state.get("dane_klienta") or {}).get("osoby_kontaktowe", [])
    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}\n\n"
        f"Dostępne osoby kontaktowe:\n{json.dumps(osoby, ensure_ascii=False)}"
    )
    raw = _call_llm("node_osoba", user_content, config)
    data = _parse_json(raw) or {}
    matched_id = data.get("id")
    valid_ids = {o["id"] for o in osoby}
    if matched_id not in valid_ids:
        matched_id = None
    result = build_node_output("node_osoba", matched_id)
    if matched_id is None and data.get("attempted"):
        result["_attempted"] = data["attempted"]
    return result


# ---------------------------------------------------------------------------
# 7. node_konfiguracja
# ---------------------------------------------------------------------------

def _is_loc_group(grp: dict) -> bool:
    """True jeśli WSZYSTKIE opcje w grupie mają 'LOC' w id — taka grupa jest auto-selekcjonowana."""
    return bool(grp["konfiguracje"]) and all("LOC" in c["id"] for c in grp["konfiguracje"])


def node_konfiguracja(state: dict, config: RunnableConfig) -> dict:
    all_grupy = (state.get("dane_produktu") or {}).get("grupy_konfiguracji", [])
    existing = state.get("id_konfiguracji") or {}

    # LOC grupy: auto-selekcja pierwszej opcji z "LOC" w id — bez angażowania usera
    auto_loc = {
        grp["id"]: next(c["id"] for c in grp["konfiguracje"] if "LOC" in c["id"])
        for grp in all_grupy
        if grp["id"] not in existing and _is_loc_group(grp)
    }

    # Tylko regularne (nie-LOC) brakujące grupy idą do LLM
    merged_auto = {**existing, **auto_loc}
    missing_regular = [grp for grp in all_grupy if grp["id"] not in merged_auto]

    new_matches: dict = {}
    attempted = None
    if missing_regular:
        user_content = (
            f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
            f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}\n\n"
            f"Grupy konfiguracji do dopasowania:\n{json.dumps(missing_regular, ensure_ascii=False)}"
        )
        raw = _call_llm("node_konfiguracja", user_content, config)
        data = _parse_json(raw)
        attempted = data.get("attempted") if isinstance(data, dict) else None
        valid_conf_ids = {
            grp["id"]: {c["id"] for c in grp["konfiguracje"]}
            for grp in missing_regular
        }
        new_matches = {
            k: v for k, v in (data or {}).items()
            if k in valid_conf_ids and v in valid_conf_ids[k]
        } if isinstance(data, dict) else {}

    merged = {**merged_auto, **new_matches} or None
    result = build_node_output("node_konfiguracja", merged if merged else None)
    if not new_matches and attempted:
        result["_attempted"] = attempted
    return result


# ---------------------------------------------------------------------------
# 8. node_adres
# ---------------------------------------------------------------------------

def node_adres(state: dict, config: RunnableConfig) -> dict:
    adresy = (state.get("dane_klienta") or {}).get("adresy", [])
    conf = state.get("id_konfiguracji") or {}
    existing_addr = state.get("id_adresu") or {}

    # LOC konfiguracje bez adresu
    loc_conf_ids = [v for v in conf.values() if "LOC" in v]
    missing_loc = [lid for lid in loc_conf_ids if lid not in existing_addr]

    # Adresy już zajęte przez inne LOC konfiguracje
    used_addr_ids = set(existing_addr.values())
    available_adresy = [a for a in adresy if a["id"] not in used_addr_ids]

    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}\n\n"
        f"LOC konfiguracje bez adresu: {missing_loc}\n\n"
        f"Dostępne adresy (jeszcze nie zajęte):\n{json.dumps(available_adresy, ensure_ascii=False)}"
    )
    raw = _call_llm("node_adres", user_content, config)
    data = _parse_json(raw) or {}

    attempted = data.get("attempted")
    valid_addr_ids = {a["id"] for a in adresy}

    # Walidacja: klucz ∈ missing_loc, wartość ∈ valid_addr_ids, brak powtórek
    used_in_match = set(existing_addr.values())
    new_matches: dict = {}
    for loc_id, addr_id in (data or {}).items():
        if loc_id not in missing_loc:
            continue
        if addr_id not in valid_addr_ids:
            continue
        if addr_id in used_in_match:
            continue
        new_matches[loc_id] = addr_id
        used_in_match.add(addr_id)

    merged = {**existing_addr, **new_matches} if new_matches else (existing_addr if existing_addr else None)
    result = build_node_output("node_adres", merged if merged else None)
    if not new_matches and attempted:
        result["_attempted"] = attempted
    return result


# ---------------------------------------------------------------------------
# 9a. node_ilosc
# ---------------------------------------------------------------------------

def node_ilosc(state: dict, config: RunnableConfig) -> dict:
    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}"
    )
    raw = _call_llm("node_ilosc", user_content, config)
    data = _parse_json(raw) or {}
    value = data.get("value")
    if not isinstance(value, int) or value <= 0:
        value = None
    result = build_node_output("node_ilosc", value)
    if value is None and data.get("attempted"):
        result["_attempted"] = data["attempted"]
    return result


# ---------------------------------------------------------------------------
# 9b. node_data_rozpoczecia
# ---------------------------------------------------------------------------

def node_data_rozpoczecia(state: dict, config: RunnableConfig) -> dict:
    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}"
    )
    raw = _call_llm("node_data_rozpoczecia", user_content, config)
    data = _parse_json(raw) or {}
    value = data.get("value")
    validated = None
    if isinstance(value, str):
        try:
            d = date.fromisoformat(value)
            if d >= date.today():
                validated = value
        except ValueError:
            pass
    result = build_node_output("node_data_rozpoczecia", validated)
    if validated is None and data.get("attempted"):
        result["_attempted"] = data["attempted"]
    return result


# ---------------------------------------------------------------------------
# 9c. node_czas_trwania
# ---------------------------------------------------------------------------

def node_czas_trwania(state: dict, config: RunnableConfig) -> dict:
    user_content = (
        f"Pytanie agenta:\n{state.get('ostatnie_pytanie') or '(brak)'}\n\n"
        f"Odpowiedź usera:\n{state.get('ostatnia_odpowiedz') or '(brak)'}"
    )
    raw = _call_llm("node_czas_trwania", user_content, config)
    data = _parse_json(raw) or {}
    value = data.get("value")
    if not isinstance(value, int) or value <= 0:
        value = None
    result = build_node_output("node_czas_trwania", value)
    if value is None and data.get("attempted"):
        result["_attempted"] = data["attempted"]
    return result


# ---------------------------------------------------------------------------
# 10. node_generuj_oferte
# ---------------------------------------------------------------------------

def node_generuj_oferte(state: dict, config: RunnableConfig) -> dict:
    id_konfiguracji: dict = state.get("id_konfiguracji") or {}
    conf_ids = list(id_konfiguracji.values())

    id_adresu_dict = state.get("id_adresu") or {}
    id_adresow = [
        {"id_konfiguracji": loc_id, "id_adresu": addr_id}
        for loc_id, addr_id in id_adresu_dict.items()
    ]

    payload = {
        "id_klienta":       state["id_klienta"],
        "id_osoby":         state["id_osoby"],
        "id_produktu":      state["id_produktu"],
        "id_konfiguracji":  conf_ids,
        "id_adresow":       id_adresow,
        "ilosc_sztuk":      state["ilosc_sztuk"],
        "data_rozpoczecia": state["data_rozpoczecia"],
        "czas_trwania":     state["czas_trwania"],
    }

    numer_oferty = generuj_oferte(payload)

    return {
        "etap": "koniec",
        "numer_oferty": numer_oferty,
        "messages": [{"role": "assistant", "content": f"Oferta została wygenerowana: **{numer_oferty}**"}],
    }
