"""Agent ofertowy B2B — graf LangGraph.

Architektura flow:
  START → route_entry
    ↓ brak list          ↓ ma listy
  fetch_lists         classifier → orchestrator
    ↓                               ↓ exit/accept/unclear/answer/update
  zapytanie           node_match_router
    ↓ interrupt           ↓ routuje do pierwszego dostępnego node'a
  classifier ←── zapytanie ←── node_klient / node_produkt / node_osoba
                               node_konfiguracja / node_adres
                               (każdy wraca do node_match_router)
"""

import json

from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from langgraph.checkpoint.memory import MemorySaver
from langfuse.langchain import CallbackHandler

import settings
from state import OfertaState, INITIAL_STATE
from helpers import get_available_nodes, is_complete, has_missing_config_groups, NODE_FIELD_MAP, NODE_INPUT_TYPE, NODE_CONFIG
from nodes import (
    node_fetch_lists,
    node_intent_start,
    node_classifier,
    node_orchestrator,
    node_klient,
    node_produkt,
    node_osoba,
    node_konfiguracja,
    node_adres,
    node_ilosc,
    node_data_rozpoczecia,
    node_czas_trwania,
    node_generuj_oferte,
)

MAX_MATCH_ROUNDS = 15

_MATCHER_FUNCS = {
    "node_klient":           node_klient,
    "node_produkt":          node_produkt,
    "node_osoba":            node_osoba,
    "node_konfiguracja":     node_konfiguracja,
    "node_adres":            node_adres,
    "node_ilosc":            node_ilosc,
    "node_data_rozpoczecia": node_data_rozpoczecia,
    "node_czas_trwania":     node_czas_trwania,
}


def _make_matcher_node(node_name: str, fn):
    """Opakowuje node matchujący — dopisuje node_name do tried_nodes w zwracanym dict."""
    def wrapper(state: OfertaState, config: RunnableConfig) -> dict:
        result = fn(state, config)
        tried = list(state.get("tried_nodes") or [])
        if node_name not in tried:
            tried = tried + [node_name]
        attempted = result.pop("_attempted", None)
        field = NODE_FIELD_MAP.get(node_name)
        matched = field is not None and result.get(field) is not None
        user_input = state.get("ostatnia_odpowiedz") or ""
        out = {**result, "tried_nodes": tried}
        # last_failed_match ustawiamy TYLKO gdy node był "primary":
        # - list_match: available[0] == node_name
        # - direct_input / address_input: active_turn == input_type
        # + keyword check: pytanie zawierało słowo kluczowe dla tego node'a
        available = get_available_nodes(state)
        cfg = NODE_CONFIG.get(node_name, {})
        input_type = cfg.get("input_type")
        if input_type in ("direct_input", "address_input"):
            is_primary = state.get("active_turn") == input_type
        else:
            is_primary = bool(available) and available[0] == node_name
        keyword = cfg.get("keyword", "")
        last_q = (state.get("ostatnie_pytanie") or "").lower()
        # Na cold start (brak pytania) pomijamy keyword check
        question_matches = not last_q or keyword in last_q
        if not matched and is_primary and question_matches and user_input.strip():
            display = attempted or user_input
            out["last_failed_match"] = {"node": node_name, "user_input": display}
        return out
    wrapper.__name__ = fn.__name__
    return wrapper


# ---------------------------------------------------------------------------
# node_match_router — zwiększa licznik i routuje do pierwszego dostępnego node'a
# ---------------------------------------------------------------------------

def node_match_router(state: OfertaState, config: RunnableConfig) -> dict:
    return {"match_rounds": state.get("match_rounds", 0) + 1}


