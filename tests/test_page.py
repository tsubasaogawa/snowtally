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


def render_result(
    browser,
    tmp_path,
    daily,
    script,
    events=None,
    window_size=None,
    head_script=None,
    virtual_time_budget=3000,
):
    page = fetcher.render(2026, daily, events or [])
    page = page.replace(
        '"normals": [1, 30, 113, 137, 116, 74, 6]',
        '"normals": [400, 0, 0, 0, 0, 0, 0]',
    )
    if head_script:
        page = page.replace("<head>", f"<head><script>{head_script}</script>", 1)
    page = page.replace("</body>", f"<script>{script}</script></body>")
    path = tmp_path / "page.html"
    path.write_text(page, encoding="utf-8")
    args = [
        browser, "--headless", "--no-sandbox", "--disable-gpu",
        "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
        f"--user-data-dir={tmp_path / 'profile'}",
        f"--virtual-time-budget={virtual_time_budget}",
    ]
    if window_size:
        args.append(f"--window-size={window_size}")
    args.extend(["--dump-dom", path.as_uri()])
    result = subprocess.run(
        args,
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


SAMPLE_EVENT = [
    {
        "id": "2026-10-03",
        "startDate": "2026-10-03",
        "endDate": "2026-10-03",
        "totalSnowfallCm": 27,
        "peakDailySnowfallCm": 27,
        "references": [
            {
                "url": "https://example.com/news-1",
                "title": "大雪受けて札幌市が会議 排雪作業の前倒しも検討",
                "publisher": "NHK",
            },
            {
                "url": "https://example.com/news-2",
                "title": "北海道で暴風雪、札幌駅と新千歳空港を結ぶ快速エアポートなど運休",
                "publisher": "読売新聞",
            },
        ],
    }
]


@pytest.mark.parametrize(
    ("window_size", "expected_position", "expected_connector"),
    [
        ("390,900", "static", "hidden"),
        ("1280,900", "absolute", "visible"),
    ],
)
def test_event_card_layout_by_viewport(
    browser, tmp_path, window_size, expected_position, expected_connector
):
    result = render_result(
        browser,
        tmp_path,
        [0, 5, 27, 3],
        """
        setTimeout(() => {
          const card = $('eventCard');
          const chartRect = $('chart').getBoundingClientRect();
          const cardRect = card.getBoundingClientRect();
          document.body.dataset.testResult = JSON.stringify({
            hidden: card.hidden,
            position: getComputedStyle(card).position,
            leftStyle: card.style.left,
            topStyle: card.style.top,
            chartBottom: chartRect.bottom,
            cardTop: cardRect.top,
            markerVisibility: G.eventMarker.getAttribute('visibility'),
            connectorVisibility: G.eventConnector.getAttribute('visibility'),
          });
        }, 2800);
        """,
        events=SAMPLE_EVENT,
        window_size=window_size,
        virtual_time_budget=3500,
    )
    assert result["hidden"] is False
    assert result["position"] == expected_position
    assert result["markerVisibility"] == "visible"
    assert result["connectorVisibility"] == expected_connector
    if expected_position == "static":
        assert result["leftStyle"] == ""
        assert result["topStyle"] == ""
        assert result["cardTop"] >= result["chartBottom"]
    else:
        assert result["leftStyle"] != ""
        assert result["topStyle"] != ""


def test_autoplay_runs_two_stages_and_triggers_finale(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [20, 40, 60, 80],
        """
        const initial = {
          phase,
          slider: +slider.value,
          base: +$('consumptionBase').getAttribute('width'),
        };
        let burst = null;
        let celebrateClass = null;
        addEventListener('snowtally:burst', ev => {
          burst = ev.detail;
          celebrateClass = $('consumptionStage').className;
        });
        setTimeout(() => {
          document.body.dataset.testResult = JSON.stringify({
            initial,
            finalPhase: phase,
            finalSlider: +slider.value,
            finalBase: +$('consumptionBase').getAttribute('width'),
            finalValue: $('consumptionValue').textContent,
            burst,
            celebrateClass,
            cleanedClass: $('consumptionStage').className,
          });
        }, 4500);
        """,
        virtual_time_budget=5000,
    )
    assert result["initial"]["phase"] == "trend"
    assert result["initial"]["slider"] == 0
    assert result["initial"]["base"] == 0
    assert result["finalPhase"] == "done"
    assert result["finalSlider"] == 3
    assert result["finalBase"] == pytest.approx(998 * 50 / 125)
    assert result["finalValue"] == "2026/10/04 まで 50%"
    assert result["burst"] == {"excess": False, "intensity": 1}
    assert "is-celebrate" in result["celebrateClass"]
    assert "is-celebrate-excess" not in result["celebrateClass"]
    assert "is-celebrate" not in result["cleanedClass"]


def test_autoplay_respects_reduced_motion(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [20, 40, 60, 80],
        """
        document.body.dataset.testResult = JSON.stringify({
          phase,
          slider: +slider.value,
          base: +$('consumptionBase').getAttribute('width'),
          value: $('consumptionValue').textContent,
          stageClass: $('consumptionStage').className,
        });
        """,
        head_script="""
        const orig = window.matchMedia.bind(window);
        window.matchMedia = q => q.includes('prefers-reduced-motion')
          ? { matches: true, media: q, addEventListener() {}, removeEventListener() {} }
          : orig(q);
        """,
        virtual_time_budget=1000,
    )
    assert result["phase"] == "done"
    assert result["slider"] == 3
    assert result["base"] == pytest.approx(998 * 50 / 125)
    assert result["value"] == "2026/10/04 まで 50%"
    assert "is-celebrate" not in result["stageClass"]


def test_slider_input_cancels_autoplay_and_syncs_consumption(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [0, 100, 100, 100],
        """
        let burstCount = 0;
        addEventListener('snowtally:burst', () => { burstCount += 1; });
        slider.value = 1;
        slider.dispatchEvent(new Event('input'));
        setTimeout(() => {
          document.body.dataset.testResult = JSON.stringify({
            phase,
            slider: +slider.value,
            winter: $('vWinter').textContent,
            base: +$('consumptionBase').getAttribute('width'),
            value: $('consumptionValue').textContent,
            burstCount,
          });
        }, 3500);
        """,
        virtual_time_budget=4000,
    )
    assert result["phase"] == "done"
    assert result["slider"] == 1
    assert result["winter"] == "100"
    assert result["base"] == pytest.approx(998 * 25 / 125)
    assert result["value"] == "2026/10/02 まで 25%"
    assert result["burstCount"] == 0


def test_excess_consumption_triggers_excess_celebration(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [200, 250],
        """
        let burst = null;
        let celebrateClass = null;
        addEventListener('snowtally:burst', ev => {
          burst = ev.detail;
          celebrateClass = $('consumptionStage').className;
        });
        setTimeout(() => {
          document.body.dataset.testResult = JSON.stringify({
            phase,
            value: $('consumptionValue').textContent,
            excess: +$('consumptionExcess').getAttribute('width'),
            burst,
            celebrateClass,
          });
        }, 4200);
        """,
        virtual_time_budget=4500,
    )
    assert result["phase"] == "done"
    assert result["value"] == "2026/10/02 まで 113% (+13%)"
    assert result["excess"] == pytest.approx(998 * 12.5 / 125)
    assert result["burst"] == {"excess": True, "intensity": 1.8}
    assert "is-celebrate-excess" in result["celebrateClass"]


def test_replay_button_uses_sync_playback_without_finale(browser, tmp_path):
    result = render_result(
        browser,
        tmp_path,
        [100, 100, 100, 100],
        """
        let bursts = 0;
        addEventListener('snowtally:burst', () => { bursts += 1; });
        slider.value = 0;
        slider.dispatchEvent(new Event('input'));
        $('play').click();
        setTimeout(() => {
          document.body.dataset.testResult = JSON.stringify({
            phase,
            slider: +slider.value,
            winter: $('vWinter').textContent,
            value: $('consumptionValue').textContent,
            bursts,
            stageClass: $('consumptionStage').className,
          });
        }, 6500);
        """,
        virtual_time_budget=7000,
    )
    assert result["phase"] == "done"
    assert result["slider"] == 3
    assert result["winter"] == "400"
    assert result["value"] == "2026/10/04 まで 100%"
    assert result["bursts"] == 0
    assert "is-celebrate" not in result["stageClass"]
    assert "is-celebrate-excess" not in result["stageClass"]
