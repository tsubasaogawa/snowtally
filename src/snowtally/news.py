"""降雪イベントに関連付けるニュースの検索アダプター基盤と候補選定。

具体的な外部検索 API は未接続であり、SearchAdapter プロトコルを満たす
アダプターを差し替えて使う。API キーは実行時環境でのみ扱い、ブラウザには渡さない。
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit

from snowtally import season

logger = logging.getLogger(__name__)

MAX_REFERENCES = 2
DATE_MARGIN_DAYS = 2
QUERY_DATE_MARGIN_DAYS = 1
LOCATION_TERM = "札幌"
SEARCH_KEYWORDS = ("札幌", "雪", "大雪", "降雪", "寒波")
WEATHER_TERMS = ("雪", "大雪", "降雪", "積雪", "寒波")
VALID_KINDS = ("primary", "article")
REFERENCE_KEYS = frozenset(
    {"url", "title", "publishedAt", "publisher", "kind", "priority", "searchedAt"}
)
_UNSAFE_URL_CHARS = re.compile(r"[\s\x00-\x1f\x7f]")


@dataclass(frozen=True)
class SourceRule:
    publisher: str
    domains: tuple[str, ...]
    kind: str
    priority: int


# ARCHITECTURE.md で定めた媒体優先度。
SOURCE_RULES = (
    SourceRule("気象庁", ("jma.go.jp",), "primary", 1),
    SourceRule("札幌市", ("city.sapporo.jp",), "primary", 1),
    SourceRule("北海道庁", ("pref.hokkaido.lg.jp",), "primary", 1),
    SourceRule("NHK", ("nhk.or.jp", "news.web.nhk"), "article", 2),
    SourceRule("北海道新聞", ("hokkaido-np.co.jp",), "article", 2),
    SourceRule("朝日新聞", ("asahi.com",), "article", 3),
    SourceRule("毎日新聞", ("mainichi.jp",), "article", 3),
    SourceRule("読売新聞", ("yomiuri.co.jp",), "article", 3),
    SourceRule("日本経済新聞", ("nikkei.com",), "article", 3),
    SourceRule("STV", ("stv.jp",), "article", 4),
    SourceRule("HTB", ("htb.co.jp",), "article", 4),
    SourceRule("HBC", ("hbc.co.jp",), "article", 4),
    SourceRule("UHB", ("uhb.jp",), "article", 4),
)


@dataclass(frozen=True)
class SearchQuery:
    event_id: str
    location: str
    start_date: str
    end_date: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class NewsCandidate:
    url: str
    title: str
    published_at: str
    publisher: str = ""
    metadata: str = ""


class SearchAdapter(Protocol):
    def search(self, query: SearchQuery) -> Sequence[NewsCandidate]: ...


def default_adapter() -> SearchAdapter | None:
    """外部検索サービスは未確定のため、現時点では無効なまま返す。"""
    return None


def is_safe_url(value) -> bool:
    if not isinstance(value, str) or not value or _UNSAFE_URL_CHARS.search(value):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return (
        parsed.scheme in ("http", "https")
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
    )


def match_source(url: str) -> SourceRule | None:
    if not is_safe_url(url):
        return None
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    for rule in SOURCE_RULES:
        if any(host == domain or host.endswith(f".{domain}") for domain in rule.domains):
            return rule
    return None


def validate_reference(item) -> None:
    if not isinstance(item, dict) or set(item) != REFERENCE_KEYS:
        raise ValueError("参照情報の項目が正しくない")
    if not is_safe_url(item["url"]):
        raise ValueError(f"参照 URL が正しくない: {item['url']!r}")
    for key in ("title", "publisher", "searchedAt"):
        if not isinstance(item[key], str) or not item[key].strip():
            raise ValueError(f"参照情報の {key} が正しくない")
    _parse_iso_date(item["publishedAt"], "publishedAt")
    _parse_iso_datetime(item["searchedAt"], "searchedAt")
    if item["kind"] not in VALID_KINDS:
        raise ValueError(f"参照情報の kind が正しくない: {item['kind']!r}")
    if type(item["priority"]) is not int or not 1 <= item["priority"] <= 4:
        raise ValueError(f"参照情報の priority が正しくない: {item['priority']!r}")


def build_query(event: dict) -> SearchQuery:
    start = date.fromisoformat(event["startDate"]) - timedelta(days=QUERY_DATE_MARGIN_DAYS)
    end = date.fromisoformat(event["endDate"]) + timedelta(days=QUERY_DATE_MARGIN_DAYS)
    return SearchQuery(
        event_id=event["id"],
        location=LOCATION_TERM,
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        keywords=SEARCH_KEYWORDS,
    )


def filter_and_select(
    event: dict,
    candidates: Sequence[NewsCandidate],
    searched_at: str,
    max_references: int = MAX_REFERENCES,
) -> list[dict]:
    if max_references <= 0:
        return []
    event_start = date.fromisoformat(event["startDate"])
    event_end = date.fromisoformat(event["endDate"])
    earliest = event_start - timedelta(days=DATE_MARGIN_DAYS)
    latest = event_end + timedelta(days=DATE_MARGIN_DAYS)

    matched_by_url: dict[str, dict] = {}
    for candidate in candidates:
        rule = match_source(candidate.url)
        if rule is None:
            continue
        title = candidate.title.strip() if isinstance(candidate.title, str) else ""
        if not title:
            continue
        try:
            published = _parse_iso_date(candidate.published_at, "published_at")
        except ValueError:
            continue
        if not earliest <= published <= latest:
            continue
        text = f"{title} {candidate.metadata}"
        if LOCATION_TERM not in text or not any(term in text for term in WEATHER_TERMS):
            continue
        reference = {
            "url": candidate.url,
            "title": title,
            "publishedAt": published.isoformat(),
            "publisher": candidate.publisher.strip() or rule.publisher,
            "kind": rule.kind,
            "priority": rule.priority,
            "searchedAt": searched_at,
        }
        existing = matched_by_url.get(candidate.url)
        if existing is None or _rank_key(reference, event_start) < _rank_key(existing, event_start):
            matched_by_url[candidate.url] = reference

    ranked = sorted(matched_by_url.values(), key=lambda ref: _rank_key(ref, event_start))
    if not ranked:
        return []

    selected: list[dict] = []
    used_publishers: set[str] = set()

    # 一次情報を基準の参照先として優先し、残り枠にニュース記事を併記する。
    for kind in ("primary", "article"):
        for ref in ranked:
            if ref["kind"] == kind and ref["publisher"] not in used_publishers:
                selected.append(ref)
                used_publishers.add(ref["publisher"])
                break
        if len(selected) >= max_references:
            return selected

    for ref in ranked:
        if len(selected) >= max_references:
            break
        if ref in selected or ref["publisher"] in used_publishers:
            continue
        selected.append(ref)
        used_publishers.add(ref["publisher"])
    return selected


def annotate_event(
    event: dict,
    adapter: SearchAdapter,
    searched_at: str | None = None,
) -> dict:
    timestamp = searched_at or datetime.now(season.JST).isoformat(timespec="seconds")
    base = {key: value for key, value in event.items() if key != "references"}
    try:
        candidates = adapter.search(build_query(event))
        references = filter_and_select(event, candidates, timestamp)
    except Exception as exc:
        logger.warning("ニュース検索に失敗した (%s): %s", event["id"], exc)
        return {**base, "searchStatus": "error"}
    if not references:
        return {**base, "searchStatus": "not_found"}
    return {**base, "searchStatus": "matched", "references": references}


def enrich_events(
    found_events: Sequence[dict],
    adapter: SearchAdapter | None,
    refresh_all: bool = False,
    searched_at: str | None = None,
) -> list[dict]:
    if adapter is None:
        return [dict(event) for event in found_events]

    result = []
    for event in found_events:
        if not refresh_all and event["searchStatus"] not in ("not_searched", "error"):
            result.append(dict(event))
            continue
        updated = annotate_event(event, adapter, searched_at=searched_at)
        # 再検索が一時的なエラーで失敗したとき、既存の検証済み参照は失わない。
        if updated["searchStatus"] == "error" and event["searchStatus"] == "matched":
            result.append(dict(event))
        else:
            result.append(updated)
    return result


def _rank_key(reference: dict, event_start: date) -> tuple[int, int, str]:
    published = date.fromisoformat(reference["publishedAt"])
    return (reference["priority"], abs((published - event_start).days), reference["url"])


def _parse_iso_date(value, field_name: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"{field_name} が YYYY-MM-DD 形式でない: {value!r}")
    return date.fromisoformat(value)


def _parse_iso_datetime(value, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} が ISO 日時形式でない: {value!r}")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"{field_name} にタイムゾーンがない: {value!r}")
    return parsed
