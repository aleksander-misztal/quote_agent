# Scenariusze rozmowy — krok po kroku

## Legenda

```
→  routing do node'a
⟳  pętla (powrót do match_router)
✓  pole zapisane w stanie
✗  dopasowanie nieudane
💬 wiadomość do użytkownika (interrupt)
```

---

## Scenariusz 1: Happy path — produkt bez LOC

Użytkownik wybiera Pakiet Biurowy Premium (P002) który nie wymaga adresu.

```
User: "Przygotuj ofertę"
  → _route_entry: lista_klientow=None → "fetch_lists"
  → node_fetch_lists: pobiera listy
  → node_intent_start: "przygotuj ofertę" → proceed=true → {}
  → node_match_router (rounds=1)
  → _route_match_router:
      available = [node_klient, node_produkt, node_ilosc, node_data, node_czas]
      next = node_klient (list_match, brak ochrony)
  → node_klient: brak ostatnie_pytanie → LLM nie może dopasować "przygotuj ofertę"
      matched=None, is_primary=True (available[0]), question_matches=True (cold start)
      tried_nodes=["node_klient"]
  → node_match_router (rounds=2)
  → node_produkt: j.w. → None
      tried_nodes=["node_klient", "node_produkt"]
  → ... (node_ilosc, node_data, node_czas) → wszystko None
  → _route_match_router: available-tried=[] → "zapytanie"

💬 node_zapytanie:
    active_turn = None (node_klient jest list_match)
    pytanie = "Dla którego klienta przygotować ofertę?\n\n| ID | Nazwa |..."
    interrupt(pytanie)

User: "Firma Logistyczna"
  → node_classifier:
      intencja="answer"
  → node_orchestrator: {} (answer)
  → node_match_router (rounds=1)
  → node_klient: "Firma Logistyczna" → LLM: {"id": "K001"}
      ✓ id_klienta="K001", dane_klienta={...}
      tried_nodes=["node_klient"]
  → node_match_router (rounds=2)
  → node_produkt: "Firma Logistyczna" → LLM: null (nie o produkcie)
      tried_nodes=["node_klient", "node_produkt"]
  → node_osoba: available, ale "Firma Logistyczna" → null
  → node_ilosc: active_turn=None, ostatnie_pytanie="Dla którego klienta..."
      → chroniony! (direct_input, active_turn!=direct_input, ostatnie_pytanie!=None)
      ↓ router zwraca "zapytanie"

💬 node_zapytanie:
    active_turn = None (node_produkt jest list_match, bo klient już wybrany)
    pytanie = "Który produkt Cię interesuje?\n\n| ID | Nazwa |..."

[...podobnie dla produktu, osoby, konfiguracji...]

User: "10 stanowisk, Basic 8/5"
  → node_konfiguracja: dopasowuje obie grupy w jednej rundzie
      ✓ id_konfiguracji={"G002": "CONF004", "G003": "CONF006"}
      wymaga_adresu=False (brak LOC w wartościach)

[po konfiguracji: node_ilosc, node_data, node_czas stają się primary]

💬 node_zapytanie:
    active_turn = "direct_input"
    pytanie = "Ile sztuk?\nKiedy ma się rozpocząć...?\nNa ile miesięcy...?"

User: "2 sztuki, od 2026-06-01, na 24 miesiące"
  → node_ilosc: ✓ ilosc_sztuk=2
  → node_data_rozpoczecia: ✓ data_rozpoczecia="2026-06-01"
  → node_czas_trwania: ✓ czas_trwania=24

💬 node_zapytanie:
    is_complete() = True → type="summary"
    pytanie = "## Podsumowanie oferty\n**Klient:** ...\n---\nCzy zatwierdzić?"

User: "tak"
  → node_classifier: intencja="accept"
  → node_orchestrator: etap="podsumowanie"
  → node_generuj_oferte: → OFR-00042
      etap="koniec", numer_oferty="OFR-00042"

💬 node_zapytanie:
    type="koniec" → "Oferta została wygenerowana: **OFR-00042**\n\nDziękujemy!"
    oferta_summary = "[OFERTA OFR-00042 | ...]"
    NIE interrupt() → END
```

