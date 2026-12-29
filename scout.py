#!/usr/bin/env python3
"""Discover open-source AI-tool projects using only GitHub's public API."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config" / "searches.json").read_text(encoding="utf-8"))
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "free-ai-tools-scout/1.0"
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def api_get(url: str) -> dict:
    request = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read(500).decode("utf-8", errors="replace")
        print(f"GitHub API error {exc.code}: {body}", file=sys.stderr)
        return {}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return {}


def clean(value: str | None, limit: int = 350) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:limit]


def search_repositories(query: str) -> list[dict]:
    params = urllib.parse.urlencode({
        "q": query + " archived:false",
        "sort": "updated",
        "order": "desc",
        "per_page": 10
    })
    data = api_get(f"{API}/search/repositories?{params}")
    return data.get("items", [])


def score(repo: dict) -> tuple[int, list[str]]:
    points = 0
    reasons = []
    stars = int(repo.get("stargazers_count") or 0)
    pushed = repo.get("pushed_at") or ""
    licence = (repo.get("license") or {}).get("spdx_id")
    topics = " ".join(repo.get("topics") or []).lower()
    description = (repo.get("description") or "").lower()

    if stars >= 1000:
        points += 3
        reasons.append("1,000+ stars")
    elif stars >= 100:
        points += 2
        reasons.append("100+ stars")
    elif stars >= 20:
        points += 1
        reasons.append("20+ stars")

    if licence and licence not in {"NOASSERTION", "OTHER"}:
        points += 2
        reasons.append(f"licence metadata: {licence}")
    else:
        reasons.append("licence needs manual verification")

    if pushed:
        try:
            age = (dt.datetime.now(dt.timezone.utc) -
                   dt.datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days
            if age <= 180:
                points += 2
                reasons.append("updated within 6 months")
            elif age <= 365:
                points += 1
                reasons.append("updated within 12 months")
        except ValueError:
            pass

    if any(term in topics + " " + description for term in
           ("text-to-video", "image-to-video", "video generation", "tts",
            "text-to-speech", "subtitle", "transcription", "image generation")):
        points += 1
        reasons.append("relevant AI media keywords")

    if repo.get("has_readme"):
        points += 1
        reasons.append("README present")

    return points, reasons


def main() -> int:
    seen = {}
    for category in CONFIG["categories"]:
        for query in category["queries"]:
            full_query = f'{query} in:name,description,readme'
            for repo in search_repositories(full_query):
                key = repo.get("full_name")
                if key:
                    seen[key] = (category["name"], repo)
            time.sleep(1.2)

    results = []
    for category_name, repo in seen.values():
        points, reasons = score(repo)
        license_info = repo.get("license") or {}
        results.append({
            "category": category_name,
            "name": repo.get("full_name"),
            "description": clean(repo.get("description")),
            "url": repo.get("html_url"),
            "stars": repo.get("stargazers_count", 0),
            "license": license_info.get("spdx_id") or "Not detected",
            "license_url": license_info.get("url"),
            "language": repo.get("language"),
            "updated": repo.get("pushed_at"),
            "created": repo.get("created_at"),
            "score": points,
            "score_reasons": reasons,
            "topics": repo.get("topics", []),
            "access_class": "Open-source candidate — verify licence and run requirements",
            "hosted_free_tier": "Not assessed by GitHub metadata; verify official pricing",
            "watermark_export_commercial": "Not verified",
        })

    results.sort(key=lambda item: (item["score"], item["stars"]), reverse=True)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    payload = {"checked_utc": today, "count": len(results), "results": results}
    (out_dir / f"{today}.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        f"# Free AI Tools Scout — {today}",
        "",
        f"> Discovered {len(results)} GitHub project candidates. This is discovery, not proof that a product has a usable $0 hosted plan.",
        "",
        "## Best-scoring project candidates",
        "",
        "| Score | Project | Category | Stars | Licence metadata | Last updated |",
        "|---:|---|---|---:|---|---|"
    ]
    for item in results[:40]:
        name = item["name"] or "Unknown"
        url = item["url"] or ""
        project = f"[{name}]({url})" if url else name
        lines.append(
            f'| {item["score"]} | {project} | {item["category"]} | '
            f'{item["stars"]} | {item["license"]} | {str(item["updated"] or "Unknown")[:10]} |'
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "- A high score indicates discoverability signals (community, maintenance, licence metadata and README), not product quality or safety.",
        "- GitHub licence metadata does not establish hosted service pricing, commercial-use terms for model weights, or export restrictions.",
        "- Browser-based free tiers, watermarks, quotas, queue access and 9:16 export require manual verification against official product/pricing pages.",
        "- Projects without a clear licence must not be treated as reusable open source.",
        "",
        "## Detailed candidate notes",
        ""
    ]
    for item in results[:40]:
        lines += [
            f'### {item["name"]}',
            "",
            item["description"] or "No description supplied.",
            "",
            f'- Category: {item["category"]}',
            f'- Licence metadata: {item["license"]}',
            f'- Updated: {item["updated"] or "Unknown"}',
            f'- Score: {item["score"]}/9 ({", ".join(item["score_reasons"])})',
            f'- Local/browser requirements: inspect the official README; not inferred.',
            f'- Hosted free tier, watermarks, export and commercial rights: not verified.',
            f'- Repository: {item["url"]}',
            ""
        ]

    (out_dir / "latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(results)} candidates to reports/{today}.json and reports/latest.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
