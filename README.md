# Free AI Tools Scout

A zero-cost research scout for finding usable free tools and credible open-source alternatives for **Raven Mystery Studio**.

## What the scout now does

1. Maintains a hand-reviewed catalogue of real products and their free-plan restrictions.
2. Checks whether official product/pricing/licence source pages are reachable and flags when their content changes.
3. Searches GitHub for relevant open-source projects using category-specific matching, then filters noisy or unrelated repositories.
4. Separates genuinely useful production building blocks from limited trials, watermark-only plans, local-install projects, and tools with unverified commercial rights.
5. Publishes a dated report to `reports/latest.md`.

## Start here

- [Latest report](reports/latest.md)
- [Detailed free-tool catalogue](config/verified_tools.json)
- [Manually reviewed open-source project shortlist](config/verified_projects.json)
- [Latest GitHub project discoveries](reports/discovery.json)
- [Scout charter](AGENT.md)

## What counts as "free"

The report uses separate labels:
- **Free production tool** — an ongoing $0 tier or free media licence with clearly stated usable scope.
- **Free but restricted** — usable, but limited by credits, duration, resolution, watermark, or other conditions.
- **Trial / one-time allowance** — not a sustainable recurring free plan.
- **Open-source / local** — source or model weights are available, but hardware and setup may be required.
- **Unverified** — official evidence is incomplete or conflicting.

A product does not qualify as a free production recommendation merely because it has a free sign-up or introductory credits. We do not infer watermark removal, commercial permission, or export rights from silence.

## Automation

- GitHub Actions runs every Monday at 04:30 UTC (10:00 AM India time).
- You can run it manually from the **Actions** tab.
- It uses Python's standard library and public GitHub metadata. No paid API, secret key, subscription, or AI inference endpoint is required.
- The workflow commits dated research reports back to this repository.

The report's product catalogue is reviewed against official sources. Automated page checks only confirm source availability/content changes; they do **not** automatically certify that a product's plan terms have stayed the same.

## Limitations

The project-discovery component is a deterministic research aid, not a paid LLM agent. A separately reviewed shortlist distinguishes actual browser-based utility from projects that need installation, incompatible hardware, local models or an existing paid provider account. It does not sign in to third-party services, test exports, accept terms, or spend credits. Product facts that require an account-level test are marked as such.

## Add a candidate

Edit `config/verified_tools.json` and include official product/pricing/licence sources, checked date, exact limits, commercial-use status, and the reason it fits (or does not fit) the channel.
