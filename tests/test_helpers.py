import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from helpers import (
    build_node_output,
    get_available_nodes,
    is_complete,
    compute_wymaga_adresu,
    has_missing_config_groups,
    has_missing_addresses,
)
from state import INITIAL_STATE


# ---------------------------------------------------------------------------
# compute_wymaga_adresu
# ---------------------------------------------------------------------------

def test_wymaga_adresu_gdy_loc_w_value():
    assert compute_wymaga_adresu({"G004": "LOC_CONF008", "G005": "CONF011"}) is True

def test_wymaga_adresu_bez_loc():
    assert compute_wymaga_adresu({"G001": "CONF001"}) is False

def test_wymaga_adresu_brak_konfiguracji():
    assert compute_wymaga_adresu(None) is False

def test_wymaga_adresu_pusty_dict():
    assert compute_wymaga_adresu({}) is False


# ---------------------------------------------------------------------------
# build_node_output — node_klient
# ---------------------------------------------------------------------------

def test_node_klient_z_wartoscia():
    out = build_node_output("node_klient", "K001")
    assert out["id_klienta"] == "K001"
    assert out["id_osoby"] is None
    assert out["id_adresu"] is None
    assert out["dane_klienta"] is not None
    assert out["dane_klienta"]["id"] == "K001"
    assert "adresy" in out["dane_klienta"]
    assert "osoby_kontaktowe" in out["dane_klienta"]

def test_node_klient_z_none():
    out = build_node_output("node_klient", None)
    assert out["id_klienta"] is None
    assert out["dane_klienta"] is None
    assert out["id_osoby"] is None
    assert out["id_adresu"] is None

def test_node_klient_nie_zawiera_pol_produktu():
    out = build_node_output("node_klient", "K002")
    assert "id_produktu" not in out
    assert "id_konfiguracji" not in out
    assert "dane_produktu" not in out


# ---------------------------------------------------------------------------
# build_node_output — node_produkt
# ---------------------------------------------------------------------------

def test_node_produkt_z_wartoscia():
    out = build_node_output("node_produkt", "P001")
    assert out["id_produktu"] == "P001"
    assert out["id_konfiguracji"] is None
    assert out["id_adresu"] is None
    assert out["dane_produktu"] is not None
    assert out["dane_produktu"]["id"] == "P001"
    assert "grupy_konfiguracji" in out["dane_produktu"]

def test_node_produkt_z_none():
    out = build_node_output("node_produkt", None)
    assert out["id_produktu"] is None
    assert out["dane_produktu"] is None
    assert out["id_konfiguracji"] is None
    assert out["id_adresu"] is None

def test_node_produkt_nie_zawiera_pol_klienta():
    out = build_node_output("node_produkt", "P002")
    assert "id_klienta" not in out
    assert "id_osoby" not in out
    assert "dane_klienta" not in out


# ---------------------------------------------------------------------------
# build_node_output — node_osoba
# ---------------------------------------------------------------------------

def test_node_osoba_z_wartoscia():
    out = build_node_output("node_osoba", "O001")
    assert out["id_osoby"] == "O001"
    # osoba nie ma dependentów w DEPENDENCY_MAP
    assert len([k for k, v in out.items() if v is None]) == 0

def test_node_osoba_z_none():
    out = build_node_output("node_osoba", None)
    assert out["id_osoby"] is None


# ---------------------------------------------------------------------------
# build_node_output — node_konfiguracja
# ---------------------------------------------------------------------------

def test_node_konfiguracja_z_loc():
    val = {"G004": "LOC_CONF008", "G005": "CONF011"}
    out = build_node_output("node_konfiguracja", val)
    assert out["id_konfiguracji"] == val
    assert out["wymaga_adresu"] is True
    assert out["id_adresu"] is None

def test_node_konfiguracja_bez_loc():
    val = {"G001": "CONF001"}
    out = build_node_output("node_konfiguracja", val)
    assert out["id_konfiguracji"] == val
    assert out["wymaga_adresu"] is False
    assert out["id_adresu"] is None

def test_node_konfiguracja_z_none():
    out = build_node_output("node_konfiguracja", None)
    assert out["id_konfiguracji"] is None
    assert out["wymaga_adresu"] is False
    assert out["id_adresu"] is None


# ---------------------------------------------------------------------------
# build_node_output — node_adres
# ---------------------------------------------------------------------------

def test_node_adres_z_wartoscia():
    out = build_node_output("node_adres", ["A001"])
    assert out["id_adresu"] == ["A001"]

def test_node_adres_z_none():
    out = build_node_output("node_adres", None)
    assert out["id_adresu"] is None


# ---------------------------------------------------------------------------
# Kaskadowa invalidacja
# ---------------------------------------------------------------------------

