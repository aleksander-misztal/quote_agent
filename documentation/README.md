# Agent Ofertowy B2B — Dokumentacja

## Czym jest ten system

Agent ofertowy B2B to gałąź większego grafu konwersacyjnego. Prowadzi użytkownika przez proces tworzenia oferty handlowej — zbiera klienta, produkt, konfigurację, adresy, ilość, datę i czas trwania, po czym generuje numer oferty. Po zakończeniu zapisuje `oferta_summary` dla parent grafu.

## Struktura plików

```
agent/
├── app.py          — UI Gradio (renderowanie, routing sesji)
├── graph.py        — definicja grafu LangGraph, routing, node_zapytanie, formatowanie wiadomości
├── nodes.py        — implementacje wszystkich node'ów (LLM calls, walidacja)
├── helpers.py      — logika dostępności node'ów, kaskady, NODE_CONFIG
├── state.py        — schemat stanu (OfertaState) i INITIAL_STATE
├── prompts.py      — provider promptów (Langfuse + fallback statyczny)
├── settings.py     — klucze API, modele per node, prompty fallback
├── tools.py        — mockowane API (klienci, produkty, generowanie oferty)
└── tests/
    ├── test_helpers.py              — testy helpers (dostępność, kaskady, is_complete)
    ├── test_new_nodes.py            — testy walidacji node_ilosc/data/czas
    └── test_route_match_router.py   — testy routingu pętli matchowania
```

## Pliki dokumentacji

| Plik | Zawartość |
|------|-----------|
| [flow.md](flow.md) | Pełny opis przepływu, routing, warunki, pętla matchowania |
| [state.md](state.md) | Schemat stanu, cykl życia pól, kaskady zależności |
| [nodes.md](nodes.md) | Wszystkie node'y — wejście, logika, wyjście |
| [prompts.md](prompts.md) | System promptów, provider, składanie user_content |
| [scenarios.md](scenarios.md) | Scenariusze rozmowy krok po kroku |

## Technologia

- **LangGraph** — StateGraph z MemorySaver (checkpointing), `interrupt()` dla I/O
- **OpenAI** — GPT-4o-mini dla node'ów matchujących, GPT-4o dla krytycznych (classifier można podnieść)
- **Langfuse** — zarządzanie promptami z cache TTL 5 min + observability / tracing
- **Gradio** — UI z custom HTML/CSS, renderowanie markdown (tabele, bold, listy)