---

## Scenariusz 2: Cold start z danymi

Użytkownik podaje część danych w pierwszej wiadomości.

```
User: "Przygotuj ofertę dla Firmy Logistycznej, produkt standard"
  → node_fetch_lists → node_intent_start: proceed=true
  → node_match_router (rounds=1)
  → node_klient:
      last_q = None (cold start) → question_matches=True
      active_turn=None → BRAK ochrony nawet dla direct_input
      LLM: "Firma Logistyczna" → {"id": "K001"} ✓
  → node_match_router (rounds=2)
  → node_produkt:
      LLM: "standard" → {"id": "P001"} ✓
  → node_osoba: brak danych o osobie → null
  → node_konfiguracja: brak danych → null
  → node_ilosc:
      input_type="direct_input", active_turn=None, ostatnie_pytanie=None
      → cold start wyjątek → NIE blokowane
      LLM: brak liczby → null
  → node_data_rozpoczecia, node_czas_trwania: j.w. → null
  → "zapytanie"

💬 node_zapytanie:
    available[0] = node_osoba (list_match)
    active_turn = None
    pytanie = "Kto jest osobą kontaktową?\n\n| ID | Nazwa |..."
```

**Kluczowa różnica vs normalny flow:** node_ilosc/data/czas były uruchomione w cold start mimo brak active_turn="direct_input" — dzięki warunkowi `ostatnie_pytanie == None`.

---

## Scenariusz 3: Produkt LOC (wymaga adresu)

```
User wybiera "Pakiet LOC_Mobilny" (P003).

P003 ma grupy:
  G004: Pakiet danych → [LOC_CONF008, LOC_CONF009]  ← WSZYSTKIE LOC → auto-select
  G005: Okres umowy   → [CONF010, CONF011]           ← regularne

→ node_konfiguracja:
    _is_loc_group(G004) = True → auto_loc = {"G004": "LOC_CONF008"}
    missing_regular = [G005]
    LLM (tylko G005): user wskazuje "12 miesięcy" → {"G005": "CONF010"}
    merged = {"G004": "LOC_CONF008", "G005": "CONF010"}
    compute_wymaga_adresu(merged) = True (LOC w wartości)
    ✓ id_konfiguracji, wymaga_adresu=True

→ node_match_router: has_missing_addresses()=True → node_adres dostępny

💬 node_zapytanie:
    active_turn = "address_input"
    pytanie = "Konfiguracje wymagające adresu instalacji:
               **Lokalizacja: 10GB + router stacjonarny**
               | ID | Adres |
               |:---|:------|
               | A001 | ul. Krakowska 10, Kraków |
               | A002 | ul. Logistyczna 5, Katowice |"

User: "Kraków"
  → node_adres:
      active_turn="address_input" → nie blokowany
      LLM: "Kraków" → {"LOC_CONF008": "A001"}
      walidacja: LOC_CONF008 ∈ missing_loc ✓, A001 ∈ valid_addr_ids ✓
      ✓ id_adresu={"LOC_CONF008": "A001"}

→ has_missing_addresses() = False (LOC_CONF008 ma adres)
→ pętla idzie dalej do direct_input nodes
```

**Uwaga:** gdy jest wiele LOC konfiguracji, node_adres obsługuje je stopniowo — można podać kilka adresów na raz (walidacja unikalności) lub po jednym.

---

## Scenariusz 4: Nieudany match — retry

