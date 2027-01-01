import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

from snowtally import fetcher


class ResultParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.result = None

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.result = dict(attrs).get("data-test-result")


@pytest.fixture(scope="module")
def browser():
    executable = (
        shutil.which("chrome-headless-shell")
        or shutil.which("chromium")
        or shutil.which("google-chrome")
    )
    if not executable:
        cached = sorted(
            (Path.home() / ".cache/ms-playwright").glob(
                "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"
            )
        )
        executable = str(cached[-1]) if cached else None
    if not executable:
        pytest.skip("Chrome or Chromium is required for page rendering tests")
    return executable


def render_result(browser, tmp_path, daily, script):
    page = fetcher.render(2026, daily, [])
    page = page.replace(
        '"normals": [1, 30, 113, 137, 116, 74, 6]',
        '"normals": [400, 0, 0, 0, 0, 0, 0]',
    )
    page = page.replace("</body>", f"<script>{script}</script></body>")
    path = tmp_path / "page.html"
    path.write_text(page, encoding="utf-8")
    result = subprocess.run(
        [
            browser, "--headless", "--no-sandbox", "--disable-gpu",
            "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
            f"--user-data-dir={tmp_path / 'profile'}", "--virtual-time-budget=3000",
            "--dump-dom", path.as_uri(),
        ],
        capture_output=True, text=True, check=True, timeout=30,
    )
    parser = ResultParser()
    parser.feed(result.stdout)
    assert parser.result is not None, result.stderr
    return json.loads(parser.result)


def test_consumption_chart_tracks_selected_day_and_overflow(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [0, 200, 200, 1, 99, 1, 11],
        """
        const snapshots = [];
        for (let i = 0; i < DAILY.length; i++) {
          slider.value = i;
          slider.dispatchEvent(new Event('input'));
          snapshots.push({
            label: $('consumptionValue').textContent,
            alt: $('consumptionChart').getAttribute('aria-label'),
            max: $('consumptionMax').textContent,
            base: +$('consumptionBase').getAttribute('width'),
            excess: +$('consumptionExcess').getAttribute('width'),
            line: +$('consumptionLine').getAttribute('x1'),
          });
        }
        document.body.dataset.testResult = JSON.stringify(snapshots);
        """,
    )

    assert [s["label"] for s in result] == [
        "2026/10/01 まで 0%", "2026/10/02 まで 50%", "2026/10/03 まで 100%",
        "2026/10/04 まで 100%", "2026/10/05 まで 125% (+25%)",
        "2026/10/06 まで 125% (+25%)", "2026/10/07 まで 128% (+28%)",
    ]
    assert [s["max"] for s in result] == [
        "125%", "125%", "125%", "125%", "125%", "150%", "150%",
    ]
    assert result[0]["base"] == 0
    assert result[2]["base"] == pytest.approx(998 * 100 / 125)
    assert result[2]["excess"] == 0
    assert result[3]["excess"] == pytest.approx(998 * 0.25 / 125)
    assert result[4]["excess"] == pytest.approx(998 * 25 / 125)
    assert result[6]["excess"] == pytest.approx(998 * 28 / 150)
    assert result[6]["line"] == pytest.approx(1 + 998 * 100 / 150)
    assert "2026/10/07 までの累計降雪量は 512 cm" in result[6]["alt"]
    assert "平年のひと冬の合計は 400 cm、消化率は 128% (+28%)" in result[6]["alt"]


def test_consumption_chart_is_hidden_without_observations(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [],
        "document.body.dataset.testResult = JSON.stringify({hidden: $('consumption').hidden});",
    )
    assert result == {"hidden": True}