def _route_match_router(state: OfertaState) -> str:
    if state.get("match_rounds", 0) > MAX_MATCH_ROUNDS:
        return "zapytanie"
    tried = set(state.get("tried_nodes") or [])
    available = [n for n in get_available_nodes(state) if n not in tried]
    if not available:
        return "zapytanie"
    next_node = available[0]
    # Chronione node'y (direct_input, address_input) lecą TYLKO gdy agent zadał
    # dedykowane pytanie o ten typ — active_turn musi się zgadzać.
    # Poza tą turą → idź do zapytanie żeby agent zapytał wprost.
    # Cold start (ostatnie_pytanie=None) jest wyjątkiem — user mógł podać wszystko.
    input_type = NODE_INPUT_TYPE.get(next_node)
    if (
        input_type in ("direct_input", "address_input")
        and state.get("active_turn") != input_type
        and state.get("ostatnie_pytanie") is not None
    ):
        return "zapytanie"
    return next_node


# ---------------------------------------------------------------------------
# node_zapytanie — jedyny punkt kontaktu z userem (używa interrupt)
# ---------------------------------------------------------------------------

def _fmt_options(items: list, id_key: str, label_key: str) -> str:
    return "\n".join(f"  • {it[id_key]}: {it[label_key]}" for it in items)


def _build_koniec_message(state: dict) -> str:
    messages = state.get("messages") or []
    last_assistant = next(
        (m["content"] for m in reversed(messages) if m.get("role") == "assistant"),
        None,
    )
    if last_assistant and "OFR-" in last_assistant:
        return f"{last_assistant}\n\nDziękujemy! Oferta została wygenerowana."
    return "Rozumiem, rezygnujesz z oferty. Dziękujemy za kontakt. Do widzenia!"


def _build_summary_data(state: dict) -> dict:
    """Zwraca structured dict z danymi podsumowania oferty."""
    klienci = state.get("lista_klientow") or []
    klient_nazwa = next(
        (k["nazwa"] for k in klienci if k["id"] == state.get("id_klienta")),
        state.get("id_klienta", "—"),
    )
    osoba_id = state.get("id_osoby")
    klient = state.get("dane_klienta") or {}
    osoby = klient.get("osoby_kontaktowe", [])
    osoba = next((o for o in osoby if o["id"] == osoba_id), None)
    osoba_nazwa = osoba["nazwa"] if osoba else (osoba_id or "—")

    produkty = state.get("lista_produktow") or []
    produkt_nazwa = next(
        (p["nazwa"] for p in produkty if p["id"] == state.get("id_produktu")),
        state.get("id_produktu", "—"),
    )
    produkt = state.get("dane_produktu") or {}
    conf = state.get("id_konfiguracji") or {}
    grupy = produkt.get("grupy_konfiguracji", [])
    konfiguracja = []
    for grp in grupy:
        wybrany_id = conf.get(grp["id"])
        if wybrany_id and "LOC" not in wybrany_id:
            opcja = next((c for c in grp["konfiguracje"] if c["id"] == wybrany_id), None)
            konfiguracja.append({"grupa": grp["nazwa"], "opcja": opcja["nazwa"] if opcja else wybrany_id})

    id_adresu_dict = state.get("id_adresu") or {}
    adresy = []
    if id_adresu_dict:
        loc_names: dict[str, str] = {}
        for grp in grupy:
            for c in grp.get("konfiguracje", []):
                if "LOC" in c["id"]:
                    loc_names[c["id"]] = f"{grp['nazwa']}: {c['nazwa']}"
        klient_adresy = klient.get("adresy", [])
        adres_lookup = {a["id"]: a["adres"] for a in klient_adresy}
        for loc_id, addr_id in id_adresu_dict.items():
            adresy.append({
                "lokalizacja": loc_names.get(loc_id, loc_id),
                "adres": adres_lookup.get(addr_id, addr_id),
            })

    return {
        "type": "summary",
        "klient": klient_nazwa,
        "osoba": osoba_nazwa,
        "produkt": produkt_nazwa,
        "konfiguracja": konfiguracja,
        "adresy": adresy,
        "ilosc_sztuk": state.get("ilosc_sztuk"),
        "data_rozpoczecia": state.get("data_rozpoczecia"),
        "czas_trwania": state.get("czas_trwania"),
    }


