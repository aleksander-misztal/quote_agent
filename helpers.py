"""Logika zależności i dostępności node'ów agenta ofertowego."""

from tools import pobierz_dane_klienta, pobierz_dane_produktu


# ---------------------------------------------------------------------------
# Mapy
# ---------------------------------------------------------------------------

DEPENDENCY_MAP: dict[str, list[str]] = {
    "id_klienta":     ["id_osoby", "id_adresu", "dane_klienta"],
    "id_produktu":    ["id_konfiguracji", "id_adresu", "dane_produktu"],
    "id_konfiguracji": ["id_adresu"],
}

NODE_CONFIG: dict[str, dict] = {
    "node_klient": {
        "field":      "id_klienta",
        "input_type": "list_match",
        "keyword":    "klient",
    },
    "node_produkt": {
        "field":      "id_produktu",
        "input_type": "list_match",
        "keyword":    "produkt",
    },
    "node_osoba": {
        "field":      "id_osoby",
        "input_type": "list_match",
        "keyword":    "osob",
    },
    "node_konfiguracja": {
        "field":      "id_konfiguracji",
        "input_type": "list_match",
        "keyword":    "konfiguracj",
    },
    "node_adres": {
        "field":      "id_adresu",
        "input_type": "address_input",
        "keyword":    "adres",
    },
    "node_ilosc": {
        "field":      "ilosc_sztuk",
        "input_type": "direct_input",
        "keyword":    "ile sztuk",
        "question":   "Ile sztuk?",
    },
    "node_data_rozpoczecia": {
        "field":      "data_rozpoczecia",
        "input_type": "direct_input",
        "keyword":    "kiedy",
        "question":   "Kiedy ma się rozpocząć świadczenie usług? (podaj datę, np. 2026-05-01)",
    },
    "node_czas_trwania": {
        "field":      "czas_trwania",
        "input_type": "direct_input",
        "keyword":    "ile miesię",
        "question":   "Na ile miesięcy ma być umowa? (podaj liczbę, np. 12)",
    },
}

# Generowane z NODE_CONFIG — nie edytuj bezpośrednio
NODE_FIELD_MAP:  dict[str, str] = {n: c["field"]      for n, c in NODE_CONFIG.items()}
NODE_INPUT_TYPE: dict[str, str] = {n: c["input_type"] for n, c in NODE_CONFIG.items()}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def has_missing_config_groups(state: dict) -> bool:
    """True jeśli brakuje chociaż jednej grupy konfiguracji w id_konfiguracji."""
    grupy = (state.get("dane_produktu") or {}).get("grupy_konfiguracji", [])
    if not grupy:
        return False
    conf = state.get("id_konfiguracji") or {}
    return any(grp["id"] not in conf for grp in grupy)


def has_missing_addresses(state: dict) -> bool:
    """True jeśli chociaż jedna LOC konfiguracja nie ma przypisanego adresu."""
    if not state.get("wymaga_adresu"):
        return False
    conf = state.get("id_konfiguracji") or {}
    loc_conf_ids = [v for v in conf.values() if "LOC" in v]
    if not loc_conf_ids:
        return False
    addr = state.get("id_adresu") or {}
    return any(loc_id not in addr for loc_id in loc_conf_ids)


def compute_wymaga_adresu(id_konfiguracji: dict | None) -> bool:
    """True jeśli którykolwiek value w słowniku konfiguracji zawiera 'LOC'."""
    if not id_konfiguracji:
        return False
    return any("LOC" in str(v) for v in id_konfiguracji.values())


def _collect_nulls(field: str) -> set[str]:
    """Zbiera kaskadowo wszystkie pola do nullowania gdy `field` się zmienia."""
    to_null: set[str] = set()
    queue = list(DEPENDENCY_MAP.get(field, []))
    while queue:
        dep = queue.pop()
        if dep not in to_null:
            to_null.add(dep)
            queue.extend(DEPENDENCY_MAP.get(dep, []))
    return to_null


# ---------------------------------------------------------------------------
# 3. build_node_output
# ---------------------------------------------------------------------------

def build_node_output(node_name: str, new_value) -> dict:
    """
    Buduje partial dict do zwrócenia przez node.

    - Ustawia pole node'a na new_value.
    - Kaskadowo nulluje wszystkie pola zależne.
    - Dociąga dane_klienta / dane_produktu gdy wartość != None.
    - Oblicza wymaga_adresu dla node_konfiguracja.
    """
    field = NODE_FIELD_MAP[node_name]
    output: dict = {field: new_value}

    # kaskadowe nullowanie
    for dep in _collect_nulls(field):
        output[dep] = None

    # side-effects per node
    if node_name == "node_klient":
        output["dane_klienta"] = pobierz_dane_klienta(new_value) if new_value is not None else None

    elif node_name == "node_produkt":
        output["dane_produktu"] = pobierz_dane_produktu(new_value) if new_value is not None else None

    elif node_name == "node_konfiguracja":
        output["wymaga_adresu"] = compute_wymaga_adresu(new_value)

    return output


# ---------------------------------------------------------------------------
# 4. get_available_nodes
# ---------------------------------------------------------------------------

def get_available_nodes(state: dict) -> list[str]:
    """Zwraca listę node'ów gotowych do wywołania w danym stanie."""
    available = []

    if state.get("lista_klientow") is not None and state.get("id_klienta") is None:
        available.append("node_klient")

    if state.get("lista_produktow") is not None and state.get("id_produktu") is None:
        available.append("node_produkt")

    if state.get("dane_klienta") is not None and state.get("id_osoby") is None:
        available.append("node_osoba")

    if state.get("dane_produktu") is not None and has_missing_config_groups(state):
        available.append("node_konfiguracja")

    if (
        state.get("dane_klienta") is not None
        and has_missing_addresses(state)
    ):
        available.append("node_adres")

    if state.get("ilosc_sztuk") is None:
        available.append("node_ilosc")

    if state.get("data_rozpoczecia") is None:
        available.append("node_data_rozpoczecia")

    if state.get("czas_trwania") is None:
        available.append("node_czas_trwania")

    return available


# ---------------------------------------------------------------------------
# 5. is_complete
# ---------------------------------------------------------------------------

def is_complete(state: dict) -> bool:
    """True gdy wszystkie wymagane pola są wypełnione."""
    required = (
        state.get("id_klienta"),
        state.get("id_produktu"),
        state.get("id_osoby"),
        state.get("id_konfiguracji"),
        state.get("ilosc_sztuk"),
        state.get("data_rozpoczecia"),
        state.get("czas_trwania"),
    )
    if any(v is None for v in required):
        return False
    if has_missing_config_groups(state):
        return False
    if has_missing_addresses(state):
        return False
    return True