def test_kaskada_produkt_nulluje_konfiguracje_i_adres():
    # id_produktu → nulluje id_konfiguracji → id_konfiguracji nulluje id_adresu
    # oba powinny być w outputcie
    out = build_node_output("node_produkt", "P002")
    assert "id_konfiguracji" in out and out["id_konfiguracji"] is None
    assert "id_adresu" in out and out["id_adresu"] is None

def test_kaskada_klient_nulluje_osobe_i_adres():
    out = build_node_output("node_klient", "K003")
    assert "id_osoby" in out and out["id_osoby"] is None
    assert "id_adresu" in out and out["id_adresu"] is None
    # klient NIE nulluje id_konfiguracji
    assert "id_konfiguracji" not in out

def test_kaskada_konfiguracja_nulluje_adres():
    out = build_node_output("node_konfiguracja", {"G001": "CONF001"})
    assert "id_adresu" in out and out["id_adresu"] is None


# ---------------------------------------------------------------------------
# get_available_nodes
# ---------------------------------------------------------------------------

def test_available_pusty_stan():
    # Bez list klientów/produktów — tylko node'y bezpośredniego wejścia są dostępne
    available = get_available_nodes(INITIAL_STATE)
    assert "node_klient" not in available
    assert "node_produkt" not in available
    assert "node_ilosc" in available
    assert "node_data_rozpoczecia" in available
    assert "node_czas_trwania" in available

def test_available_lista_klientow():
    state = {**INITIAL_STATE, "lista_klientow": [{"id": "K001"}]}
    assert "node_klient" in get_available_nodes(state)

def test_available_lista_produktow():
    state = {**INITIAL_STATE, "lista_produktow": [{"id": "P001"}]}
    assert "node_produkt" in get_available_nodes(state)

def test_available_node_osoba_po_wyborze_klienta():
    state = {**INITIAL_STATE, "dane_klienta": {"osoby_kontaktowe": []}}
    available = get_available_nodes(state)
    assert "node_osoba" in available

def test_available_node_konfiguracja_po_wyborze_produktu():
    state = {**INITIAL_STATE, "dane_produktu": {"grupy_konfiguracji": [{"id": "G001", "nazwa": "X", "konfiguracje": []}]}}
    assert "node_konfiguracja" in get_available_nodes(state)

def test_available_node_adres_gdy_wymaga():
    state = {
        **INITIAL_STATE,
        "dane_klienta": {"osoby_kontaktowe": []},
        "wymaga_adresu": True,
        "id_konfiguracji": {"G_LOC": "LOC_CONF001"},
    }
    assert "node_adres" in get_available_nodes(state)

def test_available_node_adres_gdy_nie_wymaga():
    state = {
        **INITIAL_STATE,
        "dane_klienta": {"osoby_kontaktowe": []},
        "wymaga_adresu": False,
    }
    assert "node_adres" not in get_available_nodes(state)

def test_available_node_klient_juz_wybrany():
    state = {**INITIAL_STATE, "lista_klientow": [{"id": "K001"}], "id_klienta": "K001"}
    assert "node_klient" not in get_available_nodes(state)

def test_available_node_adres_juz_wybrany():
    state = {
        **INITIAL_STATE,
        "dane_klienta": {"osoby_kontaktowe": []},
        "wymaga_adresu": True,
        "id_konfiguracji": {"G_LOC": "LOC_CONF001"},
        "id_adresu": {"LOC_CONF001": "A001"},
    }
    assert "node_adres" not in get_available_nodes(state)


# ---------------------------------------------------------------------------
# is_complete
# ---------------------------------------------------------------------------

def _complete_state(wymaga_adresu=False, id_adresu=None):
    return {
        **INITIAL_STATE,
        "id_klienta": "K001",
        "id_produktu": "P001",
        "id_osoby": "O001",
        "id_konfiguracji": {"G001": "CONF001"},
        "wymaga_adresu": wymaga_adresu,
        "id_adresu": id_adresu,
        "ilosc_sztuk": 1,
        "data_rozpoczecia": "2026-06-01",
        "czas_trwania": 12,
    }

def test_complete_bez_adresu():
    assert is_complete(_complete_state()) is True

def test_complete_z_adresem_wypelnionym():
    state = {
        **_complete_state(),
        "id_konfiguracji": {"G001": "CONF001", "G_LOC": "LOC_CONF001"},
        "wymaga_adresu": True,
        "id_adresu": {"LOC_CONF001": "A001"},
    }
    assert is_complete(state) is True

def test_not_complete_brak_adresu_gdy_wymagany():
    state = {
        **_complete_state(),
        "id_konfiguracji": {"G001": "CONF001", "G_LOC": "LOC_CONF001"},
        "wymaga_adresu": True,
        "id_adresu": None,
    }
    assert is_complete(state) is False

def test_not_complete_brak_klienta():
    state = {**_complete_state(), "id_klienta": None}
    assert is_complete(state) is False

def test_not_complete_brak_produktu():
    state = {**_complete_state(), "id_produktu": None}
    assert is_complete(state) is False

