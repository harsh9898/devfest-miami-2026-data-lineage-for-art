# Runbook: set up and run the lineage kit

Step by step, in order. Lines starting with `#` inside the code blocks are comments, not commands.
Mac and Linux commands are shown; Windows differences are at the end.

About 30 minutes the first time, most of it waiting for installs.

---

## 0. What you need

- A Mac or Linux terminal (Windows: see the notes at the end).
- Gemini access: a paid-tier API key from Google AI Studio, or Vertex AI on your own Google Cloud project.
- A Google Cloud project, for the BigQuery steps (optional; the free BigQuery sandbox is enough).
- One photo you took yourself, for the remix step.

`setup.sh` installs the rest (Python, the Google Cloud CLI, the packages), and only what's missing.

**Cost:** image models have no free API tier. Each image is about 7 US cents, so one full guided run (two images) is about 15 cents. BigQuery usage here fits in the free tier. Everything with `--offline` is free.

---

## 1. Fill in .env (2 min)

```bash
cd devfest-miami-2026-data-lineage-for-art   # the folder you cloned or unzipped
# Your settings file. .gitignore keeps it out of git.
cp .env.example .env
```

Open `.env` and set (no quotes needed):

```
GEMINI_API_KEY=your-paid-tier-key
GOOGLE_CLOUD_PROJECT=your-project-id
DEMO_OWNER=Your Name
```

Using Vertex AI instead of a key? Set `GOOGLE_GENAI_USE_VERTEXAI=true` and `GOOGLE_CLOUD_LOCATION=global`, and leave the key empty. Never commit `.env` or paste the key anywhere public.

---

## 2. Run setup.sh (5 to 15 min the first time)

```bash
# Installs only what's missing: Python 3.10+, the Google Cloud CLI, .venv
# and the packages. Then checks .env (without printing the key), offers to
# sign you in to Google Cloud for BigQuery, turns on the BigQuery API, and
# makes one offline placeholder image to prove the pipeline works.
bash setup.sh
```

Every line ends OK or TODO. Fix any TODO and run `bash setup.sh` again; it skips what's already done. If the Google Cloud CLI was just installed, open a new terminal window afterwards.

---

## 3. Check the live parts (about 7 cents)

```bash
# One real image from Gemini; it opens when done
bash run_demo.sh lineage generate --prompt-id miami_deco --open

# Load the records into BigQuery (creates the art_lineage dataset and table)
bash run_demo.sh lineage push-bq

# The recursive "where did this come from" query, run in BigQuery
bash run_demo.sh lineage bq-trace last
```

If something fails, the last line of the error says what to fix:

| Error says | Fix |
|---|---|
| "needs you signed in" | `gcloud auth application-default login` |
| model name isn't available | add `GEMINI_IMAGE_MODEL=gemini-3.1-flash-image-preview` to `.env` and try again |
| quota or free tier | the key's project needs billing turned on |
| permission denied | `gcloud services enable bigquery.googleapis.com` |

To look at the table in the BigQuery console, open `art_lineage.pieces` and try the queries in `bigquery/queries.sql` (swap in your project id and a piece id from `bash run_demo.sh lineage list`).

---

## 4. Add your photo (1 min)

```bash
cp ~/Pictures/a-photo-you-took.jpg assets/my_photo.jpg
```

---

## 5. Guided run, offline first (free)

```bash
# Enter = run the step, s = skip, q = quit
bash run_demo.sh --offline --skip-bq
```

Placeholder images, same records, kept in a separate `lineage_rehearsal` folder so they don't mix with real pieces. Add `--notes` for a one-line note on what each step shows.

---

## 6. Guided run, live (about 15 cents)

```bash
bash run_demo.sh
```

The seven steps:

1. **Generate**: Gemini makes an image and its record prints.
2. **Approve**: adds your name as approver, as a new event. Nothing is edited.
3. **Remix**: repaints it using your photo, credits you as the photo's owner (CC BY 4.0).
4. **Trace** and **used-source**: the family tree, then "where did my photo end up?"
5. **Verify**: the real file matches; a copy with one pixel changed doesn't.
6. **BigQuery**: loads the records and runs the same trace as SQL (`--skip-bq` leaves it out).
7. **Show**: the full record of the first image.

Add `--hook-id PIECE_ID` to show a specific piece's record at the end, and `--no-open` to keep images from popping open.

---

## Commands one by one

The guided run is a wrapper around these. `source .venv/bin/activate` first, or prefix each with `bash run_demo.sh lineage` instead of `python lineage_demo.py`.

```bash
python lineage_demo.py generate --prompt-id miami_deco --open
python lineage_demo.py approve last-original --by "Your Name"
python lineage_demo.py remix last-original --prompt-id remix_palette --source assets/my_photo.jpg --owner "Your Name" --license "CC BY 4.0" --open
python lineage_demo.py trace last-remix
python lineage_demo.py used-source assets/my_photo.jpg
python lineage_demo.py verify last-remix
python lineage_demo.py push-bq
python lineage_demo.py bq-trace last-remix
python lineage_demo.py show last-original
```

Your own prompt instead of a sample: `--prompt "your words"`. The sample prompts are in `config/image_prompts.json`.

---

## Troubleshooting

| Problem | Do this |
|---|---|
| Network or Gemini fails | Add `--offline` to try the same flow with placeholder images |
| BigQuery sign-in expired | `gcloud auth application-default login`, or use `--skip-bq` |
| Image doesn't open | It's still saved: `python lineage_demo.py open last` |
| A step hangs | Ctrl+C, then rerun it, or rerun with `--offline` |

---

## Windows notes

`setup.sh` and `run_demo.sh` are for Mac and Linux. On Windows, install Python and the Google Cloud CLI from their sites, then:
`python -m venv .venv`, `.venv\Scripts\Activate.ps1`, `pip install -r requirements.txt`, and use `python guided_demo.py` and `python lineage_demo.py ...` directly.

| Mac / Linux | Windows (PowerShell) |
|---|---|
| `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| `cp a b` | `copy a b` |
| `bash run_demo.sh --offline --skip-bq` | `$env:LINEAGE_STORE="lineage_rehearsal"; python guided_demo.py --offline --skip-bq` |
| `python3` | `python` |
