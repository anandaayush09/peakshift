import xml.etree.ElementTree as ET

from smartmeters.svgplot import bar_chart, line_chart, nice_range, round_ticks


def parse(svg):
    return ET.fromstring(svg)


def test_line_chart_is_valid_xml_with_one_polyline_per_series_and_escapes_text():
    svg = line_chart(
        ["a", "b", "c"],
        {"High & Low": [1.0, 2.0, 3.0], "Other": [3.0, 2.0, 1.0]},
        "Title <1>",
        "x",
        "y",
    )

    root = parse(svg)
    ns = "{http://www.w3.org/2000/svg}"
    assert len(root.findall(f"{ns}polyline")) == 2
    assert "High &amp; Low" in svg and "Title &lt;1&gt;" in svg


def test_a_band_adds_a_polygon():
    svg = line_chart(["a", "b"], {"s": [1.0, 2.0]}, "t", "x", "y", bands={"s": ([0.5, 1.5], [1.5, 2.5])})

    assert len(parse(svg).findall("{http://www.w3.org/2000/svg}polygon")) == 1


def test_bar_chart_draws_one_bar_per_value_and_a_taller_value_gives_a_taller_bar():
    svg = bar_chart(["a", "b", "c"], [1.0, 4.0, 2.0], "t", "x", "y")

    bars = [r for r in parse(svg).iter("{http://www.w3.org/2000/svg}rect") if r.get("fill") == "#0072B2"]
    heights = [float(b.get("height")) for b in bars]
    assert len(bars) == 3
    assert heights[1] > heights[2] > heights[0]


def test_a_flat_range_still_has_width():
    low, high = nice_range(2.0, 2.0)

    assert low < 2.0 < high
    assert "nan" not in line_chart(["a", "b"], {"s": [2.0, 2.0]}, "t", "x", "y")


def test_ticks_are_round_numbers_inside_the_range():
    assert round_ticks(0.0, 10.0) == [0, 2, 4, 6, 8, 10]
    assert round_ticks(-0.04, 0.0267) == [-0.04, -0.02, 0.0, 0.02]
    assert all(0.9 <= t <= 1.1 for t in round_ticks(0.9, 1.1))
