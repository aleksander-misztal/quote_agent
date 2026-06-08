from __future__ import annotations

from typing import Annotated
from typing_extensions import TypedDict
import operator


class OfertaState(TypedDict):
    # --- Listy opcji (pobierane z API) ---
    lista_klientow: list | None
    lista_produktow: list | None

    # --- Wybory usera ---
    id_klienta: str | None
    id_produktu: str | None
    id_osoby: str | None
    id_konfiguracji: dict | None        # {id_grupy: id_konfiguracji}
    id_adresu: dict | None             # {loc_conf_id: adres_id}

    # --- Dane pobrane po wyborze ---
    dane_klienta: dict | None
    dane_produktu: dict | None

    # --- Flagi ---
    wymaga_adresu: bool
    etap: str                           # "zbieranie" | "podsumowanie" | "koniec"

    # --- Kontekst rozmowy ---
    ostatnie_pytanie: str | None
    ostatnia_odpowiedz: str | None
    messages: Annotated[list, operator.add]  # LangGraph scala listy zamiast nadpisywać

    # --- Pola podawane wprost ---
    ilosc_sztuk: int | None
    data_rozpoczecia: str | None
    czas_trwania: int | None

    # --- Intencja ---
    intencja: str | None
    pola_do_update: list[str] | None

    # --- Pętla matchowania ---
    match_rounds: int
    tried_nodes: list[str]
    active_turn: str | None     # "direct_input" | "address_input" | None

    # --- Feedback po nieudanym matchu ---
    last_failed_match: dict | None

    # --- Przekazywane do parent grafu po zakończeniu ---
    numer_oferty: str | None
    historia_zmian: Annotated[list[str], operator.add]  # akumuluje zdarzenia update
    oferta_summary: str | None                          # skrót do historii parent grafu


INITIAL_STATE: OfertaState = {
    "lista_klientow": None,
    "lista_produktow": None,
    "id_klienta": None,
    "id_produktu": None,
    "id_osoby": None,
    "id_konfiguracji": None,
    "id_adresu": None,
    "dane_klienta": None,
    "dane_produktu": None,
    "wymaga_adresu": False,
    "etap": "zbieranie",
    "ostatnie_pytanie": None,
    "ostatnia_odpowiedz": None,
    "messages": [],
    "ilosc_sztuk": None,
    "data_rozpoczecia": None,
    "czas_trwania": None,
    "intencja": None,
    "pola_do_update": None,
    "match_rounds": 0,
    "tried_nodes": [],
    "active_turn": None,
    "last_failed_match": None,
    "numer_oferty": None,
    "historia_zmian": [],
    "oferta_summary": None,
}