def _build_message(state: dict) -> dict:
    """Buduje strukturalne dane (dict) opisujące co powiedzieć userowi."""
    etap = state.get("etap", "zbieranie")
    intencja = state.get("intencja")

    if etap == "koniec":
        return {"type": "koniec", "message": _build_koniec_message(state)}

    if is_complete(state):
        return _build_summary_data(state)

    if intencja == "unclear":
        return {
            "type": "unclear",
            "poprzednie_pytanie": state.get("ostatnie_pytanie") or "...",
        }

    available = get_available_nodes(state)
    if not available:
        return {"type": "error"}

    node_name = available[0]
    failed = state.get("last_failed_match")
    failed_val = None
    if failed and failed.get("node") == node_name:
        val = (failed.get("user_input") or "").strip()
        failed_val = val if val else ""

    if node_name == "node_klient":
        opcje = [
            {"id": k["id"], "nazwa": k["nazwa"], "nip": k.get("nip", ""), "regon": k.get("regon", "")}
            for k in (state.get("lista_klientow") or [])
        ]
        return {
            "type": "list_select",
            "field": "node_klient",
            "label": "klient",
            "opcje": opcje,
            "failed": failed_val,
        }

    if node_name == "node_produkt":
        opcje = [{"id": p["id"], "nazwa": p["nazwa"]} for p in (state.get("lista_produktow") or [])]
        return {
            "type": "list_select",
            "field": "node_produkt",
            "label": "produkt",
            "opcje": opcje,
            "failed": failed_val,
        }

    if node_name == "node_osoba":
        osoby = (state.get("dane_klienta") or {}).get("osoby_kontaktowe", [])
        opcje = [{"id": o["id"], "nazwa": o["nazwa"]} for o in osoby]
        return {
            "type": "list_select",
            "field": "node_osoba",
            "label": "osoba kontaktowa",
            "opcje": opcje,
            "failed": failed_val,
        }

    if node_name == "node_konfiguracja":
        all_grupy = (state.get("dane_produktu") or {}).get("grupy_konfiguracji", [])
        existing = state.get("id_konfiguracji") or {}
        is_loc_only = lambda grp: bool(grp["konfiguracje"]) and all("LOC" in c["id"] for c in grp["konfiguracje"])
        missing_grupy = [
            grp for grp in all_grupy
            if grp["id"] not in existing and not is_loc_only(grp)
        ]
        juz_wybrane = []
        for grp in all_grupy:
            chosen_id = existing.get(grp["id"])
            if chosen_id and "LOC" not in chosen_id:
                opcja = next((c for c in grp["konfiguracje"] if c["id"] == chosen_id), None)
                juz_wybrane.append({"grupa": grp["nazwa"], "opcja": opcja["nazwa"] if opcja else chosen_id})
        return {
            "type": "config_select",
            "juz_wybrane": juz_wybrane,
            "brakujace_grupy": missing_grupy,
            "failed": failed_val,
        }

    if node_name == "node_adres":
        klient_data = state.get("dane_klienta") or {}
        adresy = klient_data.get("adresy", [])
        all_grupy = (state.get("dane_produktu") or {}).get("grupy_konfiguracji", [])
        conf = state.get("id_konfiguracji") or {}
        existing_addr = state.get("id_adresu") or {}
        loc_names: dict[str, str] = {}
        for grp in all_grupy:
            for c in grp["konfiguracje"]:
                if "LOC" in c["id"]:
                    loc_names[c["id"]] = f"{grp['nazwa']}: {c['nazwa']}"
        loc_conf_ids = [v for v in conf.values() if "LOC" in v]
        missing_loc = [lid for lid in loc_conf_ids if lid not in existing_addr]
        used_addr_ids = set(existing_addr.values())
        lokalizacje = []
        for loc_id in missing_loc:
            lokalizacje.append({
                "loc_id": loc_id,
                "nazwa": loc_names.get(loc_id, loc_id),
                "adresy": [{**a, "zajety": a["id"] in used_addr_ids} for a in adresy],
            })
        return {
            "type": "address_select",
            "lokalizacje": lokalizacje,
            "failed": failed_val,
        }

    if NODE_INPUT_TYPE.get(node_name) == "direct_input":
        direct_nodes = [n for n in available if NODE_INPUT_TYPE.get(n) == "direct_input"]
        pytania = []
        for n in direct_nodes:
            f = state.get("last_failed_match")
            node_failed = None
            if f and f.get("node") == n:
                val = (f.get("user_input") or "").strip()
                node_failed = val if val else ""
            pytania.append({"node": n, "question": NODE_CONFIG[n]["question"], "failed": node_failed})
        return {"type": "direct_input", "pytania": pytania}

    return {"type": "error"}


