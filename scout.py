#!/usr/bin/env python3
"""Zero-cost scout: check curated official sources and discover relevant GitHub projects.

This is deterministic automation, not an LLM agent. It does not spend credits,
log in to vendor sites, or execute code found in repositories.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config" / "searches.json").read_text(encoding="utf-8"))
CATALOG = json.loads((ROOT / "config" / "verified_tools.json").read_text(encoding="utf-8"))
PROJECTS = json.loads((ROOT / "config" / "verified_projects.json").read_text(encoding="utf-8"))
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "raven-free-ai-tools-scout/2.0"
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def request_bytes(url: str, timeout: int = 20, limit: int = 250_000):
    headers = {"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}
    if url.startswith(API):
        headers.update(HEADERS)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = response.read(limit)
            return response.status, data, response.geturl()
    except urllib.error.HTTPError as exc:
        return exc.code, b"", url
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, str(exc).encode("utf-8", errors="replace"), url


def api_json(url: str) -> dict:
    status, body, _ = request_bytes(url, timeout=20, limit=1_500_000)
    if status != 200:
        print(f"GitHub API returned {status} for {url}", file=sys.stderr)
        return {}
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def check_official_sources(out_dir: Path) -> dict:
    previous = read_json(out_dir / "source_fingerprints.json", {})
    current = {
        "checked_utc": utc_now().date().isoformat(),
        "sources": {}
    }
    work = []
    for tool in CATALOG["tools"]:
        for source in tool.get("sources", []):
            work.append((tool["id"], source.get("kind", "source"), source["url"]))

    # Run independent public-page checks concurrently. A slow vendor page cannot
    # hold up every other check; a timeout is recorded as unavailable, not free.
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(request_bytes, url, timeout=8): (tool_id, kind, url)
            for tool_id, kind, url in work
        }
        for future in as_completed(futures):
            tool_id, kind, url = futures[future]
            try:
                status, body, final_url = future.result()
            except Exception as exc:
                status, body, final_url = None, str(exc).encode("utf-8", errors="replace"), url
            digest = hashlib.sha256(body).hexdigest() if body else None
            old_digest = previous.get("sources", {}).get(url, {}).get("sha256")
            if status == 200 and body:
                state = "reachable"
            elif status is None:
                state = "unavailable"
            else:
                state = f"http_{status}"
            current["sources"][url] = {
                "tool": tool_id,
                "kind": kind,
                "status": state,
                "http_status": status,
                "final_url": final_url,
                "sha256": digest,
                "content_changed": bool(digest and old_digest and digest != old_digest)
            }

    (out_dir / "source_fingerprints.json").write_text(
        json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return current

def phrase_hits(text: str, phrases: list[str]) -> list[str]:
    normalized = re.sub(r"[^a-z0-9+.#]+", " ", text.lower())
    hits = []
    for phrase in phrases:
        target = re.sub(r"[^a-z0-9+.#]+", " ", phrase.lower()).strip()
        if target and target in normalized:
            hits.append(phrase)
    return hits


def search_query(term: str) -> list[dict]:
    # Restrict to repository metadata rather than searching every README for broad terms.
    q = f'"{term}" in:name,description,topics archived:false fork:false'
    params = urllib.parse.urlencode({
        "q": q,
        "sort": "updated",
        "order": "desc",
        "per_page": CONFIG.get("search_results_per_query", 15)
    })
    data = api_json(f"{API}/search/repositories?{params}")
    return data.get("items", [])


def score_repo(repo: dict, matched: list[str]) -> dict:
    stars = int(repo.get("stargazers_count") or 0)
    pushed = repo.get("pushed_at") or ""
    lic = (repo.get("license") or {}).get("spdx_id") or "Not detected"
    now = utc_now()
    age_days = None
    if pushed:
        try:
            age_days = (now - dt.datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days
        except ValueError:
            pass

    popularity = 0
    if stars >= 5000:
        popularity = 3
    elif stars >= 500:
        popularity = 2
    elif stars >= 50:
        popularity = 1

    maintenance = 0
    if age_days is not None:
        if age_days <= 180:
            maintenance = 2
        elif age_days <= 365:
            maintenance = 1

    licence_score = 1 if lic not in {"Not detected", "NOASSERTION", "OTHER"} else 0
    relevance = min(5, len(matched) + (1 if repo.get("topics") else 0))
    return {
        "relevance": relevance,
        "popularity_signal": popularity,
        "maintenance_signal": maintenance,
        "licence_signal": licence_score,
        "score": relevance + popularity + maintenance + licence_score,
        "stars": stars,
        "days_since_update": age_days,
        "licence": lic
    }


def discover_projects() -> list[dict]:
    found = {}
    for category in CONFIG["categories"]:
        for query in category["queries"]:
            for repo in search_query(query):
                name = repo.get("full_name")
                if not name or repo.get("archived") or repo.get("fork"):
                    continue
                metadata = " ".join([
                    name,
                    repo.get("description") or "",
                    " ".join(repo.get("topics") or [])
                ])
                matched = phrase_hits(metadata, category["keywords"])
                if not matched:
                    continue
                metrics = score_repo(repo, matched)
                item = {
                    "name": name,
                    "description": (repo.get("description") or "").strip(),
                    "url": repo.get("html_url"),
                    "category": category["name"],
                    "matched_terms": matched,
                    "topics": repo.get("topics") or [],
                    "language": repo.get("language"),
                    "updated": repo.get("pushed_at"),
                    **metrics,
                    "access_class": "open-source candidate; verify source and model licences",
                    "hosted_free_plan": "not assessed by GitHub metadata",
                    "commercial_rights": "not assessed"
                }
                old = found.get(name)
                if old is None or (item["relevance"], item["score"]) > (old["relevance"], old["score"]):
                    found[name] = item
            time.sleep(1.1)

    items = list(found.values())
    # Relevance is the first sort key; stars alone must not make an unrelated project rank highly.
    items.sort(key=lambda x: (x["relevance"], x["score"], x["stars"]), reverse=True)
    return items


def render_report(source_state: dict, projects: list[dict], out_dir: Path) -> str:
    today = utc_now().date().isoformat()
    sources = source_state["sources"]
    tool_rows = []
    for tool in CATALOG["tools"]:
        statuses = [
            sources.get(s["url"], {}).get("status", "not checked")
            for s in tool.get("sources", [])
        ]
        changed = any(sources.get(s["url"], {}).get("content_changed") for s in tool.get("sources", []))
        tool_rows.append((tool, statuses, changed))

    lines = [
        f"# Raven Free AI Tools Scout — {today}", "",
        f"> Reviewed product catalogue: {CATALOG['reviewed_on']}. Automated source reachability checked: {today}.",
        "> Important: the automation detects unavailable or changed source pages; it does not automatically certify plan terms or rights.",
        "",
        "## Executive decision",
        "",
        "There is no verified unlimited, watermark-free, commercially cleared browser AI video generator in this catalogue. The strongest $0 path is to combine free stock footage, a genuinely free manual editor, and free graphics. Treat hosted generative video offers as trials unless their plan and usage rights are proven.",
        "",
        "## Recommended $0 production stack",
        "",
        "| Stage | Recommended tool | Why it qualifies |",
        "|---|---|---|"
    ]
    priority_ids = ["pexels", "pixabay", "clipchamp-personal", "invideo-manual-editor", "canva-free"]
    by_id = {t["id"]: t for t in CATALOG["tools"]}
    for ident in priority_ids:
        t = by_id[ident]
        lines.append(f"| {t['category']} | [{t['name']}]({t['url']}) | {t['fit']} |")
    lines += ["", "## Product catalogue: free access and restrictions", "",
              "| Tool | Access class | Exact free scope / catch | Watermark / rights warning | Verdict |",
              "|---|---|---|---|---|"]
    for tool, statuses, changed in tool_rows:
        scope = tool["free_scope"].replace("|", "\\|")
        warning = (tool.get("watermark", "") + " " + tool.get("rights", "")).replace("|", "\\|")
        verdict = tool["verdict"] + ( " [SOURCE CHANGED — re-review]" if changed else "")
        lines.append(f"| [{tool['name']}]({tool['url']}) | {tool['access_class']} | {scope} | {warning} | {verdict} |")

    lines += ["", "## Source-page health", "",
              "A reachable page is not proof that the listed plan is still unchanged. Any detected content change should trigger a human review before relying on the old limits.",
              "HTTP 403 usually means the vendor blocks automated fetches; it is not evidence that the product is down. The manual source review above remains the basis for the stated plan facts.",
              "",
              "| Tool source | HTTP status | Content changed since previous automated scan? |",
              "|---|---:|---|"]
    for tool in CATALOG["tools"]:
        for src in tool.get("sources", []):
            entry = sources.get(src["url"], {})
            http_status = entry.get("http_status")
            http_label = "403 (automated access blocked)" if http_status == 403 else (http_status or entry.get("status", "unknown"))
            changed_label = "Yes" if entry.get("content_changed") else "No / first check"
            lines.append(f"| [{tool['name']} — {src.get('kind','source')}]({src['url']}) | {http_label} | {changed_label} |")

    lines += ["", "## Reviewed open-source project shortlist", "",
              "These projects were manually inspected beyond their search snippets. The verdict below accounts for your browser-first Windows workflow; source-code licences do not automatically license bundled models or generated media.",
              "",
              "| Project | What it really does | Fit for Raven |",
              "|---|---|---|"]
    for project in PROJECTS["projects"]:
        lines.append(f"| [{project['name']}]({project['repo_url']}) | {project['capability']} | **{project['verdict']}** {project['fit']} |")
    lines += ["", "### Best browser-first candidate",
              "",
              f"**[{PROJECTS['browser_recommendation']['name']}]({PROJECTS['browser_recommendation']['browser_url']})** — {PROJECTS['browser_recommendation']['reason']}",
              "",
              "It is an editor and browser production workspace, not a free hosted text-to-video model. For generative video, its documented route requires local ComfyUI/GPU setup or a provider key, so do not connect paid providers.",
              "",
              "## Automated GitHub discovery (unreviewed leads)", ""]
    lines += ["", "## GitHub open-source project discoveries", "",
              f"**{len(projects)} raw repository candidates** passed a metadata keyword filter. They are unreviewed leads, not recommendations or verified free hosted services.",
              "",
              "| Relevance | Project | Category | Stars | Licence metadata | Last update |",
              "|---:|---|---|---:|---|---|"]
    for p in projects[:CONFIG.get("max_reported_candidates", 10)]:
        licence = p["licence"]
        lines.append(f"| {p['relevance']}/5 | [{p['name']}]({p['url']}) | {p['category']} | {p['stars']} | {licence} | {(p['updated'] or 'unknown')[:10]} |")
    if not projects:
        lines.append("| — | No candidates passed the relevance filter on this run | — | — | — | — |")

    lines += ["", "### Project discovery rules", "",
              "- Only repository names, descriptions and topics are matched; broad full-README searches are avoided because they create unrelated hits.",
              "- Relevance is ranked separately from stars, maintenance and licence metadata.",
              "- A detected SPDX licence does not automatically cover model weights, datasets, dependencies or third-party assets.",
              "- No repository is called a usable browser tool unless its separate product and free plan have been checked.",
              "",
              "## Important no-go / limited options", "",
              "- **Fliki:** 3 minutes/month at 720p with watermark; commercial rights are on paid plans.",
              "- **HeyGen:** 3 videos/month, max 1 minute, 720p watermark.",
              "- **Runway:** 125 one-time credits and watermark; not recurring.",
              "- **PixVerse:** free credits are advertised, but the published terms restrict commercial use to paid services.",
              "- **Google Flow:** non-subscribers get 50 credits/day where video generation is available, but video generation can be blocked at peak times; Google says generated media is watermarked in India outside the Ultra 20x plan.",
              "- **ElevenLabs Free:** 10,000 credits/month, but the pricing page lists commercial licence from Starter, not Free.",
              "- **Gling:** 1 hour/month AI-edited media, but free MP4 exports are watermarked.",
              "",
              "## Operating policy", "",
              "- No paid credits, paid trials, subscriptions, model APIs or third-party billing.",
              "- No generated output should be published until commercial rights and export conditions are verified.",
              "- Verify a short sample export before committing a full edit to any tool whose watermark or quota rules are ambiguous.",
              "",
              "## Review date", "",
              f"Manual product fact review: {CATALOG['reviewed_on']}. Automated run: {today} UTC."
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)

    source_state = check_official_sources(out_dir)
    projects = discover_projects()

    date = utc_now().date().isoformat()
    (out_dir / "discovery.json").write_text(
        json.dumps({"checked_utc": date, "count": len(projects), "projects": projects}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8"
    )
    (out_dir / "source_status.json").write_text(
        json.dumps(source_state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    report = render_report(source_state, projects, out_dir)
    (out_dir / "latest.md").write_text(report, encoding="utf-8")
    (out_dir / f"{date}.md").write_text(report, encoding="utf-8")
    print(f"Report updated: {len(projects)} relevant GitHub candidates; {len(source_state['sources'])} official source pages checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
