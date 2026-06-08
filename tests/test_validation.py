"""Testy walidacji id w node'ach matchujących i guardrail w orchestratorze."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from unittest.mock import patch
from state import INITIAL_STATE
from helpers import build_node_output


# ---------------------------------------------------------------------------
# Helpers — mock LLM response
# ---------------------------------------------------------------------------

def _mock_llm(response: str):
    """Patch _call_llm żeby zwracał podany string bez uderzania w API."""
    return patch("nodes._call_llm", return_value=response)


_LISTA_KLIENTOW = [{"id": "K001", "nazwa": "Firma A"}, {"id": "K002", "nazwa": "Firma B"}]
_LISTA_PRODUKTOW = [{"id": "P001", "nazwa": "Produkt X"}, {"id": "P002", "nazwa": "Produkt Y"}]
_OSOBY = [{"id": "O001", "nazwa": "Jan Kowalski"}, {"id": "O002", "nazwa": "Anna Nowak"}]
_DANE_KLIENTA = {"osoby_kontaktowe": _OSOBY, "adresy": [{"id": "A001", "adres": "ul. Testowa 1"}]}
_GRUPY = [
    {"id": "G001", "nazwa": "Liczba stanowisk", "konfiguracje": [{"id": "CONF001", "nazwa": "5 stanowisk"}]},
    {"id": "G006", "nazwa": "Okres licencji",   "konfiguracje": [{"id": "CONF012", "nazwa": "1 rok"}]},
]
_DANE_PRODUKTU = {"grupy_konfiguracji": _GRUPY}

_BASE_STATE = {
    **INITIAL_STATE,
    "lista_klientow": _LISTA_KLIENTOW,
    "lista_produktow": _LISTA_PRODUKTOW,
    "dane_klienta": _DANE_KLIENTA,
    "dane_produktu": _DANE_PRODUKTU,
}


# ---------------------------------------------------------------------------
# Walidacja id — node_klient
# ---------------------------------------------------------------------------

def test_node_klient_halucynowane_id_zwraca_none():
    from nodes import node_klient
    state = {**_BASE_STATE}
    with _mock_llm('{"id": "K999"}'):
        result = node_klient(state, {})
    assert result["id_klienta"] is None

def test_node_klient_poprawne_id():
    from nodes import node_klient
    state = {**_BASE_STATE}
    with _mock_llm('{"id": "K001"}'):
        result = node_klient(state, {})
    assert result["id_klienta"] == "K001"


# ---------------------------------------------------------------------------
# Walidacja id — node_osoba (halucynacja: id klienta zamiast id osoby)
# ---------------------------------------------------------------------------

def test_node_osoba_id_klienta_zamiast_osoby_zwraca_none():
    from nodes import node_osoba
    state = {**_BASE_STATE, "id_klienta": "K001"}
    with _mock_llm('{"id": "K001"}'):
        result = node_osoba(state, {})
    assert result["id_osoby"] is None

def test_node_osoba_poprawne_id():
    from nodes import node_osoba
    state = {**_BASE_STATE, "id_klienta": "K001"}
    with _mock_llm('{"id": "O002"}'):
        result = node_osoba(state, {})
    assert result["id_osoby"] == "O002"

def test_node_osoba_nieistniejace_id_zwraca_none():
    from nodes import node_osoba
    state = {**_BASE_STATE, "id_klienta": "K001"}
    with _mock_llm('{"id": "O999"}'):
        result = node_osoba(state, {})
    assert result["id_osoby"] is None


# ---------------------------------------------------------------------------
# Guardrail w orchestratorze — update konfiguracji gdy has_missing_config_groups
# ---------------------------------------------------------------------------

def test_orchestrator_update_konfiguracji_gdy_brakujace_grupy_traktuj_jak_answer():
    from nodes import node_orchestrator
    # Stan: jest produkt z grupami, ale konfiguracja częściowa (brakuje G006)
    state = {
        **_BASE_STATE,
        "intencja": "update",
        "pola_do_update": ["id_konfiguracji"],
        "id_produktu": "P001",
        "id_konfiguracji": {"G001": "CONF001"},  # brakuje G006 → has_missing_config_groups = True
    }
    result = node_orchestrator(state, {})
    # Guardrail powinien usunąć id_konfiguracji z pola i zwrócić {} (jak answer)
    assert result == {}

def test_orchestrator_update_konfiguracji_gdy_kompletna_wykonuje_update():
    from nodes import node_orchestrator
    # Stan: konfiguracja kompletna — to prawdziwy update
    state = {
        **_BASE_STATE,
        "intencja": "update",
        "pola_do_update": ["id_konfiguracji"],
        "id_produktu": "P001",
        "id_konfiguracji": {"G001": "CONF001", "G006": "CONF012"},  # kompletna
    }
    result = node_orchestrator(state, {})
    # Powinien znullować id_konfiguracji (prawdziwy update)
    assert result.get("id_konfiguracji") is None

def test_orchestrator_update_mieszany_usuwa_tylko_konfiguracje_gdy_brakujace_grupy():
    from nodes import node_orchestrator
    # update ["id_klienta", "id_konfiguracji"] gdy konfiguracja niekompletna
    # → id_konfiguracji usunięte z pola, id_klienta normalnie znullowane
    state = {
        **_BASE_STATE,
        "intencja": "update",
        "pola_do_update": ["id_klienta", "id_konfiguracji"],
        "id_klienta": "K001",
        "id_produktu": "P001",
        "id_konfiguracji": {"G001": "CONF001"},  # niekompletna
    }
    result = node_orchestrator(state, {})
    assert result.get("id_klienta") is None       # id_klienta znullowane
    assert "id_konfiguracji" not in result or result.get("id_konfiguracji") == {"G001": "CONF001"}