def _md_table(headers: list[str], rows: list[list]) -> str:
    sep = "|" + "|".join(":---" for _ in headers) + "|"
    header_row = "|" + "|".join(headers) + "|"
    data_rows = ["|" + "|".join(str(c) for c in row) + "|" for row in rows]
    return "\n".join([header_row, sep] + data_rows)


def _format_structured(data: dict) -> str:
    """Deterministyczny formatter: konwertuje structured dict → markdown PL."""
    t = data.get("type")

    if t == "koniec":
        return data.get("message", "")

    if t == "summary":
        lines = ["## Podsumowanie oferty", ""]
        lines.append(f"**Klient:** {data['klient']}")
        lines.append(f"**Osoba kontaktowa:** {data['osoba']}")
        lines.append(f"**Produkt:** {data['produkt']}")
        if data.get("konfiguracja"):
            lines.append("")
            lines.append("**Konfiguracja:**")
            for c in data["konfiguracja"]:
                lines.append(f"- {c['grupa']}: {c['opcja']}")
        if data.get("adresy"):
            lines.append("")
            lines.append("**Adresy instalacji:**")
            for a in data["adresy"]:
                lines.append(f"- {a['lokalizacja']} → {a['adres']}")
        lines.append("")
        if data.get("ilosc_sztuk") is not None:
            lines.append(f"**Ilość sztuk:** {data['ilosc_sztuk']}")
        if data.get("data_rozpoczecia") is not None:
            lines.append(f"**Data rozpoczęcia:** {data['data_rozpoczecia']}")
        if data.get("czas_trwania") is not None:
            lines.append(f"**Czas trwania:** {data['czas_trwania']} mies.")
        lines.append("")
        lines.append("---")
        lines.append("Czy zatwierdzić ofertę? (tak / nie / zmień coś)")
        return "\n".join(lines)

    if t == "unclear":
        prev = data.get("poprzednie_pytanie", "...")
        return (
            f"Nie zrozumiałem Twojej odpowiedzi.\n\n"
            f"Poprzednie pytanie: {prev}\n\n"
            f"Proszę odpowiedz wybierając jedną z podanych opcji."
        )

    if t == "list_select":
        failed_note = ""
        if data.get("failed") is not None:
            failed_note = (
                f' (nie mogłem znaleźć "{data["failed"]}")'
                if data["failed"]
                else " (nie mogłem znaleźć lub potwierdzić informacji)"
            )
        question_map = {
            "node_klient": "Dla którego klienta przygotować ofertę",
            "node_produkt": "Który produkt Cię interesuje",
            "node_osoba": "Kto jest osobą kontaktową",
        }
        question = question_map.get(data.get("field", ""), f"Wybierz {data.get('label', 'opcję')}")
        opcje = data.get("opcje", [])
        field = data.get("field", "")
        if field == "node_klient":
            table = _md_table(
                ["ID", "Nazwa", "NIP", "REGON"],
                [[o["id"], o["nazwa"], o.get("nip", ""), o.get("regon", "")] for o in opcje],
            )
        else:
            table = _md_table(["ID", "Nazwa"], [[o["id"], o["nazwa"]] for o in opcje])
        return f"{question}?{failed_note}\n\n{table}"

    if t == "config_select":
        failed_note = ""
        if data.get("failed") is not None:
            failed_note = (
                f' (nie mogłem znaleźć "{data["failed"]}")'
                if data["failed"]
                else " (nie mogłem znaleźć lub potwierdzić informacji)"
            )
        lines = []
        if data.get("juz_wybrane"):
            already = [f"- {c['grupa']}: {c['opcja']}" for c in data["juz_wybrane"]]
            lines.append("**Już wybrane:**\n" + "\n".join(already) + "\n")
        lines.append(f"Wybierz konfigurację:{failed_note}\n")
        rows = [
            [grp["nazwa"], "<br>".join(f"{c['id']}: {c['nazwa']}" for c in grp["konfiguracje"])]
            for grp in data.get("brakujace_grupy", [])
        ]
        lines.append(_md_table(["Grupa", "Konfiguracje"], rows))
        return "\n".join(lines)

    if t == "address_select":
        failed_note = ""
        if data.get("failed") is not None:
            failed_note = (
                f' (nie mogłem znaleźć "{data["failed"]}")'
                if data["failed"]
                else " (nie mogłem znaleźć lub potwierdzić informacji)"
            )
        lines = [f"Konfiguracje wymagające adresu instalacji:{failed_note}\n"]
        for lok in data.get("lokalizacje", []):
            lines.append(f"**{lok['nazwa']}**")
            lines.append("")  # pusta linia wymagana przez markdown przed tabelą
            rows = [
                [a["id"], a["adres"] + (" *(już zajęty)*" if a.get("zajety") else "")]
                for a in lok["adresy"]
            ]
            lines.append(_md_table(["ID", "Adres"], rows))
            lines.append("")
        return "\n".join(lines).strip()

    if t == "direct_input":
        lines = []
        for p in data.get("pytania", []):
            note = ""
            if p.get("failed") is not None:
                val = p["failed"]
                note = f' (nie mogłem przetworzyć "{val}")' if val else " (nie mogłem przetworzyć)"
            lines.append(f"{p['question']}{note}")
        return "\n".join(lines)

    return "Podaj brakujące informacje."


