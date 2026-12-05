# Data Lineage for Art

[![Smoke test](https://github.com/harsh9898/devfest-miami-2026-data-lineage-for-art/actions/workflows/smoke-test.yml/badge.svg)](https://github.com/harsh9898/devfest-miami-2026-data-lineage-for-art/actions/workflows/smoke-test.yml)

**DevFest Miami 2026 · AI + Art Edition** · Saturday, December 5, 2026 · Technical Session 1

Every AI-generated image should come with a receipt: the prompt that made it, the model and version, what it was remixed from, whose photo went into it, and who signed off on it.

This repo has the slides and the working code from my talk *Data Lineage for Art: Tracking Where Every AI-Generated Piece Came From*.

- **Slides:** [PDF](slides/DevFest_Miami_2026_Data_Lineage_for_Art.pdf) · [PowerPoint](slides/DevFest_Miami_2026_Data_Lineage_for_Art.pptx)
- **Code:** a small Python pipeline on Gemini and BigQuery that writes the receipt for you

```mermaid
flowchart LR
  G[generate] --> A[approve]
  A --> R["remix + your photo, credited"]
  R --> T[trace]
  T --> V[verify]
  V --> B[(BigQuery)]
```

## Quick start (2 minutes, no API key, no cost)

Needs Python 3.10 or newer on macOS or Linux. Windows notes are at the end of [RUNBOOK.md](RUNBOOK.md).

```bash
git clone https://github.com/harsh9898/devfest-miami-2026-data-lineage-for-art.git
cd devfest-miami-2026-data-lineage-for-art
bash setup.sh          # installs only what's missing and makes .venv
bash run_demo.sh lineage generate --prompt-id miami_deco --offline
bash run_demo.sh lineage approve last --by "Your Name"
bash run_demo.sh lineage trace last
```

`--offline` draws a placeholder instead of calling Gemini, so you can see the whole record flow before you set up a key.

## Why I built this

My day job is data engineering, and a big part of it is lineage. When a number on a dashboard looks wrong, I walk it back: dashboard, dbt model, staging table, raw source. Most of the time the bug is at the source, and fixing it there fixes every report downstream. Lineage turns a mystery into a lookup.

Then I started generating images with Gemini and noticed I couldn't answer the same questions about them. Which prompt made this one? Was it a remix? Whose photo did I feed it? Did anyone approve it before it went on a slide? For art, those questions are about credit, licensing and trust, and they deserve the same answer a finance dashboard gets.

So this kit applies the lineage habits I use on data pipelines to images: one record per piece, written automatically at creation time, never edited afterwards, and queryable in SQL.

## Design choices

- **Append-only log.** Records live in `lineage_store/lineage.jsonl`, one JSON event per line. An approval is a new event, not an edit, the same way a bank statement never rewrites last month.
- **Content fingerprints.** Every image gets a sha256. `verify` re-hashes a file and tells you if even one pixel changed.
- **Parents, like `ref()` in dbt.** A remix stores `parent_id`, so the family tree is a simple walk back. In BigQuery it's a recursive CTE, the same query shape I'd use to trace a column through models.
- **Credit is required, not optional.** `remix` refuses to run with a source image unless you say who owns it and under what license.
- **A human in the loop.** `approved_by` stays empty until a named person signs off.
- **Watermarks are noted.** Gemini adds an invisible SynthID watermark to images it makes, and the record says so. For anything you publish, add Content Credentials (C2PA) as well. No single layer is enough on its own.
- **One file, few dependencies.** The pipeline is `lineage_demo.py`, so it's easy to read, copy into your own project, or port.

## Run it for real

[RUNBOOK.md](RUNBOOK.md) covers Gemini access (an AI Studio key or Vertex AI), BigQuery, and the guided run with `bash run_demo.sh`, which walks through all seven steps one at a time.

Prefer to start without code? [ai-studio/AI_STUDIO_WALKTHROUGH.md](ai-studio/AI_STUDIO_WALKTHROUGH.md) does the same thing by hand in Google AI Studio. Doing it by hand for two images is the fastest way to see why it has to be automatic.

## What's here

| Path | What it is |
|---|---|
| `lineage_demo.py` | The pipeline |
| `guided_demo.py` | Runs the seven steps in order, one at a time |
| `setup.sh` | Installs only what's missing (Python, gcloud, packages), makes .venv, checks .env |
| `run_demo.sh` | Runs everything inside .venv |
| `config/image_prompts.json` | The sample image prompts, by id |
| `bigquery/` | Table schema and five queries, including the recursive trace |
| `ai-studio/` | The no-code version in Google AI Studio |
| `tools/make_qr.py` | Makes a QR code for a link |
| `slides/` | The DevFest Miami 2026 deck (PDF and PowerPoint) |
| `.github/workflows/` | Runs all seven steps offline on every push |

## Commands

| Command | What it does |
|---|---|
| `generate --prompt-id ID` or `--prompt "..."` | New image plus its record |
| `remix PIECE --prompt-id ID --source photo.jpg --owner NAME --license L` | New image from an existing one and a credited source |
| `approve PIECE --by NAME` | Adds a named human approval (a new event, nothing edited) |
| `show PIECE` / `list` / `open PIECE` | Read a record, list all, open the image |
| `trace PIECE` | Walk back to the original; prints a Mermaid graph |
| `used-source photo.jpg` | Every piece that credits that photo |
| `verify PIECE [--file f.png]` | Re-hash a file and compare it with the record |
| `push-bq` / `bq-trace PIECE` | Load records into BigQuery and run the recursive trace there |

`PIECE` can be an id prefix or `last`, `last-original`, `last-remix`. Add `--offline` to generate or remix to skip the API, and `--open` to view the new image.

## A seven-line checklist for your own studio

1. Give every piece an id and a file hash.
2. Log prompt, model, version and settings automatically at generation time.
3. Record every source image with its owner and license.
4. Require a named human approval before anything is published.
5. Keep the log append-only and searchable.
6. Keep watermarks where the model adds them, and attach Content Credentials on export.
7. Publish a short provenance note alongside the piece.

Only use source images you own or have the rights to.

## Keys and privacy

Your API key lives only in `.env`, which is git-ignored, along with your photos and generated images. See [SECURITY.md](SECURITY.md).

## License

Code: [MIT](LICENSE). Slides: © 2026 Harsh Kathiriya, shared for reference; please link back if you reuse them.

## About me

I'm Harsh Kathiriya, a Senior Data Engineer at Rysun Labs. I build data pipelines on cloud data platforms with Spark, Kafka and dbt, and I care a lot about lineage and data you can trust.

- Speaker at DevFest Atlanta 2026 (*Unleashing Autonomous Agents*) and DevFest Miami 2026
- Judge at ShellHacks and NASA Space Apps, mentor at DevFest Florida 2026
- Book author and published IEEE researcher (deep learning and time-series forecasting)
- 8x cloud and data certifications
- 3x hackathon winner (SacHacks 2020 and 2021, ShellHacks 2020)
- I write the *Data Engineering Byte* newsletter

Questions, ideas, or you built something with this? Find me on LinkedIn: [linkedin.com/in/harshkathiriya97](https://www.linkedin.com/in/harshkathiriya97).