```
💬 "Dla którego klienta przygotować ofertę?"
    | ID  | Nazwa                        | NIP        | REGON     |
    | K001 | Firma Logistyczna Sp. z o.o. | 1234567890 | 123456789 |
    ...

User: "Januszex Sp. z o.o."
  → node_klient: LLM → {"id": null, "attempted": "Januszex Sp. z o.o."}
      matched=None, is_primary=True, question_matches=True
      → last_failed_match = {"node": "node_klient", "user_input": "Januszex Sp. z o.o."}
  → node_produkt, node_osoba, ... → null (brak ochrony, ale też brak dopasowania)
  → "zapytanie"

💬 node_zapytanie:
    _build_message → type="list_select", failed="Januszex Sp. z o.o."
    pytanie = 'Dla którego klienta przygotować ofertę? (nie mogłem znaleźć "Januszex Sp. z o.o.")
               | ID | Nazwa | NIP | REGON |...'

User: "K001"
  → node_klient: LLM → {"id": "K001"} ✓
      last_failed_match = None (reset przy pytaniu)
```

**Klucz:** `last_failed_match` jest ustawiane **tylko** przez node który był "primary" i nie dopasował. Inne node'y próbujące "przy okazji" nie ustawiają failed_match.

---

## Scenariusz 5: Zmiana w trakcie (update)

```
[Stan: id_klienta=K001, id_produktu=P001, id_osoby=O001, konfiguracja w toku]

💬 "Wybierz konfigurację:..."

User: "jednak zmień klienta na TechStart"
  → node_classifier:
      intencja="update", pola_do_update=["id_klienta"]

  → node_orchestrator:
      build_node_output("node_klient", None):
        id_klienta=None, dane_klienta=None, id_osoby=None, id_adresu=None
      historia_zmian += ["Zmiana: klient"]
      ZWRACA: {id_klienta: None, dane_klienta: None, id_osoby: None, id_adresu: None,
               historia_zmian: ["Zmiana: klient"]}

  UWAGA: id_produktu=P001 i id_konfiguracji=... NIE są zerowane
          (kaskada klienta nie sięga produktu)

  → node_match_router:
      available = [node_klient, node_osoba, node_konfiguracja, ...]
      node_klient first → "node_klient" → uruchomiony z "TechStart"
      ✓ id_klienta="K002", dane_klienta={TechStart...}

💬 "Kto jest osobą kontaktową?"
    (lista osób TechStart)
```

---

## Scenariusz 6: Zmiana produktu — pełna kaskada

```
User: "zmień produkt na Premium"
  → node_orchestrator:
      build_node_output("node_produkt", None):
        id_produktu=None
        → kaskada: id_konfiguracji=None, id_adresu=None, dane_produktu=None
        → wymaga_adresu reset

  → node_match_router:
      available = [node_produkt, node_osoba, ...]
      (node_klient i node_osoba mogą być już wybrane → nie w available)
```

**Ważne:** `id_klienta` i `id_osoby` są **zachowane** po zmianie produktu — kaskada idzie tylko w dół.

---

## Scenariusz 7: Classifier guardrail

```
[Stan: id_konfiguracji={"G001": "CONF001"}, G006 jeszcze nie wybrana]

💬 "Wybierz konfigurację dla brakujących grup:
    | Prędkość połączenia | CONF012: 5 MBPS<br>CONF013: 10 MBPS |"

User: "5 MBPS"
  → node_classifier: widzi "5" + kontekst konfiguracji
      intencja="update", pola_do_update=["id_konfiguracji"]  ← błąd LLM!

  → node_orchestrator GUARDRAIL:
      "id_konfiguracji" ∈ pola AND has_missing_config_groups() = True
      → usuwa "id_konfiguracji" z pola
      → pola = [] → traktuje jak "answer" → zwraca {}

  → node_match_router: uruchamia node_konfiguracja
  → node_konfiguracja: "5 MBPS" → {"G006": "CONF012"} ✓
```

---

## Scenariusz 8: Unclear → dopytanie