def _build_oferta_summary(state: dict) -> str:
    """Buduje kompaktowe podsumowanie oferty do przekazania do parent grafu."""
    from datetime import date as _date
    lines = []

    numer = state.get("numer_oferty") or "—"
    lines.append(f"[OFERTA {numer} | wygenerowana {_date.today().isoformat()}]")
    lines.append("")

    klienci = state.get("lista_klientow") or []
    kid = state.get("id_klienta")
    klient = next((k for k in klienci if k["id"] == kid), {})
    nip_str = f" (NIP: {klient['nip']})" if klient.get("nip") else ""
    lines.append(f"Klient: {klient.get('nazwa', kid)}{nip_str}")

    klient_data = state.get("dane_klienta") or {}
    osoby = klient_data.get("osoby_kontaktowe", [])
    osoba = next((o for o in osoby if o["id"] == state.get("id_osoby")), None)
    lines.append(f"Osoba kontaktowa: {osoba['nazwa'] if osoba else state.get('id_osoby', '—')}")

    produkty = state.get("lista_produktow") or []
    pid = state.get("id_produktu")
    produkt = next((p for p in produkty if p["id"] == pid), {})
    lines.append(f"Produkt: {produkt.get('nazwa', pid)}")

    grupy = (state.get("dane_produktu") or {}).get("grupy_konfiguracji", [])
    conf = state.get("id_konfiguracji") or {}
    konf_parts = []
    for grp in grupy:
        wybrany_id = conf.get(grp["id"])
        if wybrany_id:
            opcja = next((c for c in grp["konfiguracje"] if c["id"] == wybrany_id), None)
            konf_parts.append(f"{grp['nazwa']}: {opcja['nazwa'] if opcja else wybrany_id}")
    if konf_parts:
        lines.append(f"Konfiguracja: {' | '.join(konf_parts)}")

    id_adresu_dict = state.get("id_adresu") or {}
    if id_adresu_dict:
        loc_names: dict[str, str] = {}
        for grp in grupy:
            for c in grp.get("konfiguracje", []):
                if "LOC" in c["id"]:
                    loc_names[c["id"]] = grp["nazwa"]
        adres_lookup = {a["id"]: a["adres"] for a in klient_data.get("adresy", [])}
        for loc_id, addr_id in id_adresu_dict.items():
            lines.append(f"Adres ({loc_names.get(loc_id, loc_id)}): {adres_lookup.get(addr_id, addr_id)}")

    lines.append(f"Ilość sztuk: {state.get('ilosc_sztuk')}")
    lines.append(f"Data rozpoczęcia: {state.get('data_rozpoczecia')}")
    lines.append(f"Czas trwania: {state.get('czas_trwania')} mies.")

    historia = state.get("historia_zmian") or []
    if historia:
        lines.append("")
        lines.append("Zmiany podczas tworzenia:")
        for h in historia:
            lines.append(f"  - {h}")

    return "\n".join(lines)


