import pytest

from app.errors import ValidationError
from app.services.validation import (
    validate_coordinates,
    validate_document_id,
    validate_export_format,
    validate_query,
    validate_unit,
)


class TestQuery:
    def test_trims_and_collapses_whitespace(self):
        assert validate_query("  New    York  ") == "New York"

    def test_accepts_real_city_shapes(self):
        for value in ("Tashkent", "St. Louis", "O'Fallon", "Frankfurt (Oder)", "São Paulo"):
            assert validate_query(value) == value

    @pytest.mark.parametrize("value", [None, "", "   ", 42, ["Tashkent"]])
    def test_rejects_missing_or_wrong_type(self, value):
        with pytest.raises(ValidationError):
            validate_query(value)

    def test_rejects_too_long(self):
        with pytest.raises(ValidationError) as excinfo:
            validate_query("a" * 81)
        assert excinfo.value.details["field"] == "q"

    def test_rejects_markup(self):
        with pytest.raises(ValidationError):
            validate_query("<script>alert(1)</script>")

    def test_rejects_newlines(self):
        with pytest.raises(ValidationError):
            validate_query("Tashkent\nDROP TABLE")


class TestCoordinates:
    def test_accepts_bounds(self):
        assert validate_coordinates(-90, 180) == (-90.0, 180.0)
        assert validate_coordinates("41.2646", "69.2163") == (41.2646, 69.2163)

    @pytest.mark.parametrize(
        "lat,lon",
        [(91, 0), (-91, 0), (0, 181), (0, -181)],
    )
    def test_rejects_out_of_range(self, lat, lon):
        with pytest.raises(ValidationError):
            validate_coordinates(lat, lon)

    @pytest.mark.parametrize("value", ["abc", "", None, "nan", "inf", float("nan")])
    def test_rejects_non_numeric(self, value):
        with pytest.raises(ValidationError):
            validate_coordinates(value, 0)

    def test_rounds_to_four_decimals(self):
        assert validate_coordinates(41.26461234, 69.21634567) == (41.2646, 69.2163)

    def test_reports_field(self):
        with pytest.raises(ValidationError) as excinfo:
            validate_coordinates(0, 999)
        assert excinfo.value.details["field"] == "lon"


class TestUnit:
    def test_default_and_valid(self):
        assert validate_unit(None) == "metric"
        assert validate_unit("") == "metric"
        assert validate_unit("IMPERIAL") == "imperial"

    def test_rejects_unknown(self):
        with pytest.raises(ValidationError) as excinfo:
            validate_unit("kelvin")
        assert "allowed" in excinfo.value.details


class TestExportFormat:
    def test_accepts_json_and_csv(self):
        assert validate_export_format("json") == "json"
        assert validate_export_format(" CSV ") == "csv"

    def test_rejects_other(self):
        with pytest.raises(ValidationError):
            validate_export_format("pdf")
        with pytest.raises(ValidationError):
            validate_export_format(None)


class TestDocumentId:
    def test_accepts_hex(self):
        assert validate_document_id("a1b2c3d4e5") == "a1b2c3d4e5"

    @pytest.mark.parametrize("value", ["short", "a" * 65, "has spaces", "", "../etc/passwd"])
    def test_rejects_bad_ids(self, value):
        with pytest.raises(ValidationError):
            validate_document_id(value)
