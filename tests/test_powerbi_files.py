"""The Power BI project is stored as text, so what would break it quietly is checked without Power BI."""

import json
import re
from pathlib import Path

import pandas as pd

from smartmeters.compare import naive_comparison
from smartmeters.export import main

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "bi" / "smart_meters.SemanticModel" / "definition"
PAGES = ROOT / "bi" / "smart_meters.Report" / "definition" / "pages"
# Numbers that may be typed into a title or a text box: the years and the step of the savings chart.
# Any other figure has to come from the model, so that it follows the results.
TYPED = {"2012", "2013", "5"}


def model() -> dict[str, dict]:
    out = {}
    for path in (MODEL / "tables").glob("*.tmdl"):
        text = path.read_text(encoding="utf-8")
        names = {
            kind: {n.strip("'") for n in re.findall(rf"^\t{kind} ('[^']+'|\S+)", text, re.M)}
            for kind in ("column", "measure")
        }
        out[re.search(r"^table (\S+)", text, re.M)[1]] = {
            **names,
            "sources": set(re.findall(r"^\t\tsourceColumn: (\S+)", text, re.M)),
            "file": re.search(r'DataFolder & "\\([^"]+)"', text)[1],
        }
    return out


def visuals() -> list[dict]:
    paths = sorted(PAGES.glob("*/visuals/*/visual.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def walk(node):
    yield node
    for child in node.values() if isinstance(node, dict) else node if isinstance(node, list) else []:
        yield from walk(child)


def typed_text(visual: dict) -> list[str]:
    """Words a person typed: text boxes, titles and descriptions."""
    found = [
        run["value"] for node in walk(visual) if isinstance(node, dict) for run in node.get("textRuns", [])
    ]
    containers = visual["visual"].get("visualContainerObjects", {})
    for entry in [*containers.get("title", []), *containers.get("general", [])]:
        for name in ("text", "altText"):
            if name in entry["properties"]:
                found.append(entry["properties"][name]["expr"]["Literal"]["Value"])
    return found


def test_every_field_on_a_page_is_in_the_model():
    tables = model()
    used = [
        (kind.lower(), node[kind]["Expression"]["SourceRef"]["Entity"], node[kind]["Property"])
        for visual in visuals()
        for node in walk(visual)
        if isinstance(node, dict)
        for kind in ("Column", "Measure")
        if kind in node
    ]

    assert used
    missing = sorted({(k, t, n) for k, t, n in used if n not in tables.get(t, {}).get(k, ())})
    assert not missing


def test_the_page_list_matches_the_page_folders():
    order = json.loads((PAGES / "pages.json").read_text(encoding="utf-8"))["pageOrder"]

    assert sorted(order) == sorted(path.parent.name for path in PAGES.glob("*/page.json"))


def test_no_figure_is_typed_by_hand():
    typed = [text for visual in visuals() for text in typed_text(visual)]

    assert typed
    figures = {n for text in typed for n in re.findall(r"\d+(?:[.,]\d+)*", text)}
    assert figures <= TYPED


def test_no_visual_shows_the_automatic_extras():
    # Desktop adds a subtitle of field names to a chart ("by saving_step") and prints sort and filter buttons
    # into a table. Both reach the PDF unless switched off.
    switched_off = {
        "Chart": ("visualContainerObjects", "subTitle"),
        "tableEx": ("visualContainerObjects", "actionButtonSection"),
    }
    checked = set()
    for visual in (v["visual"] for v in visuals()):
        for kind, (group, name) in switched_off.items():
            if visual["visualType"].endswith(kind):
                show = visual[group][name][0]["properties"]["show"]
                assert show["expr"]["Literal"]["Value"] == "false", visual["visualType"]
                checked.add(kind)
    assert checked == set(switched_off)


def test_the_export_writes_every_column_the_model_reads(tmp_path):
    profile = pd.DataFrame(
        {
            "tariff_group": ["Std", "ToU"],
            "date": ["2013-01-05", "2013-01-05"],
            "half_hour": [1, 1],
            "band": ["Normal", "High"],
            "readings": [10, 4],
            "sum_kwh": [2.0, 1.0],
        }
    )
    profile.to_csv(tmp_path / "profile.csv", index=False)
    naive_comparison(profile).to_csv(tmp_path / "reference.csv", index=False)

    main(tmp_path / "profile.csv", tmp_path / "reference.csv", tmp_path / "out", ROOT / "results")

    for name, table in model().items():
        written = set(pd.read_csv(tmp_path / "out" / table["file"], nrows=0).columns)
        assert table["sources"] <= written, name
