"""Testy walidacji wartości dla node_ilosc, node_data_rozpoczecia, node_czas_trwania."""

from unittest.mock import patch
from datetime import date, timedelta

import pytest

from nodes import node_ilosc, node_data_rozpoczecia, node_czas_trwania


EMPTY_STATE = {
    "ostatnie_pytanie": None,
    "ostatnia_odpowiedz": None,
}

MOCK_CONFIG = {}


def _mock_llm(json_text):
    return patch("nodes._call_llm", return_value=json_text)


# ---------------------------------------------------------------------------
# node_ilosc
# ---------------------------------------------------------------------------

class TestNodeIlosc:
    def test_valid_positive_int(self):
        with _mock_llm('{"value": 5}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] == 5

    def test_zero_rejected(self):
        with _mock_llm('{"value": 0}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] is None

    def test_negative_rejected(self):
        with _mock_llm('{"value": -3}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] is None

    def test_float_rejected(self):
        with _mock_llm('{"value": 2.5}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] is None

    def test_string_rejected(self):
        with _mock_llm('{"value": "dziesiec"}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] is None

    def test_null_value(self):
        with _mock_llm('{"value": null}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] is None

    def test_attempted_propagated_on_null(self):
        with _mock_llm('{"value": null, "attempted": "okolo dziesiec"}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] is None
        assert result.get("_attempted") == "okolo dziesiec"

    def test_attempted_not_in_result_on_match(self):
        with _mock_llm('{"value": 10, "attempted": "10"}'):
            result = node_ilosc(EMPTY_STATE, MOCK_CONFIG)
        assert result["ilosc_sztuk"] == 10
        assert "_attempted" not in result


# ---------------------------------------------------------------------------
# node_data_rozpoczecia
# ---------------------------------------------------------------------------

class TestNodeDataRozpoczecia:
    def _future_date(self):
        return (date.today() + timedelta(days=30)).isoformat()

    def test_valid_future_date(self):
        future = self._future_date()
        with _mock_llm(f'{{"value": "{future}"}}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] == future

    def test_today_accepted(self):
        today = date.today().isoformat()
        with _mock_llm(f'{{"value": "{today}"}}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] == today

    def test_past_date_rejected(self):
        past = (date.today() - timedelta(days=1)).isoformat()
        with _mock_llm(f'{{"value": "{past}"}}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] is None

    def test_invalid_format_rejected(self):
        with _mock_llm('{"value": "jutro"}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] is None

    def test_null_value(self):
        with _mock_llm('{"value": null}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] is None

    def test_attempted_propagated_on_null(self):
        with _mock_llm('{"value": null, "attempted": "przyszly miesiac"}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] is None
        assert result.get("_attempted") == "przyszly miesiac"

    def test_attempted_not_in_result_on_match(self):
        future = self._future_date()
        with _mock_llm(f'{{"value": "{future}", "attempted": "{future}"}}'):
            result = node_data_rozpoczecia(EMPTY_STATE, MOCK_CONFIG)
        assert result["data_rozpoczecia"] == future
        assert "_attempted" not in result


# ---------------------------------------------------------------------------
# node_czas_trwania
# ---------------------------------------------------------------------------

class TestNodeCzasTrwania:
    def test_valid_positive_int(self):
        with _mock_llm('{"value": 12}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] == 12

    def test_zero_rejected(self):
        with _mock_llm('{"value": 0}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] is None

    def test_negative_rejected(self):
        with _mock_llm('{"value": -12}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] is None

    def test_float_rejected(self):
        with _mock_llm('{"value": 12.5}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] is None

    def test_null_value(self):
        with _mock_llm('{"value": null}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] is None

    def test_attempted_propagated_on_null(self):
        with _mock_llm('{"value": null, "attempted": "rok albo dwa"}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] is None
        assert result.get("_attempted") == "rok albo dwa"

    def test_attempted_not_in_result_on_match(self):
        with _mock_llm('{"value": 24, "attempted": "24"}'):
            result = node_czas_trwania(EMPTY_STATE, MOCK_CONFIG)
        assert result["czas_trwania"] == 24
        assert "_attempted" not in result
