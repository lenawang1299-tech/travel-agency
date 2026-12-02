import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from feiwise_agents.data import FlightData
from feiwise_agents.schemas import DealReport, Pick, grounding_errors


def _data():
    d = FlightData(live=False)
    opts = d.search("LAX", "MAD", "2027-02-10")
    d.seller_prices(opts[0].option_id)
    return d, opts


def test_samples_parse():
    d, opts = _data()
    assert len(opts) >= 8 and opts[0].price_usd == 354
    assert len(d.sellers["F1"]) >= 8
    assert d.links["F1"].startswith("https://www.google.com/travel/flights")


def test_good_report_passes():
    d, _ = _data()
    r = DealReport(verdict="great_deal", picks=[Pick(option_id="F1", seller="Aer Lingus", price_usd=354, why="Cheapest")],
                   whatsapp_text="LAX to Madrid 10 Feb: $354 on Aer Lingus.")
    assert grounding_errors(r, d.options, d.sellers) == []


def test_made_up_price_or_seller_fails():
    d, _ = _data()
    r = DealReport(verdict="great_deal", picks=[Pick(option_id="F1", seller="Aer Lingus", price_usd=299, why="x"),
                                                Pick(option_id="F1", seller="Expedia", price_usd=354, why="x"),
                                                Pick(option_id="F99", seller="Iberia", price_usd=356, why="x")],
                   whatsapp_text="x")
    assert len(grounding_errors(r, d.options, d.sellers)) == 3


def test_report_schema_rejects_bad_json():
    import pydantic, pytest
    with pytest.raises(pydantic.ValidationError):
        DealReport.model_validate_json(json.dumps({"verdict": "fair", "picks": [{"option_id": "F1"}]}))


def test_same_seller_several_fares():
    """One seller can list several fares (Basic, Main, ...) for the same flights.
    Any of them passes; a price that matches none still fails."""
    from feiwise_agents.schemas import FlightOption, SellerOffer
    opt = FlightOption(option_id="C1", price_usd=856, carriers=["Delta"], flight_numbers=["DL 1"], stops=2,
                       duration_min=900, departs="2026-12-23 19:10", arrives="2026-12-25 15:45")
    offers = [SellerOffer(seller="Delta", price_usd=x, airline_direct=True) for x in (856, 1096, 1201, 1416, 2495)]
    ok = DealReport(verdict="fair", picks=[Pick(option_id="C1", seller="Delta", price_usd=856, why="Cheapest"),
                                           Pick(option_id="C1", seller="Delta", price_usd=1096, why="Main")],
                    whatsapp_text="x")
    assert grounding_errors(ok, {"C1": opt}, {"C1": offers}) == []
    bad = DealReport(verdict="fair", picks=[Pick(option_id="C1", seller="Delta", price_usd=900, why="x")], whatsapp_text="x")
    errs = grounding_errors(bad, {"C1": opt}, {"C1": offers})
    assert len(errs) == 1 and "not one of 856, 1096" in errs[0]
