# Node'y grafu — szczegółowy opis

## Przegląd

| Node | Typ | LLM | Opis |
|------|-----|-----|------|
| node_fetch_lists | utility | ✗ | Pobiera listy klientów i produktów |
| node_intent_start | gateway | ✓ | Bramka intencji (tylko cold start) |
| node_classifier | classifier | ✓ | Klasyfikuje intencję użytkownika |
| node_orchestrator | router | ✗ | Routuje na podstawie intencji |
| node_match_router | counter | ✗ | Inkrementuje licznik, routuje do matchera |
| node_klient | matcher | ✓ | Dopasowuje klienta |
| node_produkt | matcher | ✓ | Dopasowuje produkt |
| node_osoba | matcher | ✓ | Dopasowuje osobę kontaktową |
| node_konfiguracja | matcher | ✓ | Dopasowuje konfigurację (+ auto-LOC) |
| node_adres | matcher | ✓ | Dopasowuje adres instalacji |
| node_ilosc | extractor | ✓ | Wyciąga ilość sztuk |
| node_data_rozpoczecia | extractor | ✓ | Wyciąga datę rozpoczęcia |
| node_czas_trwania | extractor | ✓ | Wyciąga czas trwania w miesiącach |
| node_generuj_oferte | terminal | ✗ | Generuje numer oferty |
| node_zapytanie | I/O | ✗ | Jedyny punkt kontaktu z userem |

---

## node_fetch_lists

**Kiedy:** pierwsza tura, gdy `lista_klientow == None`.

**Akcja:** wołuje mockowane API.

**Zwraca:**
```python
{
    "lista_klientow": [...],   # [{id, nazwa, nip, regon}, ...]
    "lista_produktow": [...],  # [{id, nazwa}, ...]
    "etap": "zbieranie",
}
```

---

## node_intent_start

**Kiedy:** pierwsza tura użytkownika (cold start).

**Prompt:** `intent_start`

**User content:**
```
Kontekst (pytanie agenta): (brak)
Wiadomość użytkownika: <ostatnia_odpowiedz>
```

**Oczekiwana odpowiedź LLM:**
```json
{"proceed": true}
{"proceed": false, "reason": "Temat poza zakresem — zapytano o przepisy."}
```

**Logika:**
- `proceed: true` → `{}` (brak zmian) → cold start idzie do `node_match_router`
- `proceed: false` → ustawia `etap="koniec"` z komunikatem odmowy

**Co LLM przepuszcza:** pytania o ofertę, produkty, wybory z listy, prośby o pomoc.
**Co LLM blokuje:** przepisy kulinarne, pogoda, kod źródłowy, tematy kompletnie off-topic.

---

## node_classifier

**Prompt:** `classifier`

**User content:**
```
Ostatnie pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
Aktualny stan:
  id_klienta: K001
  id_produktu: <brak>
  id_osoby: <brak>
  id_konfiguracji: <brak>
  id_adresu: <brak>
  etap: zbieranie
```

**Oczekiwana odpowiedź LLM:**
```json
{"intencja": "answer",  "pola_do_update": null}
{"intencja": "update",  "pola_do_update": ["id_klienta"]}
{"intencja": "accept",  "pola_do_update": null}
{"intencja": "exit",    "pola_do_update": null}
{"intencja": "unclear", "pola_do_update": null}
```

**Zwraca:**
```python
{"intencja": "answer", "pola_do_update": None}
```

**Ważne zachowania classifiera:**
- `update` tylko gdy user **wprost** mówi "zmień X", "chcę innego", "jednak"
- `answer` gdy user podaje wartość (nawet nieistniejącą) — node matchujący potem się nie powie
- `unclear` tylko gdy kompletnie nie da się określić (np. "asdf", "???")
- `pola_do_update` zawiera TYLKO pola wprost wymienione przez usera — kaskada sama wyczyści zależne

---

## node_orchestrator

**Brak LLM.** Czysta logika routing'u.

**Dla `intencja == "update"`:**
1. Pobiera `pola_do_update` z state
2. **Guardrail:** usuwa `"id_konfiguracji"` jeśli agent właśnie pytał o brakujące grupy — to był answer, nie update
3. Dla każdego pola wywołuje `build_node_output(node_name, None)` — kaskadowe nullowanie
4. Dorzuca `{"historia_zmian": ["Zmiana: klient, produkt"]}` (accumulator)

**Zwraca:** dict z wyzerowanymi polami + `historia_zmian`.

---

## node_match_router

**Brak LLM.** Tylko:
```python
{"match_rounds": state.get("match_rounds", 0) + 1}
```

Routing decyduje `_route_match_router()`.

---

## node_klient

**Input type:** `list_match`
**Prompt:** `node_klient`

**User content:**
```
Pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
Dostępni klienci: [{"id": "K001", "nazwa": "...", "nip": "...", ...}]
```

