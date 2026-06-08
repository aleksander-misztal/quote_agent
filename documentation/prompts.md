# System promptów

## Architektura — Provider Pattern

```
nodes.py
    └── _call_llm(prompt_name, user_content, config)
              │
              ▼
         default_provider.get(prompt_name)
              │
              ├── LangfusePromptProvider  ← domyślnie w produkcji
              │       │
              │       ├── Langfuse.get_prompt(name, cache_ttl=300s)
              │       │     └── fallback=settings.FALLBACK_PROMPTS[name]
              │       └── hard fallback: settings.FALLBACK_PROMPTS[name]
              │
              └── StaticPromptProvider   ← w testach / offline
                      └── settings.FALLBACK_PROMPTS[name]
```

### LangfusePromptProvider

- Prompty są zarządzane w Langfuse UI (wersjonowanie, A/B testing, rollback)
- Cache TTL: 5 minut — po wygaśnięciu Langfuse odświeża w tle, bez blokowania
- Fallback do `settings.FALLBACK_PROMPTS` gdy Langfuse niedostępny
- Każde wywołanie LLM jest tracowane w Langfuse przez `CallbackHandler` (w `config`)

### StaticPromptProvider

Używany w testach. Odczytuje bezpośrednio z `settings.FALLBACK_PROMPTS`.

---

## Modele per node

Zdefiniowane w `settings.NODE_MODELS`:

| Node | Model |
|------|-------|
| classifier | gpt-4o-mini |
| intent_start | gpt-4o-mini |
| node_klient | gpt-4o-mini |
| node_produkt | gpt-4o-mini |
| node_osoba | gpt-4o-mini |
| node_konfiguracja | gpt-4o-mini |
| node_adres | gpt-4o-mini |
| node_ilosc | gpt-4o-mini |
| node_data_rozpoczecia | gpt-4o-mini |
| node_czas_trwania | gpt-4o-mini |

Modele można zmienić w `settings.py` bez dotykania logiki.

---

## Składanie wywołania LLM

```python
def _call_llm(prompt_name: str, user_content: str, config: RunnableConfig) -> str:
    system = default_provider.get(prompt_name)
    response = _llm(prompt_name).invoke(
        [SystemMessage(content=system), HumanMessage(content=user_content)],
        config=config,
    )
    return response.content
```

Struktura wiadomości: **zawsze `[SystemMessage, HumanMessage]`**.

`config` zawiera `CallbackHandler()` z Langfuse — wszystkie wywołania grupowane w jeden trace per sesja.

---

## Parsowanie odpowiedzi JSON

```python
def _parse_json(text: str) -> dict | list | None:
    text = text.strip()
    # usuń ```json ... ``` jeśli LLM dodał markdown code block
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        text = match.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None
```

Zwraca `None` przy błędzie parsowania — każdy node obsługuje `None` jako "brak dopasowania".

---

## Prompty — szczegółowy opis

### `intent_start`

**Cel:** zdecydować czy temat dotyczy oferty B2B.

**System prompt (skrót):**
```
Jesteś bramką intencji dla agenta ofertowego B2B.
Ocenić czy wiadomość dotyczy tworzenia oferty handlowej B2B.
Zwróć WYŁĄCZNIE JSON: {"proceed": true} lub {"proceed": false, "reason": "..."}
```

**Kryteria `proceed: true`:** pytania o ofertę, produkty, prośby o pomoc, próby wyboru z listy.
**Kryteria `proceed: false`:** przepisy, pogoda, kod źródłowy, tematy off-topic.

**Oczekiwany output:**
```json
{"proceed": true}
{"proceed": false, "reason": "Zapytano o przepis na ciasto."}
```

---

### `classifier`

**Cel:** sklasyfikować intencję użytkownika i wykryć chęć zmiany.

**System prompt — kluczowe zasady:**
```
Intencje:
- answer:  user odpowiada na pytanie agenta
- update:  user WPROST chce zmienić wcześniejszy wybór (słowa: "zmień", "jednak", "innego")
- accept:  user akceptuje ofertę
- exit:    user rezygnuje
- unclear: kompletnie niejasne (np. "asdf", "???")

WAŻNE: "answer" to dowolna wartość bez słów o zmianie — nawet nieistniejąca.
WAŻNE: "update" tylko gdy user WPROST mówi że chce zmienić.
WAŻNE: pola_do_update = TYLKO wymienione wprost przez usera, bez zależnych.
```

**User content:**
```
Ostatnie pytanie agenta: Dla którego klienta przygotować ofertę?
Odpowiedź usera: Firma Logistyczna
Aktualny stan:
  id_klienta: <brak>
  id_produktu: <brak>
  ...
```

**Oczekiwany output:**
```json
{"intencja": "answer", "pola_do_update": null}
{"intencja": "update", "pola_do_update": ["id_klienta"]}
```

---

### `node_klient`

**Cel:** dopasować odpowiedź usera do klienta z listy.

**System prompt — kluczowe zasady:**
```
Zwróć {"id": "<id>"} TYLKO gdy jednoznacznie wskazał opcję z listy.
Zwróć {"id": null, "attempted": "<fragment>"} gdy nie możesz dopasować.
NIE zgaduj. NIE wybieraj domyślnie.
Jeśli pytanie to "(brak)" → przeanalizuj CAŁĄ odpowiedź.
```

