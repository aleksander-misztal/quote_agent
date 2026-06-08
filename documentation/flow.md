# Przepływ grafu — szczegółowy opis

## Diagram wysokopoziomowy

```
START
  │
  ▼ _route_entry
  ├─── brak list ──────────────► node_fetch_lists ──► node_intent_start
  ├─── pierwsza tura (ma listy) ► node_intent_start
  └─── kolejne tury ────────────► node_classifier
                                        │
                                        ▼
                                  node_orchestrator
                                        │
                          ┌─────────────┼──────────────┐
                      exit/unclear   accept          answer/update
                          │             │                 │
                          ▼             ▼                 ▼
                    node_zapytanie  node_generuj_oferte  node_match_router
                    (pożegnanie)         │                    │
                          │             ▼              (pętla matchowania)
                          ▼       node_zapytanie             │
                         END       (koniec)            node_zapytanie
                                        │              (pytanie do usera)
                                       END                   │
                                                         interrupt()
                                                             │
                                                        user odpowiada
                                                             │
                                                        node_classifier
                                                        (kolejna tura)
```

---

## 1. Routing wejściowy — `_route_entry`

**Cel:** zdecydować czy potrzebujemy pobrać listy, sprawdzić intencję czy przejść prosto do klasyfikacji.

```
lista_klientow == None  →  "fetch_lists"   (node_fetch_lists)
ostatnie_pytanie == None AND ma listy  →  "intent_check"  (node_intent_start)
inaczej  →  "classifier"  (node_classifier)
```

**Dlaczego `ostatnie_pytanie`?** To sygnał "pierwsza tura użytkownika" — agent jeszcze nic nie pytał. Na cold start sprawdzamy intencję (czy dotyczy oferty B2B), przy kolejnych turach pomijamy to sprawdzenie.

---

## 2. node_fetch_lists

Jednorazowe pobranie list:
- `lista_klientow` ← `pobierz_liste_klientow()`
- `lista_produktow` ← `pobierz_liste_produktow()`
- `etap` ← `"zbieranie"`

Następnie → `node_intent_start`.

---

## 3. node_intent_start — bramka intencji

**Kiedy:** tylko przy pierwszej turze użytkownika (cold start).

**Wejście do LLM:**
```
Kontekst (pytanie agenta): (brak)
Wiadomość użytkownika: <ostatnia_odpowiedz>
```

**Decyzja:**
- `proceed: true` → zwraca `{}` (brak zmian stanu) → `node_match_router` (zimny start)
- `proceed: false` → ustawia `etap="koniec"` + komunikat odmowy → `node_zapytanie` → END

**Dlaczego cold start idzie do `node_match_router` zamiast `node_zapytanie`?**
User mógł podać wszystkie dane w pierwszej wiadomości. Próbujemy je wyekstrahować zanim zadamy pytanie.

---

## 4. node_classifier

**Kiedy:** każda kolejna tura (po pierwszym pytaniu agenta).

**Wejście do LLM:**
```
Ostatnie pytanie agenta: <ostatnie_pytanie>
Odpowiedź usera: <ostatnia_odpowiedz>
Aktualny stan:
  id_klienta: K001
  id_produktu: <brak>
  ...
```

**Wynik JSON:**
```json
{"intencja": "answer", "pola_do_update": null}
{"intencja": "update", "pola_do_update": ["id_klienta"]}
{"intencja": "accept", "pola_do_update": null}
{"intencja": "exit",   "pola_do_update": null}
{"intencja": "unclear","pola_do_update": null}
```

Następnie → `node_orchestrator`.

---

## 5. node_orchestrator — routing na podstawie intencji

```
intencja == "exit"    →  etap="koniec"  →  node_zapytanie (pożegnanie) → END
intencja == "accept"  →  etap="podsumowanie"  →  node_generuj_oferte
intencja == "unclear" →  {}  →  node_zapytanie (dopytanie)
intencja == "answer"  →  {}  →  node_match_router
intencja == "update"  →  nulluje wskazane pola  →  node_match_router
```

### Logika "update"