def node_zapytanie(state: OfertaState, config: RunnableConfig) -> dict:
    """Jedyny punkt kontaktu z userem. Buduje wiadomość, potem interrupt()."""
    pytanie = _format_structured(_build_message(state))

    available = get_available_nodes(state)
    first_type = NODE_INPUT_TYPE.get(available[0]) if available else None
    active_turn = first_type if first_type in ("direct_input", "address_input") else None

    if state.get("etap") == "koniec":
        # Nie przerywamy — kończymy graph; budujemy summary dla parent grafu
        return {
            "messages": [{"role": "assistant", "content": pytanie}],
            "ostatnie_pytanie": pytanie,
            "match_rounds": 0,
            "tried_nodes": [],
            "active_turn": None,
            "last_failed_match": None,
            "oferta_summary": _build_oferta_summary(state),
        }

    odpowiedz = interrupt(pytanie)

    return {
        "messages": [
            {"role": "assistant", "content": pytanie},
            {"role": "user", "content": odpowiedz},
        ],
        "ostatnie_pytanie": pytanie,
        "ostatnia_odpowiedz": odpowiedz,
        "match_rounds": 0,
        "tried_nodes": [],
        "active_turn": active_turn,
        "last_failed_match": None,
    }


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

def _route_entry(state: OfertaState) -> str:
    if state.get("lista_klientow") is None or state.get("lista_produktow") is None:
        return "fetch_lists"
    if state.get("ostatnie_pytanie") is None:
        return "intent_check"   # first user message
    return "classifier"         # subsequent turns — skip intent_start



def _route_after_orchestrator(state: OfertaState) -> str:
    etap = state.get("etap")
    intencja = state.get("intencja")
    if etap == "koniec":
        return "zapytanie"       # exit → pożegnanie → END
    if etap == "podsumowanie":
        return "generuj"         # accept → generuj ofertę → END
    if intencja == "unclear":
        return "zapytanie"       # niejasne → dopytaj
    return "matching"            # answer | update → matchuj co możesz


def _route_after_zapytanie(state: OfertaState) -> str:
    if state.get("etap") == "koniec":
        return END
    return "classifier"


# ---------------------------------------------------------------------------
# Budowa grafu
# ---------------------------------------------------------------------------

