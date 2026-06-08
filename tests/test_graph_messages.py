import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from state import INITIAL_STATE
from graph import _build_message


_BASE = {
    **INITIAL_STATE,
    "lista_klientow": [{"id": "K001", "nazwa": "Firma A"}, {"id": "K002", "nazwa": "Firma B"}],
    "lista_produktow": [{"id": "P001", "nazwa": "Produkt X"}],
    "dane_klienta": {
        "osoby_kontaktowe": [{"id": "O001", "nazwa": "Jan Kowalski"}],
        "adresy": [],
    },
    "dane_produktu": {
        "grupy_konfiguracji": [
            {"id": "G001", "nazwa": "Liczba stanowisk", "konfiguracje": [
                {"id": "CONF001", "nazwa": "5 stanowisk"},
            ]},
        ]
    },
}


# ---------------------------------------------------------------------------
# Prefix po nieudanym matchu
# ---------------------------------------------------------------------------

def test_prefix_po_nieudanym_matchu_klient():
    state = {
        **_BASE,
        "last_failed_match": {"node": "node_klient", "user_input": "nieznana firma"},
    }
    data = _build_message(state)
    assert data["type"] == "list_select"
    assert data["field"] == "node_klient"
    assert data["failed"] == "nieznana firma"

def test_prefix_po_nieudanym_matchu_osoba():
    state = {
        **_BASE,
        "id_klienta": "K001",
        "id_produktu": "P001",
        "last_failed_match": {"node": "node_osoba", "user_input": "aleksander kwaśniewski"},
    }
    data = _build_message(state)
    assert data["type"] == "list_select"
    assert data["field"] == "node_osoba"
    assert data["failed"] == "aleksander kwaśniewski"

def test_brak_noty_gdy_inny_node_nie_pasuje():
    """last_failed_match dotyczy innego node'a niż aktualnie pytany — failed=None."""
    state = {
        **_BASE,
        "last_failed_match": {"node": "node_produkt", "user_input": "coś"},
        # node_klient jest pierwszy w kolejce (brak id_klienta)
    }
    data = _build_message(state)
    assert data["failed"] is None

def test_brak_noty_gdy_brak_failed_match():
    state = {**_BASE, "last_failed_match": None}
    data = _build_message(state)
    assert data["failed"] is None
