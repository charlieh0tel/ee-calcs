import re

import pytest

from ee_calcs import can_timing


def test_80mhz(capsys: pytest.CaptureFixture[str]) -> None:
    assert can_timing.main(["--clock_rate", "80e6"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (
        "NBR: 1_000_000 bit/s, NSP: 50.00%, NBRP: 4, NTSEG1: 9, NTSEG2: 10,"
        " NSJW: 10, DBR: 2_000_000 bit/s, DSP: 50.00%, DBRP: 4, DTSEG1: 4,"
        " DTSEG2: 5, DSJW: 5, CLK: 80MHz"
    )
    points = []
    for line in lines:
        match = re.search(r"NSP: ([\d.]+)%", line)
        assert match
        points.append(float(match[1]))
    assert points == sorted(points)
    assert all(50.0 <= point < 100.0 for point in points)


def test_impossible_rate_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    # 1 MHz cannot make 1 Mbit/s with any sample point.
    assert can_timing.main(["--clock_rate", "1e6"]) == 0
    assert capsys.readouterr().out == ""
