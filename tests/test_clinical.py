"""Clinical alerts: allergy clashes, interactions (curated list + optional DDInter), vitals, labs."""
import pytest

from mediscan.clinical import alerts, ddinter


@pytest.fixture(autouse=True)
def no_ddinter(monkeypatch, tmp_path):
    """Run every test without the downloaded DDInter tables unless the test provides its own."""
    monkeypatch.setenv("MEDISCAN_DDINTER_DIR", str(tmp_path / "none"))
    ddinter._load.cache_clear()
    yield
    ddinter._load.cache_clear()


def med(brand: str, **extra) -> dict:
    return {"name": brand, "brand": brand, **extra}


def test_penicillin_allergy_flags_augmentin():
    out = alerts.allergy_alerts([{"substance": "Penicillin"}], [med("Augmentin 625 Duo"), med("Pan 40")])
    assert len(out) == 1
    assert out[0].severity == "critical" and "Augmentin" in out[0].title


def test_no_allergy_alert_for_unrelated_drug():
    assert alerts.allergy_alerts([{"substance": "Penicillin"}], [med("Pan 40"), med("Clopilet 75")]) == []


def test_curated_interaction_found_once():
    out = alerts.interaction_alerts([med("Clopilet 75"), med("Omez 20"), med("Pan 40")])
    assert [a.severity for a in out] == ["major"]
    assert "pantoprazole" in out[0].detail.lower()  # curated entries carry an explanation


def test_ddinter_adds_pairs_the_curated_list_lacks(monkeypatch, tmp_path):
    folder = tmp_path / "ddinter"
    folder.mkdir()
    (folder / "code_X.csv").write_text(
        "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n"
        "DD1,Metformin,DD2,Furosemide,Moderate\n"          # also curated (as minor): curated wins
        "DD3,Atorvastatin,DD4,Pantoprazole,Major\n"
        "DD5,Acetaminophen,DD6,Warfarin,Moderate\n"        # Indian name "paracetamol" maps to this
        "DD7,Montelukast,DD8,Pantoprazole,Unknown\n",      # unknown level: ignored
        encoding="utf-8")
    monkeypatch.setenv("MEDISCAN_DDINTER_DIR", str(folder))
    ddinter._load.cache_clear()

    found = {a.title: a.severity for a in alerts.interaction_alerts([
        {"name": "Glycomet 500", "generic": "metformin"}, {"name": "Lasix 40", "generic": "furosemide"},
        {"name": "Atorva 10", "generic": "atorvastatin"}, {"name": "Pan 40", "generic": "pantoprazole"},
        {"name": "Dolo 650", "generic": "paracetamol"}, {"name": "Warf 5", "generic": "warfarin"},
        {"name": "Montair 10", "generic": "montelukast"}])}
    assert found == {"Glycomet 500 + Lasix 40": "minor", "Atorva 10 + Pan 40": "major", "Dolo 650 + Warf 5": "moderate"}


def test_without_ddinter_files_only_curated_pairs_fire():
    out = alerts.interaction_alerts([{"name": "A", "generic": "atorvastatin"}, {"name": "B", "generic": "pantoprazole"}])
    assert out == []


@pytest.mark.parametrize("vital, severity", [
    ({"name": "bp", "value": "190/120"}, "critical"),
    ({"name": "bp", "value": "150/95"}, "moderate"),
    ({"name": "spo2", "value": "88%"}, "critical"),
    ({"name": "temp", "value": "102 F"}, "moderate"),  # Fahrenheit converted: 38.9 C
])
def test_vital_alerts(vital, severity):
    out = alerts.vital_alerts([vital])
    assert [a.severity for a in out] == [severity]


def test_normal_vitals_raise_nothing():
    assert alerts.vital_alerts([{"name": "bp", "value": "120/80"}, {"name": "pulse", "value": "76"}]) == []


def test_lab_critical_and_rising_trend():
    labs = [{"test": "Serum Creatinine", "value_num": v, "unit": "mg/dL", "flag": "H", "collected_on": d}
            for v, d in ((1.4, "2026-01-01"), (1.8, "2026-03-01"), (2.4, "2026-05-01"))]
    kinds = {(a.kind, a.severity) for a in alerts.lab_alerts(labs)}
    assert kinds == {("lab", "critical"), ("trend", "major")}


def test_run_all_sorts_by_severity():
    out = alerts.run_all({"dob": None, "phone": "1"}, [med("Augmentin 625 Duo")], [{"substance": "Penicillin"}],
                         [], [{"name": "bp", "value": "150/95"}], [], allergy_recorded=True)
    assert [a["severity"] for a in out] == ["critical", "moderate", "info"]
