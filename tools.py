"""Mockowane toole agenta ofertowego B2B — czyste funkcje, zero zewnętrznych zależności."""

import random


# ---------------------------------------------------------------------------
# 1. Lista klientów
# ---------------------------------------------------------------------------

def pobierz_liste_klientow() -> list:
    return [
        {"id": "K001", "nazwa": "Firma Logistyczna Sp. z o.o.", "nip": "1234567890", "regon": "123456789"},
        {"id": "K002", "nazwa": "TechStart S.A.",               "nip": "0987654321", "regon": "987654321"},
        {"id": "K003", "nazwa": "BudoMax Sp. z o.o.",           "nip": "1122334455", "regon": "112233445"},
    ]


# ---------------------------------------------------------------------------
# 2. Lista produktów
# ---------------------------------------------------------------------------

def pobierz_liste_produktow() -> list:
    return [
        {"id": "P001", "nazwa": "Pakiet Biurowy Standard"},
        {"id": "P002", "nazwa": "Pakiet Biurowy Premium"},
        {"id": "P003", "nazwa": "Pakiet LOC_Mobilny"},
    ]


# ---------------------------------------------------------------------------
# 3. Dane klienta
# ---------------------------------------------------------------------------

_DANE_KLIENTOW = {
    "K001": {
        "id": "K001",
        "nazwa": "Firma Logistyczna Sp. z o.o.",
        "nip": "1234567890",
        "regon": "123456789",
        "adresy": [
            {"id": "A001", "adres": "ul. Krakowska 10, Kraków"},
            {"id": "A002", "adres": "ul. Logistyczna 5, Katowice"},
        ],
        "osoby_kontaktowe": [
    {"id": "O001", "nazwa": "Jan Kowalski"},
    {"id": "O002", "nazwa": "Anna Nowak"},
    {"id": "O003", "nazwa": "Piotr Wiśniewski"},
    {"id": "O004", "nazwa": "Maria Zielińska"},
    {"id": "O005", "nazwa": "Tomasz Kaczmarek"},
    {"id": "O006", "nazwa": "Katarzyna Lewandowska"},
    {"id": "O007", "nazwa": "Michał Szymański"},
    {"id": "O008", "nazwa": "Agnieszka Wójcik"},
    {"id": "O009", "nazwa": "Krzysztof Kamiński"},
    {"id": "O010", "nazwa": "Magdalena Kowalczyk"},
    {"id": "O011", "nazwa": "Robert Zając"},
    {"id": "O012", "nazwa": "Joanna Król"},
    {"id": "O013", "nazwa": "Andrzej Mazur"},
    {"id": "O014", "nazwa": "Dorota Krawczyk"},
    {"id": "O015", "nazwa": "Marcin Piotrowicz"},
    {"id": "O016", "nazwa": "Ewa Grabowska"},
    {"id": "O017", "nazwa": "Łukasz Pawlak"},
    {"id": "O018", "nazwa": "Monika Michalska"},
    {"id": "O019", "nazwa": "Paweł Nowakowski"},
    {"id": "O020", "nazwa": "Aleksandra Dąbrowska"},
],
    },
    "K002": {
        "id": "K002",
        "nazwa": "TechStart S.A.",
        "nip": "0987654321",
        "regon": "987654321",
        "adresy": [
            {"id": "A003", "adres": "ul. Marszałkowska 20, Warszawa"},
        ],
        "osoby_kontaktowe": [
            {"id": "O003", "nazwa": "Piotr Wiśniewski"},
            {"id": "O004", "nazwa": "Maria Zielińska"},
            {"id": "O005", "nazwa": "Tomasz Kaczmarek"},
        ],
    },
    "K003": {
        "id": "K003",
        "nazwa": "BudoMax Sp. z o.o.",
        "nip": "1122334455",
        "regon": "112233445",
        "adresy": [
            {"id": "A004", "adres": "ul. Portowa 8, Gdańsk"},
            {"id": "A005", "adres": "ul. Stoczniowa 12, Gdynia"},
        ],
        "osoby_kontaktowe": [
            {"id": "O006", "nazwa": "Katarzyna Lewandowska"},
        ],
    },
}


def pobierz_dane_klienta(id_klienta: str) -> dict:
    if id_klienta not in _DANE_KLIENTOW:
        raise ValueError(f"Nieznany klient: {id_klienta!r}")
    return _DANE_KLIENTOW[id_klienta]


# ---------------------------------------------------------------------------
# 4. Dane produktu
# ---------------------------------------------------------------------------