```
💬 "Który produkt Cię interesuje?"

User: "hmm"
  → node_classifier: intencja="unclear"
  → node_orchestrator: {} (nic nie robi)
  → _route_after_orchestrator: "unclear" → "zapytanie"

💬 node_zapytanie:
    _build_message → type="unclear"
    pytanie = "Nie zrozumiałem Twojej odpowiedzi.
               Poprzednie pytanie: Który produkt Cię interesuje?
               Proszę odpowiedz wybierając jedną z podanych opcji."
```

**Ważne:** `last_failed_match` NIE jest ustawiane przy unclear — to inny mechanizm (intencja, nie dopasowanie).

---

## Scenariusz 9: Rezygnacja

```
💬 "## Podsumowanie oferty\n..."

User: "rezygnuję"
  → node_classifier: intencja="exit"
  → node_orchestrator: etap="koniec"
  → _route_after_orchestrator: "exit" → "zapytanie"

💬 node_zapytanie:
    type="koniec", _build_koniec_message():
      brak "OFR-" w messages → "Rozumiem, rezygnujesz z oferty. Dziękujemy za kontakt."
    oferta_summary = "[OFERTA — | wygenerowana 2026-03-23]\nKlient: ..." ← z tego co zebrano
    NIE interrupt() → END
```

---

## Scenariusz 10: Direct input blokada — różne pola w różnych turach

```
[Stan: klient i produkt wybrane, konfiguracja wybrana, wymaga_adresu=False]

💬 "Ile sztuk?\nKiedy ma się rozpocząć...?\nNa ile miesięcy...?"
    active_turn = "direct_input"

User: "3"
  → node_match_router (rounds=1):
      next = node_ilosc (direct_input)
      active_turn="direct_input" == "direct_input" → PRZEPUSZCZONY
  → node_ilosc: "3" → ✓ ilosc_sztuk=3

  → node_match_router (rounds=2):
      next = node_data_rozpoczecia
      active_turn="direct_input" → PRZEPUSZCZONY
  → node_data_rozpoczecia: "3" → nie wygląda jak data → null
      tried_nodes=["node_ilosc", "node_data_rozpoczecia"]

  → node_match_router (rounds=3):
      next = node_czas_trwania
      active_turn="direct_input" → PRZEPUSZCZONY
  → node_czas_trwania: "3" → ✓ czas_trwania=3
      tried_nodes=["node_ilosc", "node_data_rozpoczecia", "node_czas_trwania"]

  → match_router: available-tried = [] → "zapytanie"

💬 node_zapytanie:
    active_turn = "direct_input" (data_rozpoczecia jeszcze brak)
    pytanie = "Kiedy ma się rozpocząć świadczenie usług? (podaj datę, np. 2026-05-01)"

User: "od 2026-07-01"
  → node_data_rozpoczecia: ✓ data_rozpoczecia="2026-07-01"
```

**Kluczowe:** node_czas_trwania dopasował "3" mimo że agent nie pytał o miesiące. Działa to poprawnie bo active_turn="direct_input" — user odpowiadał na grupowe pytanie o wszystkie direct_input pola.

---

## Scenariusz 11: Direct input blokada — poza swoją turą

```
💬 "Dla którego klienta przygotować ofertę?"
    active_turn = None (node_klient to list_match)

User: "5 sztuk"
  → node_match_router (rounds=1):
      next = node_klient (list_match) → nie ma ochrony → uruchomiony
  → node_klient: "5 sztuk" → null (nie ma klienta o nazwie "5 sztuk")

  → node_match_router (rounds=2):
      next = node_ilosc (direct_input)
      active_turn=None != "direct_input"
      ostatnie_pytanie = "Dla którego klienta..." != None
      → ZABLOKOWANY → "zapytanie"

💬 node_zapytanie:
    (node_klient znowu jako primary, z failed_match="5 sztuk" jeśli question_matches)
```

**Efekt:** "5" z "5 sztuk" NIE trafia do `ilosc_sztuk`. Ochrona działa.