def test_not_complete_brak_osoby():
    state = {**_complete_state(), "id_osoby": None}
    assert is_complete(state) is False

def test_not_complete_brak_konfiguracji():
    state = {**_complete_state(), "id_konfiguracji": None}
    assert is_complete(state) is False

def test_not_complete_pusty_stan():
    assert is_complete(INITIAL_STATE) is False


# ---------------------------------------------------------------------------
# has_missing_config_groups
# ---------------------------------------------------------------------------

_GRUPY = [
    {"id": "G001", "nazwa": "Liczba stanowisk", "konfiguracje": []},
    {"id": "G006", "nazwa": "Okres licencji",   "konfiguracje": []},
]
_DANE_PRODUKTU_Z_GRUPAMI = {"grupy_konfiguracji": _GRUPY}


def test_missing_config_groups_none():
    state = {**INITIAL_STATE, "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI, "id_konfiguracji": None}
    assert has_missing_config_groups(state) is True

def test_missing_config_groups_czesciowy():
    state = {**INITIAL_STATE, "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI, "id_konfiguracji": {"G001": "CONF001"}}
    assert has_missing_config_groups(state) is True

def test_missing_config_groups_pelny():
    state = {**INITIAL_STATE, "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI, "id_konfiguracji": {"G001": "CONF001", "G006": "CONF012"}}
    assert has_missing_config_groups(state) is False

def test_missing_config_groups_brak_produktu():
    state = {**INITIAL_STATE, "dane_produktu": None, "id_konfiguracji": None}
    assert has_missing_config_groups(state) is False


# ---------------------------------------------------------------------------
# get_available_nodes — częściowa konfiguracja
# ---------------------------------------------------------------------------

def test_available_node_konfiguracja_czesciowa():
    state = {**INITIAL_STATE, "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI, "id_konfiguracji": {"G001": "CONF001"}}
    assert "node_konfiguracja" in get_available_nodes(state)

def test_available_node_konfiguracja_pelna():
    state = {**INITIAL_STATE, "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI, "id_konfiguracji": {"G001": "CONF001", "G006": "CONF012"}}
    assert "node_konfiguracja" not in get_available_nodes(state)


# ---------------------------------------------------------------------------
# is_complete — częściowa konfiguracja
# ---------------------------------------------------------------------------

def test_not_complete_czesciowa_konfiguracja():
    state = {
        **_complete_state(),
        "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI,
        "id_konfiguracji": {"G001": "CONF001"},   # brakuje G006
    }
    assert is_complete(state) is False

def test_complete_pelna_konfiguracja():
    state = {
        **_complete_state(),
        "dane_produktu": _DANE_PRODUKTU_Z_GRUPAMI,
        "id_konfiguracji": {"G001": "CONF001", "G006": "CONF012"},
    }
    assert is_complete(state) is True

# ---------------------------------------------------------------------------
# has_missing_addresses
# ---------------------------------------------------------------------------

_LOC_CONF = {"G_LOC": "LOC_CONF001"}
_LOC_CONF_2 = {"G_LOC1": "LOC_CONF001", "G_LOC2": "LOC_CONF002"}


def test_has_missing_addresses_wymaga_false():
    state = {**INITIAL_STATE, "wymaga_adresu": False, "id_konfiguracji": _LOC_CONF}
    assert has_missing_addresses(state) is False


def test_has_missing_addresses_brak_loc_w_konfiguracji():
    state = {**INITIAL_STATE, "wymaga_adresu": True, "id_konfiguracji": {"G001": "CONF001"}}
    assert has_missing_addresses(state) is False


def test_has_missing_addresses_brak_adresu():
    state = {**INITIAL_STATE, "wymaga_adresu": True, "id_konfiguracji": _LOC_CONF, "id_adresu": None}
    assert has_missing_addresses(state) is True


def test_has_missing_addresses_pusty_dict():
    state = {**INITIAL_STATE, "wymaga_adresu": True, "id_konfiguracji": _LOC_CONF, "id_adresu": {}}
    assert has_missing_addresses(state) is True


def test_has_missing_addresses_kompletne():
    state = {**INITIAL_STATE, "wymaga_adresu": True, "id_konfiguracji": _LOC_CONF,
             "id_adresu": {"LOC_CONF001": "A001"}}
    assert has_missing_addresses(state) is False


def test_has_missing_addresses_czesciowe():
    """Jedna z dwóch LOC konf ma adres — wciąż True."""
    state = {**INITIAL_STATE, "wymaga_adresu": True, "id_konfiguracji": _LOC_CONF_2,
             "id_adresu": {"LOC_CONF001": "A001"}}
    assert has_missing_addresses(state) is True


def test_has_missing_addresses_wszystkie_kompletne():
    state = {**INITIAL_STATE, "wymaga_adresu": True, "id_konfiguracji": _LOC_CONF_2,
             "id_adresu": {"LOC_CONF001": "A001", "LOC_CONF002": "A002"}}
    assert has_missing_addresses(state) is False