_DANE_PRODUKTOW = {
    "P001": {
        "id": "P001",
        "nazwa": "Pakiet Biurowy Standard",
        "grupy_konfiguracji": [
            {
                "id": "G001",
                "nazwa": "Liczba stanowisk",
                "konfiguracje": [
                    {"id": "CONF001", "nazwa": "5 stanowisk"},
                    {"id": "CONF002", "nazwa": "10 stanowisk"},
                    {"id": "CONF003", "nazwa": "25 stanowisk"},
                ],
            },
            {
                "id": "G006",
                "nazwa": "Predkosc polaczenia",
                "konfiguracje": [
                    {"id": "CONF012", "nazwa": "5 MBPS"},
                    {"id": "CONF013", "nazwa": "10 MBPS"},
                    {"id": "CONF014", "nazwa": "15 MBPS"},
                ],
            },
            {
                "id": "G007",
                "nazwa": "Lokalizacja",
                "konfiguracje": [
                    {"id": "LOC0001", "nazwa": "Adres Instalacji"}
                ],
            },
        ],
    },
    "P002": {
        "id": "P002",
        "nazwa": "Pakiet Biurowy Premium",
        "grupy_konfiguracji": [
            {
                "id": "G002",
                "nazwa": "Liczba stanowisk",
                "konfiguracje": [
                    {"id": "CONF004", "nazwa": "10 stanowisk"},
                    {"id": "CONF005", "nazwa": "50 stanowisk"},
                ],
            },
            {
                "id": "G003",
                "nazwa": "Wsparcie techniczne",
                "konfiguracje": [
                    {"id": "CONF006", "nazwa": "Basic 8/5"},
                    {"id": "CONF007", "nazwa": "Premium 24/7"},
                ],
            },
        ],
    },
    "P003": {
        "id": "P003",
        "nazwa": "Pakiet LOC_Mobilny",
        "grupy_konfiguracji": [
            {
                "id": "G004",
                "nazwa": "Pakiet danych",
                "konfiguracje": [
                    {"id": "LOC_CONF008", "nazwa": "10GB + router stacjonarny"},
                    {"id": "LOC_CONF009", "nazwa": "50GB + router stacjonarny"},
                ],
            },
            {
                "id": "G005",
                "nazwa": "Okres umowy",
                "konfiguracje": [
                    {"id": "CONF010", "nazwa": "12 miesięcy"},
                    {"id": "CONF011", "nazwa": "24 miesiące"},
                ],
            },
        ],
    },
}


def pobierz_dane_produktu(id_produktu: str) -> dict:
    if id_produktu not in _DANE_PRODUKTOW:
        raise ValueError(f"Nieznany produkt: {id_produktu!r}")
    return _DANE_PRODUKTOW[id_produktu]


# ---------------------------------------------------------------------------
# 5. Generowanie oferty
# ---------------------------------------------------------------------------

def generuj_oferte(dane: dict) -> str:
    """
    Oczekiwany format:
    {
        "id_klienta":      "K001",
        "id_osoby":        "O001",
        "id_produktu":     "P003",
        "id_konfiguracji": ["LOC_CONF008", "CONF011"],
        "id_adresow": [
            {"id_konfiguracji": "LOC_CONF008", "id_adresu": "A001"}
        ]
    }
    Konfiguracje z 'LOC' w id wymagają wpisu w id_adresow.
    Konfiguracje bez 'LOC' nie powinny mieć wpisu w id_adresow.
    """
    wymagane = ("id_klienta", "id_osoby", "id_produktu", "id_konfiguracji", "id_adresow",
                "ilosc_sztuk", "data_rozpoczecia", "czas_trwania")
    brakujace = [p for p in wymagane if p not in dane or dane[p] is None]
    if brakujace:
        raise ValueError(f"Brakujące pola: {', '.join(brakujace)}")

    id_konfiguracji: list = dane["id_konfiguracji"]
    if not id_konfiguracji:
        raise ValueError("id_konfiguracji nie może być pustą listą")

    id_adresow: list[dict] = dane["id_adresow"]
    adresowane = {wpis["id_konfiguracji"] for wpis in id_adresow}

    bledy = []
    for conf_id in id_konfiguracji:
        jest_loc = "LOC" in conf_id
        ma_adres = conf_id in adresowane
        if jest_loc and not ma_adres:
            bledy.append(f"Konfiguracja {conf_id!r} wymaga adresu, ale nie ma wpisu w id_adresow")
        if not jest_loc and ma_adres:
            bledy.append(f"Konfiguracja {conf_id!r} nie powinna mieć adresu, ale ma wpis w id_adresow")

    if bledy:
        raise ValueError("Błędy walidacji adresów:\n" + "\n".join(f"  - {b}" for b in bledy))

    numer = random.randint(0, 99999)
    return f"OFR-{numer:05d}"