1. Bierze `pola_do_update` z classifiera
2. **Guardrail:** jeśli `"id_konfiguracji"` jest w polach ALE agent właśnie pytał o brakujące grupy → to był answer, nie update → usuwa `id_konfiguracji` z listy
3. Dla każdego pola wywołuje `build_node_output(node, None)` → kaskadowe nullowanie
4. Dorzuca wpis do `historia_zmian`

**Przykład guardrail:**
```
Agent pyta: "Wybierz konfigurację dla brakujących grup"
User: "5 stanowisk"
Classifier: intencja="update", pola_do_update=["id_konfiguracji"]  ← błąd classifiera
Guardrail: ma brakujące grupy → usuwa "id_konfiguracji" → pola=[] → traktuj jak answer
```

---

## 6. node_match_router — wejście do pętli matchowania

Inkrementuje `match_rounds` i routuje do pierwszego dostępnego node'a.

```python
def node_match_router(state, config):
    return {"match_rounds": state.get("match_rounds", 0) + 1}
```

Następnie `_route_match_router` decyduje dokąd:

### _route_match_router — reguły routingu

```
match_rounds > MAX_MATCH_ROUNDS (15)  →  "zapytanie"
available == []                        →  "zapytanie"

next_node = available[0]               # pierwszy nie-tried node
input_type = NODE_INPUT_TYPE[next_node]

JEŚLI input_type in ("direct_input", "address_input")
  AND active_turn != input_type
  AND ostatnie_pytanie != None
  →  "zapytanie"                       # chroniony node poza swoją turą

INACZEJ → next_node
```

**Kluczowa zasada: chronione node'y** (patrz sekcja niżej).

---

## 7. Pętla matchowania — szczegóły

### Kolejność dostępnych node'ów

`get_available_nodes(state)` zwraca listę w tej kolejności:

```python
1. node_klient        — jeśli lista_klientow != None AND id_klienta == None
2. node_produkt       — jeśli lista_produktow != None AND id_produktu == None
3. node_osoba         — jeśli dane_klienta != None AND id_osoby == None
4. node_konfiguracja  — jeśli dane_produktu != None AND has_missing_config_groups()
5. node_adres         — jeśli dane_klienta != None AND has_missing_addresses()
6. node_ilosc         — jeśli ilosc_sztuk == None
7. node_data_rozpoczecia — jeśli data_rozpoczecia == None
8. node_czas_trwania  — jeśli czas_trwania == None
```

### Mechanizm tried_nodes

Każdy node po wykonaniu dodaje się do `tried_nodes`. Router wyklucza już wypróbowane node'y:
```python
available = [n for n in get_available_nodes(state) if n not in tried]
```

Dzięki temu w jednej turze można przetworzyć kilka node'ów naraz (gdy user podał dużo danych).

### Chronione node'y — mechanizm active_turn

**Problem:** gdy agent pyta "Ile sztuk?", user odpowiada "5 stanowisk". Node `node_ilosc` mógłby wyextrahować "5" z "5 stanowisk" jako ilość — błędnie.

**Rozwiązanie:** `active_turn` blokuje chronione node'y gdy agent pytał o coś innego.

```
input_type == "direct_input"  AND  active_turn != "direct_input"  AND  ostatnie_pytanie != None
  → skip → "zapytanie"

input_type == "address_input"  AND  active_turn != "address_input"  AND  ostatnie_pytanie != None
  → skip → "zapytanie"
```

**Wyjątek — cold start:** gdy `ostatnie_pytanie == None` (pierwsza tura), chronione node'y są przepuszczane. User mógł podać wszystko od razu.

**Gdzie ustawia się `active_turn`?**
W `node_zapytanie`, patrząc na pierwszego dostępnego node'a:
```python
first_type = NODE_INPUT_TYPE.get(available[0]) if available else None
active_turn = first_type if first_type in ("direct_input", "address_input") else None
```

### Typy node'ów

| Typ | Node'y | Ochrona |
|-----|--------|---------|
| `list_match` | node_klient, node_produkt, node_osoba, node_konfiguracja | Brak — zawsze możliwe |
| `direct_input` | node_ilosc, node_data_rozpoczecia, node_czas_trwania | active_turn == "direct_input" |
| `address_input` | node_adres | active_turn == "address_input" |

### Mechanizm last_failed_match

Gdy node jest "primary" (pierwsze w kolejce / odpowiednia tura) i nie dopasuje:

```python
if not matched AND is_primary AND question_matches AND user_input.strip():
    out["last_failed_match"] = {"node": node_name, "user_input": display}
```

`question_matches` — keyword danego node'a musi być w ostatnim pytaniu (lub brak pytania = cold start).

**Efekt:** następne pytanie pokaże notę `(nie mogłem znaleźć "...")`.

`last_failed_match` jest resetowane przy każdym nowym pytaniu.

---

## 8. node_generuj_oferte

Wywoływany gdy `etap == "podsumowanie"` (user zaakceptował ofertę).

1. Buduje payload z całego stanu
2. Wywołuje `generuj_oferte(payload)` → walidacja + zwraca `"OFR-XXXXX"`
3. Ustawia `etap="koniec"`, `numer_oferty`, dorzuca wiadomość do `messages`

Następnie → `node_zapytanie` (pożegnanie) → END.

---

## 9. node_zapytanie — jedyny punkt I/O

**Budowanie wiadomości:**
```python
pytanie = _format_structured(_build_message(state))
```

`_build_message` zwraca strukturalny dict (typ + dane), `_format_structured` konwertuje na markdown.

**Dwa tryby:**

### Tryb "koniec"
```python
if etap == "koniec":
    return {
        "messages": [...],
        "oferta_summary": _build_oferta_summary(state),
        "active_turn": None,
        ...
    }
    # NIE wywołuje interrupt() — graph kończy się
```

### Tryb normalny
```python
odpowiedz = interrupt(pytanie)   # ← LangGraph zawiesza graf tutaj
return {
    "messages": [assistant, user],
    "ostatnie_pytanie": pytanie,
    "ostatnia_odpowiedz": odpowiedz,
    "active_turn": active_turn,   # ustawiony na typ pierwszego dostępnego
    ...
}
```

`interrupt()` zwraca wartość podaną przez `Command(resume=user_input)` przy wznawianiu.

---

## 10. Routing po node_zapytanie

```python
def _route_after_zapytanie(state):
    if etap == "koniec":  return END
    return "classifier"
```

---

## 11. Warunki zakończenia

### is_complete(state)

Wszystkie pola muszą być wypełnione:
```python
id_klienta != None
id_produktu != None
id_osoby != None
id_konfiguracji != None
ilosc_sztuk != None
data_rozpoczecia != None
czas_trwania != None
NOT has_missing_config_groups()    # wszystkie grupy konfiguracji wybrane
NOT has_missing_addresses()        # wszystkie LOC konfiguracje mają adres
```

### has_missing_config_groups(state)

```python
grupy = dane_produktu.grupy_konfiguracji
return any(grp["id"] not in id_konfiguracji for grp in grupy)
```

### has_missing_addresses(state)

```python
if not wymaga_adresu: return False
loc_conf_ids = [v for v in id_konfiguracji.values() if "LOC" in v]
return any(loc_id not in id_adresu for loc_id in loc_conf_ids)
```

---

## 12. Specjalny przypadek: LOC konfiguracje

Niektóre grupy konfiguracji mają **wszystkie** opcje z "LOC" w id (np. "Lokalizacja: Adres Instalacji"). Takie grupy są **auto-selekcjonowane** przez `node_konfiguracja` — bez angażowania LLM i bez pytania użytkownika.

```python
def _is_loc_group(grp):
    return bool(grp["konfiguracje"]) and all("LOC" in c["id"] for c in grp["konfiguracje"])
```

Auto-selekcja:
```python
auto_loc = {
    grp["id"]: next(c["id"] for c in grp["konfiguracje"] if "LOC" in c["id"])
    for grp in all_grupy
    if grp["id"] not in existing and _is_loc_group(grp)
}
```

Po auto-selekcji `wymaga_adresu` jest ustawiane na `True`, co aktywuje `node_adres` w kolejnych turach.

---

## 13. MAX_MATCH_ROUNDS = 15

Zabezpieczenie przed nieskończoną pętlą matchowania. Gdy `match_rounds > 15` → bezwarunkowe przejście do `node_zapytanie`.

W praktyce 15 rund wystarcza na dopasowanie wszystkich 8 node'ów nawet przy kilku nieudanych próbach.
