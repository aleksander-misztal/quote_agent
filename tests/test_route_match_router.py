"""Testy _route_match_router — blokada direct_input i address_input poza active_turn."""

from state import INITIAL_STATE
from graph import _route_match_router, MAX_MATCH_ROUNDS


def _state(**kwargs):
    return {**INITIAL_STATE, **kwargs}


# ---------------------------------------------------------------------------
# direct_input — blokowane gdy active_turn != "direct_input"
# ---------------------------------------------------------------------------

def test_direct_input_w_turze_przechodzi(monkeypatch):
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_ilosc"])
    state = _state(active_turn="direct_input", tried_nodes=[])
    assert _route_match_router(state) == "node_ilosc"


def test_direct_input_poza_turą_blokowany(monkeypatch):
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_ilosc"])
    state = _state(active_turn=None, tried_nodes=[], ostatnie_pytanie="Który produkt?")
    assert _route_match_router(state) == "zapytanie"


def test_direct_input_cold_start_przechodzi(monkeypatch):
    """Cold start (ostatnie_pytanie=None) → przepuszczany mimo braku active_turn."""
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_ilosc"])
    state = _state(active_turn=None, tried_nodes=[], ostatnie_pytanie=None)
    assert _route_match_router(state) == "node_ilosc"


def test_kolejne_direct_input_w_turze_przechodza(monkeypatch):
    monkeypatch.setattr(
        "graph.get_available_nodes",
        lambda s: ["node_ilosc", "node_data_rozpoczecia", "node_czas_trwania"],
    )
    state = _state(active_turn="direct_input", tried_nodes=["node_ilosc"])
    assert _route_match_router(state) == "node_data_rozpoczecia"


def test_wszystkie_direct_input_tried_idzie_do_zapytanie(monkeypatch):
    monkeypatch.setattr(
        "graph.get_available_nodes",
        lambda s: ["node_ilosc", "node_data_rozpoczecia", "node_czas_trwania"],
    )
    state = _state(
        active_turn="direct_input",
        tried_nodes=["node_ilosc", "node_data_rozpoczecia", "node_czas_trwania"],
    )
    assert _route_match_router(state) == "zapytanie"


# ---------------------------------------------------------------------------
# address_input — blokowane gdy active_turn != "address_input"
# ---------------------------------------------------------------------------

def test_address_input_w_turze_przechodzi(monkeypatch):
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_adres"])
    state = _state(active_turn="address_input", tried_nodes=[])
    assert _route_match_router(state) == "node_adres"


def test_address_input_poza_turą_blokowany(monkeypatch):
    """node_adres NIE leci gdy agent pytał o konfigurację."""
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_adres"])
    state = _state(active_turn=None, tried_nodes=[], ostatnie_pytanie="Wybierz konfigurację...")
    assert _route_match_router(state) == "zapytanie"


def test_address_input_cold_start_przechodzi(monkeypatch):
    """Cold start → node_adres przepuszczany, user mógł podać adres od razu."""
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_adres"])
    state = _state(active_turn=None, tried_nodes=[], ostatnie_pytanie=None)
    assert _route_match_router(state) == "node_adres"


def test_address_input_nie_leci_w_direct_input_turze(monkeypatch):
    """active_turn=direct_input NIE przepuszcza node_adres (address_input)."""
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_adres"])
    state = _state(active_turn="direct_input", tried_nodes=[], ostatnie_pytanie="Ile sztuk?")
    assert _route_match_router(state) == "zapytanie"


# ---------------------------------------------------------------------------
# list_match — zawsze przechodzi (bez względu na active_turn)
# ---------------------------------------------------------------------------

def test_list_match_zawsze_przechodzi(monkeypatch):
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_klient"])
    for turn in (None, "direct_input", "address_input"):
        state = _state(active_turn=turn, tried_nodes=[])
        assert _route_match_router(state) == "node_klient"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

def test_brak_available_idzie_do_zapytanie(monkeypatch):
    monkeypatch.setattr("graph.get_available_nodes", lambda s: [])
    state = _state(active_turn="direct_input", tried_nodes=[])
    assert _route_match_router(state) == "zapytanie"


def test_max_rounds_idzie_do_zapytanie(monkeypatch):
    monkeypatch.setattr("graph.get_available_nodes", lambda s: ["node_klient"])
    state = _state(active_turn=None, match_rounds=MAX_MATCH_ROUNDS + 1, tried_nodes=[])
    assert _route_match_router(state) == "zapytanie"