def build_graph(checkpointer=None):
    g = StateGraph(OfertaState)

    # Nodes
    g.add_node("node_fetch_lists",    node_fetch_lists)
    g.add_node("node_intent_start",   node_intent_start)
    g.add_node("node_classifier",     node_classifier)
    g.add_node("node_orchestrator",   node_orchestrator)
    g.add_node("node_match_router",   node_match_router)
    for _name, _fn in _MATCHER_FUNCS.items():
        g.add_node(_name, _make_matcher_node(_name, _fn))
    g.add_node("node_zapytanie",      node_zapytanie)
    g.add_node("node_generuj_oferte", node_generuj_oferte)

    # START → route_entry
    g.add_conditional_edges(START, _route_entry, {
        "fetch_lists":  "node_fetch_lists",
        "intent_check": "node_intent_start",
        "classifier":   "node_classifier",
    })

    # fetch_lists → intent_start
    g.add_edge("node_fetch_lists", "node_intent_start")

    # intent_start → matching (cold start — matchuj co możesz z pierwszej wiadomości)
    g.add_edge("node_intent_start", "node_match_router")

    # classifier → orchestrator
    g.add_edge("node_classifier", "node_orchestrator")

    # orchestrator → zapytanie | generuj | matching
    g.add_conditional_edges("node_orchestrator", _route_after_orchestrator, {
        "zapytanie": "node_zapytanie",
        "generuj":   "node_generuj_oferte",
        "matching":  "node_match_router",
    })

    # match_router → pierwszy dostępny node lub zapytanie
    g.add_conditional_edges("node_match_router", _route_match_router, {
        "node_klient":           "node_klient",
        "node_produkt":          "node_produkt",
        "node_osoba":            "node_osoba",
        "node_konfiguracja":     "node_konfiguracja",
        "node_adres":            "node_adres",
        "node_ilosc":            "node_ilosc",
        "node_data_rozpoczecia": "node_data_rozpoczecia",
        "node_czas_trwania":     "node_czas_trwania",
        "zapytanie":             "node_zapytanie",
    })

    # Każdy matcher wraca do match_router
    for matcher in (
        "node_klient", "node_produkt", "node_osoba", "node_konfiguracja", "node_adres",
        "node_ilosc", "node_data_rozpoczecia", "node_czas_trwania",
    ):
        g.add_edge(matcher, "node_match_router")

    # generuj → zapytanie (numer oferty) → END
    g.add_edge("node_generuj_oferte", "node_zapytanie")

    # zapytanie → END (koniec) lub classifier
    g.add_conditional_edges("node_zapytanie", _route_after_zapytanie, {
        END:          END,
        "classifier": "node_classifier",
    })

    return g.compile(checkpointer=checkpointer)


# ---------------------------------------------------------------------------
# Domyślna instancja z MemorySaver (dev)
# ---------------------------------------------------------------------------

_checkpointer = MemorySaver()
graph = build_graph(checkpointer=_checkpointer)


def run_turn(user_input: str, thread_id: str) -> str:
    """Obsługuje jedną turę rozmowy.

    Pierwsze wywołanie: startuje graph z INITIAL_STATE + wiadomością usera.
    Kolejne: wznawia z odpowiedzią usera przez Command(resume=...).
    Zwraca pytanie asystenta (wartość interrupt() lub ostatnią wiadomość przy END).
    """
    from langgraph.types import Command

    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_session_id": thread_id},
    }

    snapshot = graph.get_state(config)
    is_first_turn = not snapshot.values  # brak stanu = pierwsza tura

    if is_first_turn:
        # Wstrzyknij wiadomość usera do stanu startowego
        initial = {
            **INITIAL_STATE,
            "ostatnia_odpowiedz": user_input,
            "messages": [{"role": "user", "content": user_input}],
        }
        for _ in graph.stream(initial, config=config, stream_mode="values"):
            pass
    else:
        for _ in graph.stream(Command(resume=user_input), config=config, stream_mode="values"):
            pass

    # Wyciągnij interrupt value (pytanie które node_zapytanie podało interrupt())
    snapshot = graph.get_state(config)
    for task in snapshot.tasks:
        for intr in getattr(task, "interrupts", ()):
            return intr.value  # to jest pytanie przekazane do interrupt()

    # Brak interrupt → graph doszedł do END (etap==koniec)
    messages = snapshot.values.get("messages") or []
    return next(
        (m["content"] for m in reversed(messages) if m.get("role") == "assistant"),
        "...",
    )