**User content:**
```
Pytanie agenta: Dla którego klienta przygotować ofertę?
                | ID | Nazwa | NIP | REGON |
                ...
Odpowiedź usera: Firma Logistyczna
Dostępni klienci: [{"id": "K001", "nazwa": "Firma Logistyczna Sp. z o.o.", ...}]
```

**Oczekiwany output:**
```json
{"id": "K001"}
{"id": null, "attempted": "firma ABC"}
{"id": null, "attempted": null}
```

---

### `node_produkt`

**Cel:** dopasować produkt. Identyczna struktura jak `node_klient`.

**User content:** zawiera `lista_produktow` zamiast klientów.

---

### `node_osoba`

**Cel:** dopasować osobę kontaktową.

**Dodatkowe ograniczenie w prompcie:**
```
ID osoby zaczyna się od O (np. O001).
Nigdy nie zwracaj ID klienta (K...), produktu (P...) ani konfiguracji (CONF...).
```

---

### `node_konfiguracja`

**Cel:** dopasować wybory użytkownika do grup konfiguracji produktu.

**System prompt — kluczowe zasady:**
```
Możesz otrzymać tylko CZĘŚĆ grup. Zwróć dict TYLKO dla grup które dostałeś.
Zwróć {"<id_grupy>": "<id_konfiguracji>", ...} — może być mniej niż wszystkich grup.
Zwróć {"attempted": "<fragment>"} gdy żadnej grupy nie dopasowano.
```

**User content:**
```
Pytanie agenta: Wybierz konfigurację:
                | Grupa | Konfiguracje |
                ...
Odpowiedź usera: 5 stanowisk, 10 MBPS
Grupy konfiguracji do dopasowania:
[
  {"id": "G001", "nazwa": "Liczba stanowisk", "konfiguracje": [
    {"id": "CONF001", "nazwa": "5 stanowisk"},
    ...
  ]},
  ...
]
```

**Oczekiwany output:**
```json
{"G001": "CONF001", "G006": "CONF013"}
{"G001": "CONF001"}              // tylko część
{"attempted": "100 stanowisk"}   // żadna nie dopasowana
```

---

### `node_adres`

**Cel:** dopasować LOC konfiguracje do adresów instalacji.

**System prompt — kluczowe zasady:**
```
Klucz = ID LOC konfiguracji z listy "LOC konfiguracje bez adresu".
Wartość = ID adresu z listy "Dostępne adresy".
Każdy adres max RAZ — nie powtarzaj.
Zwróć {"attempted": "<fragment>"} gdy żadnej pary nie dopasowano.
```

**User content:**
```
Pytanie agenta: Konfiguracje wymagające adresu instalacji:
                **Lokalizacja: Adres Instalacji**
                | ID | Adres |
                ...
Odpowiedź usera: ul. Krakowska 10, Kraków
LOC konfiguracje bez adresu: ["LOC0001"]
Dostępne adresy (jeszcze nie zajęte):
[{"id": "A001", "adres": "ul. Krakowska 10, Kraków"}]
```

**Oczekiwany output:**
```json
{"LOC0001": "A001"}
{"LOC0001": "A001", "LOC0002": "A003"}   // wiele par
{"attempted": "krakowska"}               // nie dopasowano
```

---

### `node_ilosc`

**Cel:** wyciągnąć liczbę całkowitą > 0.

**System prompt:**
```
Zwróć {"value": <liczba>} TYLKO gdy user WYRAŹNIE podał liczbę całkowitą > 0.
Nie przyjmuj wartości domyślnych. W razie wątpliwości zwróć null.
```

**Walidacja kodu:** `isinstance(value, int) and value > 0`

---

### `node_data_rozpoczecia`

**Cel:** wyciągnąć datę w formacie ISO 8601, nie wcześniejszą niż dziś.

**System prompt:**
```
Zwróć {"value": "YYYY-MM-DD"} gdy możesz jednoznacznie skonwertować do ISO 8601.
Nie przyjmuj dat domyślnych.
```

**Walidacja kodu:** `date.fromisoformat(value)` i `d >= date.today()`

---

### `node_czas_trwania`

**Cel:** wyciągnąć czas trwania w miesiącach.

**System prompt:**
```
Przelicz na miesiące:
  "12 miesięcy" → 12
  "1 rok" → 12
  "2 lata" → 24
  "12" (sama liczba) → 12   ← traktuj jako miesiące
```

**Walidacja kodu:** `isinstance(value, int) and value > 0`

---

## Podsumowanie przepływu promptów

```
1. nodes.py wywołuje _call_llm("node_klient", user_content, config)
2. _call_llm → default_provider.get("node_klient") → system prompt string
3. _call_llm → _llm("node_klient") → ChatOpenAI(model="gpt-4o-mini")
4. llm.invoke([SystemMessage(system), HumanMessage(user_content)], config=config)
5. Langfuse rejestruje trace (przez CallbackHandler w config)
6. response.content → string → _parse_json() → dict | None
7. Node waliduje dict i zwraca partial state update
```