**Oczekiwana odpowiedź LLM:**
```json
{"id": "K001"}                         // dopasowano
{"id": null, "attempted": "firma ABC"} // nie dopasowano
```

**Walidacja kodu:**
- `matched_id` musi być w `{k["id"] for k in lista_klientow}` — inaczej `None`

**Side effects przy dopasowaniu** (`build_node_output`):
- Pobiera `dane_klienta` przez `pobierz_dane_klienta(id)`
- Kaskadowo zeruje: `id_osoby`, `id_adresu`, `dane_klienta` (jeśli zmiana)

---

## node_produkt

**Input type:** `list_match`
**Prompt:** `node_produkt`

**User content:**
```
Pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
Dostępne produkty: [{"id": "P001", "nazwa": "..."}]
```

**Side effects przy dopasowaniu:**
- Pobiera `dane_produktu` przez `pobierz_dane_produktu(id)`
- Kaskadowo zeruje: `id_konfiguracji`, `id_adresu`, `dane_produktu`, `wymaga_adresu`

---

## node_osoba

**Input type:** `list_match`
**Prompt:** `node_osoba`

**User content:**
```
Pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
Dostępne osoby kontaktowe: [{"id": "O001", "nazwa": "Jan Kowalski"}]
```

**Uwaga w prompcie:** ID osoby zaczyna się od "O" — LLM nie powinien zwracać K..., P..., CONF...

**Brak side effects** — `id_osoby` nie ma zależnych pól.

---

## node_konfiguracja

**Input type:** `list_match`
**Prompt:** `node_konfiguracja`

### Dwa tryby w jednym node'u

**Tryb 1 — Auto-selekcja LOC grup (bez LLM):**
```python
auto_loc = {
    grp["id"]: next(c["id"] for c in grp["konfiguracje"] if "LOC" in c["id"])
    for grp in all_grupy
    if grp["id"] not in existing and _is_loc_group(grp)
}
```
`_is_loc_group` → True gdy WSZYSTKIE opcje mają "LOC" w id.

**Tryb 2 — Dopasowanie LLM dla regularnych grup:**

**User content:**
```
Pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
Grupy konfiguracji do dopasowania: [{"id": "G001", "nazwa": "Liczba stanowisk", "konfiguracje": [...]}]
```

**Oczekiwana odpowiedź LLM:**
```json
{"G001": "CONF001", "G006": "CONF013"}         // wszystkie lub część grup
{"attempted": "100 stanowisk"}                 // nie dopasowano żadnej
```

**Walidacja:**
- Klucz musi być w `valid_conf_ids` (lista podanych grup)
- Wartość musi być w `valid_conf_ids[klucz]` (opcje tej grupy)
- Ignoruje klucze i wartości spoza dozwolonego zakresu

**Merge:** `merged = {**existing, **auto_loc, **new_matches}`

**Side effect:** `compute_wymaga_adresu(merged)` → ustawia `wymaga_adresu`

---

## node_adres

**Input type:** `address_input`
**Prompt:** `node_adres`

**User content:**
```
Pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
LOC konfiguracje bez adresu: ["LOC0001", "LOC_CONF008"]
Dostępne adresy (jeszcze nie zajęte): [{"id": "A001", "adres": "ul. Krakowska 10, Kraków"}]
```

**Oczekiwana odpowiedź LLM:**
```json
{"LOC0001": "A001"}                    // para loc_conf_id → adres_id
{"attempted": "krakowska"}             // nie dopasowano
```

**Walidacja:**
- Klucz musi być w `missing_loc` (LOC conf bez adresu)
- Wartość musi być w `valid_addr_ids` (wszystkie adresy klienta)
- Wartość NIE może być w `used_in_match` (unikalność adresu)

**Merge:** `{**existing_addr, **new_matches}`

---

## node_ilosc / node_data_rozpoczecia / node_czas_trwania

**Input type:** `direct_input`

**User content (wszystkie trzy):**
```
Pytanie agenta: <ostatnie_pytanie || "(brak)">
Odpowiedź usera: <ostatnia_odpowiedz>
```

**Oczekiwane odpowiedzi LLM:**

`node_ilosc`:
```json
{"value": 5}
{"value": null, "attempted": "kilka"}
```

`node_data_rozpoczecia`:
```json
{"value": "2026-05-01"}
{"value": null, "attempted": "w maju"}
```

`node_czas_trwania`:
```json
{"value": 12}              // "12", "12 miesięcy", "rok" → 12
{"value": 24}              // "2 lata" → 24
{"value": null, "attempted": "długo"}
```

**Walidacja kodu:**

| Node | Walidacja |
|------|-----------|
| `node_ilosc` | `isinstance(value, int) and value > 0` |
| `node_data_rozpoczecia` | `date.fromisoformat(value)` i `d >= date.today()` |
| `node_czas_trwania` | `isinstance(value, int) and value > 0` |

