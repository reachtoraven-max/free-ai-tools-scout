# Free AI Tools Scout

A no-paid-API scout for discovering and evaluating genuinely free AI tools and open-source alternatives.

## What it does

- Searches GitHub repositories and public project metadata for AI tools and alternatives.
- Scores candidates using evidence such as licence, maintenance, documentation, releases and project metadata.
- Produces a dated Markdown report in `reports/`.
- Separates open-source/self-hostable projects from hosted free tiers, free trials and freemium products.
- Prioritizes browser-based tools before local-install options.

## Important limitations

This first version uses public GitHub metadata only. It does **not** prove that a hosted product's free plan is currently available, has usable limits, permits commercial use, or exports without watermarks. Those items are labelled for manual verification rather than guessed. Repository licence metadata is a useful signal, not legal advice.

No paid API keys, paid model calls, or third-party subscriptions are required. The scheduled workflow uses GitHub Actions and the unauthenticated GitHub API, with low request volume.

## Run it

1. Open **Actions** in this repository and enable workflows if GitHub asks.
2. Select **Free AI Tools Scout**.
3. Select **Run workflow** to generate a report immediately.
4. Or wait for the weekly scheduled run (Monday 04:30 UTC).

The workflow commits a dated report to `reports/` and refreshes `reports/latest.md`.

## Customize

Edit `config/searches.json` to add categories or search phrases. See `AGENT.md` for the scout's evaluation rules and reporting standards.

## Scope

Initial categories: text-to-video, image generation, image editing, voice/TTS, audio/music, video editing, captions/subtitles, avatars, research/search, automation and general creative AI.
