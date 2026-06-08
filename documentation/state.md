# Stan agenta — OfertaState

## Pełny schemat

```python
class OfertaState(TypedDict):
    # --- Listy opcji (pobierane z API przy starcie) ---
    lista_klientow:    list | None
    lista_produktow:   list | None

    # --- Wybory użytkownika ---
    id_klienta:        str | None
    id_produktu:       str | None
    id_osoby:          str | None
    id_konfiguracji:   dict | None   # {id_grupy: id_konfiguracji}
    id_adresu:         dict | None   # {loc_conf_id: adres_id}

    # --- Dane pobrane po wyborze ---
    dane_klienta:      dict | None
    dane_produktu:     dict | None

    # --- Flagi ---
    wymaga_adresu:     bool
    etap:              str           # "zbieranie" | "podsumowanie" | "koniec"

    # --- Kontekst rozmowy ---
    ostatnie_pytanie:  str | None
    ostatnia_odpowiedz: str | None
    messages:          Annotated[list, operator.add]  # LangGraph scala (nie nadpisuje)

    # --- Pola podawane wprost przez użytkownika ---
    ilosc_sztuk:       int | None
    data_rozpoczecia:  str | None    # format ISO 8601: "YYYY-MM-DD"
    czas_trwania:      int | None    # liczba miesięcy

    # --- Intencja (ustawiana przez classifier) ---
    intencja:          str | None    # "answer"|"update"|"accept"|"exit"|"unclear"
    pola_do_update:    list[str] | None

    # --- Pętla matchowania ---
    match_rounds:      int           # licznik rund, reset przy każdym pytaniu
    tried_nodes:       list[str]     # node'y już wypróbowane w tej rundzie
    active_turn:       str | None    # "direct_input" | "address_input" | None

    # --- Feedback po nieudanym matchu ---
    last_failed_match: dict | None   # {"node": str, "user_input": str}

    # --- Przekazywane do parent grafu po zakończeniu ---
    numer_oferty:      str | None    # np. "OFR-00123"
    historia_zmian:    Annotated[list[str], operator.add]  # akumuluje update eventy
    oferta_summary:    str | None    # kompaktowy tekst dla parent grafu
```

## Cykl życia pól

### Pola inicjowane raz przy starcie
| Pole | Kiedy ustawiane | Kto ustawia |
|------|----------------|-------------|
| `lista_klientow` | Pierwsza tura | `node_fetch_lists` |
| `lista_produktow` | Pierwsza tura | `node_fetch_lists` |
| `etap` | Pierwsza tura → `"zbieranie"` | `node_fetch_lists` |

### Pola akumulowane (operator.add)
LangGraph scala listy zamiast nadpisywać:
- `messages` — każdy node dorzuca `[{"role": "...", "content": "..."}]`
- `historia_zmian` — każdy `node_orchestrator` z `intencja=="update"` dorzuca wpis

### Pola resetowane przy każdym pytaniu
W `node_zapytanie`:
```python
"match_rounds": 0,
"tried_nodes":  [],
"active_turn":  active_turn,   # ustawiony na typ pierwszego dostępnego node'a
"last_failed_match": None,
```

### Pola ustawiane przez classifier (co turę)
- `intencja` — jeden z: `"answer"`, `"update"`, `"accept"`, `"exit"`, `"unclear"`
- `pola_do_update` — lista pól do wyzerowania (tylko przy `intencja=="update"`)

## Mapa zależności (kaskadowe nullowanie)

Gdy pole się zmienia, automatycznie nullowane są wszystkie pola zależne:

```
id_klienta     →  id_osoby, id_adresu, dane_klienta
id_produktu    →  id_konfiguracji, id_adresu, dane_produktu
id_konfiguracji →  id_adresu
```

Implementacja w `helpers.py → _collect_nulls()` + `build_node_output()`.

**Przykład:** User mówi "zmień klienta" →
- `node_orchestrator` zeruje `id_klienta`
- `build_node_output("node_klient", None)` dorzuca: `id_osoby=None, id_adresu=None, dane_klienta=None`
- Produkt i konfiguracja **nie** są zerowane (klient nie zależy od produktu)

## Pole `id_konfiguracji` — format

Słownik `{id_grupy: id_konfiguracji}`:
```python
{
    "G001": "CONF002",      # Liczba stanowisk: 10 stanowisk
    "G006": "CONF013",      # Prędkość: 10 MBPS
    "G007": "LOC0001",      # Lokalizacja (auto-selected, ma LOC w id)
}
```

## Pole `id_adresu` — format

Słownik `{loc_conf_id: adres_id}` — jeden wpis per LOC konfiguracja:
```python
{
    "LOC0001": "A001",      # Lokalizacja → ul. Krakowska 10, Kraków
}
```

## Pole `active_turn` — mechanizm ochrony

Kontroluje które "chronione" node'y mogą działać w danej turze:
- `"direct_input"` — agent zapytał o ilosc/datę/czas_trwania → tylko te node'y
- `"address_input"` — agent zapytał o adres → tylko node_adres
- `None` — inne pytanie lub brak pytania (cold start)

Szczegóły w [flow.md → Pętla matchowania → Chronione node'y](flow.md).

## Pole `etap`

| Wartość | Znaczenie |
|---------|-----------|
| `"zbieranie"` | Trwa zbieranie danych |
| `"podsumowanie"` | User zaakceptował — generujemy ofertę |
| `"koniec"` | Koniec sesji (oferta wygenerowana lub rezygnacja) |