Wartość niespełniająca warunków → `None` (jak brak dopasowania).

---

## node_generuj_oferte

**Brak LLM.**

**Buduje payload:**
```python
{
    "id_klienta":      state["id_klienta"],
    "id_osoby":        state["id_osoby"],
    "id_produktu":     state["id_produktu"],
    "id_konfiguracji": list(id_konfiguracji.values()),   # spłaszczone do listy
    "id_adresow":      [{"id_konfiguracji": loc, "id_adresu": addr}
                        for loc, addr in id_adresu_dict.items()],
    "ilosc_sztuk":     state["ilosc_sztuk"],
    "data_rozpoczecia": state["data_rozpoczecia"],
    "czas_trwania":    state["czas_trwania"],
}
```

**Walidacja w `generuj_oferte()`:**
- Wszystkie wymagane pola obecne
- Każda LOC konfiguracja ma wpis w `id_adresow`
- Żadna non-LOC konfiguracja nie ma wpisu w `id_adresow`

**Zwraca:**
```python
{
    "etap": "koniec",
    "numer_oferty": "OFR-00123",
    "messages": [{"role": "assistant", "content": "Oferta została wygenerowana: **OFR-00123**"}],
}
```

---

## node_zapytanie

**Brak LLM.** Jedyny punkt I/O.

### Budowanie wiadomości

```python
data = _build_message(state)    # → strukturalny dict
pytanie = _format_structured(data)  # → markdown string
```

#### _build_message — typy wyjściowe

| type | Kiedy | Kluczowe pola |
|------|-------|---------------|
| `"koniec"` | `etap == "koniec"` | `message: str` |
| `"summary"` | `is_complete()` | `klient, osoba, produkt, konfiguracja[], adresy[], ...` |
| `"unclear"` | `intencja == "unclear"` | `poprzednie_pytanie` |
| `"list_select"` | node_klient / node_produkt / node_osoba | `field, opcje[], failed` |
| `"config_select"` | node_konfiguracja | `juz_wybrane[], brakujace_grupy[], failed` |
| `"address_select"` | node_adres | `lokalizacje[], failed` |
| `"direct_input"` | node_ilosc / node_data / node_czas | `pytania[{node, question, failed}]` |
| `"error"` | brak dostępnych node'ów | — |

#### _format_structured — formatowanie markdown

- `list_select` → pytanie + tabela markdown (ID, Nazwa, [NIP, REGON dla klientów])
- `config_select` → pytanie + tabela (Grupa | Konfiguracje z `<br>`)
- `address_select` → nagłówek + tabela per lokalizacja (ID | Adres)
- `direct_input` → lista pytań (jedno pod drugim)
- `summary` → sekcje z `**bold**`, listami `-`, separatorem `---`

### Zapis stanu

**Tryb koniec:**
```python
{
    "messages": [assistant_msg],
    "oferta_summary": _build_oferta_summary(state),
    "active_turn": None,
    "last_failed_match": None,
}
# NIE wywołuje interrupt()
```

**Tryb normalny:**
```python
odpowiedz = interrupt(pytanie)   # ← zawiesza graf
{
    "messages": [assistant_msg, user_msg],
    "ostatnie_pytanie": pytanie,
    "ostatnia_odpowiedz": odpowiedz,
    "active_turn": active_turn,
    "last_failed_match": None,
    "match_rounds": 0,
    "tried_nodes": [],
}
```

### _build_oferta_summary — format dla parent grafu

```
[OFERTA OFR-00123 | wygenerowana 2026-03-23]

Klient: Firma Logistyczna Sp. z o.o. (NIP: 1234567890)
Osoba kontaktowa: Jan Kowalski
Produkt: Pakiet Biurowy Standard
Konfiguracja: Liczba stanowisk: 5 stanowisk | Prędkość: 10 MBPS
Adres (Lokalizacja): ul. Krakowska 10, Kraków
Ilość sztuk: 1
Data rozpoczęcia: 2026-12-12
Czas trwania: 12 mies.

Zmiany podczas tworzenia:
  - Zmiana: produkt
```

### Wrapper _make_matcher_node

Każdy node matchujący owijany jest w `_make_matcher_node`:

```python
def _make_matcher_node(node_name, fn):
    def wrapper(state, config):
        result = fn(state, config)
        tried = list(state.get("tried_nodes") or []) + [node_name]
        attempted = result.pop("_attempted", None)
        field = NODE_FIELD_MAP.get(node_name)
        matched = field is not None and result.get(field) is not None

        # is_primary:
        # - list_match → available[0] == node_name
        # - direct_input/address_input → active_turn == input_type

        if not matched and is_primary and question_matches and user_input.strip():
            result["last_failed_match"] = {"node": node_name, "user_input": attempted or user_input}

        return {**result, "tried_nodes": tried}
```
