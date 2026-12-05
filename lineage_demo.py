#!/usr/bin/env python3
"""
Data Lineage for Art: a tiny provenance pipeline for AI-generated images.

Written by Harsh Kathiriya. First shown at DevFest Miami 2026.

Every image made through this script gets a lineage record: the prompt, the
model asked for, the model version the API says it used, any source images
with their owner and license, the parent piece for remixes, and the human who
approved it. Records go to an append-only JSONL log, and can be pushed to
BigQuery for SQL queries.

Commands (run `python lineage_demo.py -h` for details):
  generate     make a new piece from a prompt
  remix        make a new piece from an existing piece plus a source image
  approve      record a named human approval for a piece
  show         print the current record for a piece
  list         list all pieces
  trace        walk a piece back to its original through parent_id
  used-source  find every piece that used a given source image
  verify       re-hash an image file and compare it to its record
  push-bq      load all records into a BigQuery table
  bq-trace     run the recursive lineage query in BigQuery and print the SQL
  open         open a piece's image in your default image viewer

Anywhere a piece id is asked for you can also type `last` (newest piece),
`last-original` or `last-remix`, so you rarely need to copy an id.

Add --offline to generate/remix to make a placeholder image without calling
the API (for testing, or when the network is bad). Records still work the same way.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = Path(os.environ.get("LINEAGE_STORE", HERE / "lineage_store"))
IMAGES = STORE / "images"
LOG = STORE / "lineage.jsonl"
PROMPTS_FILE = HERE / "config" / "image_prompts.json"

# Default model: Nano Banana 2 (Gemini 3.1 Flash Image), per the Gemini API
# image generation docs as of Nov 2026. Override with GEMINI_IMAGE_MODEL or
# --model. Model names change; check the current list in Google AI Studio.


def _load_dotenv(path: Path) -> None:
    """Read KEY=value lines from .env next to this script (no extra package).
    Values already set in the shell win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and "paste-your" not in value and "your-" not in value:
            os.environ.setdefault(key, value)


_load_dotenv(HERE / ".env")
DEFAULT_MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")


# ---------------------------------------------------------------- helpers ---

def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def short(h: str | None, n: int = 12) -> str:
    return (h or "")[:n]


def append_event(event: dict) -> None:
    """The log is append-only: we never rewrite a line, we only add events."""
    STORE.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def read_events() -> list[dict]:
    if not LOG.exists():
        return []
    with open(LOG, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def current_pieces() -> dict[str, dict]:
    """Fold the event log into one current record per piece."""
    pieces: dict[str, dict] = {}
    for ev in read_events():
        if ev["event"] == "generated":
            rec = dict(ev["record"])
            rec.setdefault("approved_by", None)
            rec.setdefault("approved_at", None)
            rec.setdefault("approval_note", None)
            pieces[rec["piece_id"]] = rec
        elif ev["event"] == "approved" and ev["piece_id"] in pieces:
            p = pieces[ev["piece_id"]]
            p["approved_by"] = ev["approved_by"]
            p["approved_at"] = ev["approved_at"]
            p["approval_note"] = ev.get("note")
    return pieces


def get_piece(piece_id: str) -> dict:
    pieces = current_pieces()
    alias = piece_id.lower()
    if alias in ("last", "last-original", "last-remix"):
        ordered = sorted(pieces.values(), key=lambda p: p["created_at"])
        if alias != "last":
            ordered = [p for p in ordered if p["kind"] == alias.split("-", 1)[1]]
        if not ordered:
            sys.exit(f"No piece yet for '{piece_id}'. Run generate first.")
        return ordered[-1]
    matches = [p for pid, p in pieces.items() if pid.startswith(piece_id)]
    if not matches:
        sys.exit(f"No piece found with id starting '{piece_id}'.")
    if len(matches) > 1:
        sys.exit(f"'{piece_id}' matches {len(matches)} pieces; use more characters.")
    return matches[0]


def load_prompt(prompt: str | None, prompt_id: str | None) -> str:
    if prompt:
        return prompt
    if prompt_id:
        prompts = json.loads(PROMPTS_FILE.read_text(encoding="utf-8"))
        if prompt_id not in prompts:
            sys.exit(f"Unknown prompt id '{prompt_id}'. Options: {', '.join(prompts)}")
        return prompts[prompt_id]
    sys.exit("Give --prompt or --prompt-id.")


def print_record(rec: dict) -> None:
    print(json.dumps(rec, indent=2, ensure_ascii=False))


# ------------------------------------------------------------- generation ---

def gemini_generate(model: str, contents: list, aspect_ratio: str | None):
    """Call the Gemini API and return (PIL image, model_version, response_id, usage)."""
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        sys.exit("google-genai is not installed. Run: pip install -r requirements.txt")
    use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true", "yes")
    if use_vertex:
        if not os.environ.get("GOOGLE_CLOUD_PROJECT"):
            sys.exit("Vertex AI mode is on: also set GOOGLE_CLOUD_PROJECT (and GOOGLE_CLOUD_LOCATION=global).")
        os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")
    elif not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        sys.exit("No Gemini access set up. Either set GEMINI_API_KEY (a paid-tier key from Google AI Studio),\n"
                 "or use your Google Cloud project: GOOGLE_GENAI_USE_VERTEXAI=true and GOOGLE_CLOUD_PROJECT=...\n"
                 "Or add --offline to rehearse without the API. See RUNBOOK.md, step 2.")

    client = genai.Client()
    config_kwargs = {"response_modalities": ["TEXT", "IMAGE"]}
    if aspect_ratio:
        config_kwargs["image_config"] = types.ImageConfig(aspect_ratio=aspect_ratio)
    try:
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(**config_kwargs),
        )
    except Exception as exc:  # network, key, quota or model-name problems
        msg = str(exc)
        hint = "Check your key and model name, or rerun with --offline."
        if "DefaultCredentials" in type(exc).__name__ or "default credentials" in msg.lower():
            hint = "Vertex AI needs you signed in: run  gcloud auth application-default login"
        elif "404" in msg or "NOT_FOUND" in msg:
            hint = ("That model name isn't available here. Try GEMINI_IMAGE_MODEL=gemini-3.1-flash-image-preview "
                    "in .env, or check the model list in AI Studio / Vertex AI Model Garden.")
        elif "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            hint = "Quota or free tier limit. Image models need billing: a paid-tier key, or Vertex AI on your project."
        elif "403" in msg or "PERMISSION_DENIED" in msg:
            hint = "Permission denied. On Vertex AI, enable the Vertex AI API on your project (RUNBOOK step 2B)."
        sys.exit(f"Gemini API call failed ({type(exc).__name__}): {msg[:300]}\n{hint}")
    image = None
    text_bits = []
    for part in response.parts or []:
        if part.inline_data is not None and image is None:
            image = part.as_image()
        elif part.text:
            text_bits.append(part.text)
    if image is None:
        sys.exit("The model returned no image. Text it sent back: " + " ".join(text_bits)[:500])
    usage = None
    if response.usage_metadata is not None:
        usage = {
            "prompt_tokens": response.usage_metadata.prompt_token_count,
            "output_tokens": response.usage_metadata.candidates_token_count,
            "total_tokens": response.usage_metadata.total_token_count,
        }
    return image, response.model_version, response.response_id, usage


def offline_image(label: str):
    """A placeholder image so the lineage steps can be rehearsed with no network."""
    from PIL import Image, ImageDraw

    w, h = 768, 768
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (255 - y // 4, 120 + x // 8, 180 + y // 12)
    d = ImageDraw.Draw(img)
    d.rectangle([24, 24, w - 24, h - 24], outline=(255, 255, 255), width=4)
    words, line, lines = label.split(), "", []
    for word in words:
        if len(line) + len(word) > 38:
            lines.append(line)
            line = ""
        line += word + " "
    lines.append(line)
    y = 60
    d.text((48, y), "OFFLINE PLACEHOLDER", fill=(255, 255, 255))
    for ln in lines[:20]:
        y += 26
        d.text((48, y), ln.strip(), fill=(20, 20, 40))
    return img


def save_piece(image, piece_id: str) -> Path:
    IMAGES.mkdir(parents=True, exist_ok=True)
    path = IMAGES / f"{piece_id}.png"
    image.save(path)
    return path


def make_record(*, kind, prompt, instruction, model, model_version, response_id,
                usage, parent_id, sources, image_path, offline) -> dict:
    from PIL import Image

    with Image.open(image_path) as im:
        width, height = im.size
    return {
        "piece_id": image_path.stem,
        "run_id": uuid.uuid4().hex[:12],
        "created_at": now_iso(),
        "kind": kind,
        "prompt": prompt,
        "instruction": instruction,
        "model_requested": None if offline else model,
        "model_version": "offline-placeholder" if offline else model_version,
        "response_id": response_id,
        "generator": "offline-placeholder" if offline else "gemini-api",
        "parent_id": parent_id,
        "source_images": sources,
        "image_file": str(image_path.relative_to(STORE)),
        "sha256": sha256_file(image_path),
        "mime_type": "image/png",
        "width": width,
        "height": height,
        "watermark": "none (offline placeholder)" if offline
        else "SynthID (Gemini API docs state all generated images include one)",
        "usage": usage,
    }


# --------------------------------------------------------------- commands ---

def cmd_generate(args) -> None:
    prompt = load_prompt(args.prompt, args.prompt_id)
    piece_id = uuid.uuid4().hex[:10]
    if args.offline:
        image, version, resp_id, usage = offline_image(prompt), None, None, None
    else:
        image, version, resp_id, usage = gemini_generate(args.model, [prompt], args.aspect)
    path = save_piece(image, piece_id)
    rec = make_record(kind="original", prompt=prompt, instruction=None, model=args.model,
                      model_version=version, response_id=resp_id, usage=usage,
                      parent_id=None, sources=[], image_path=path, offline=args.offline)
    append_event({"event": "generated", "at": rec["created_at"], "record": rec})
    print(f"Created piece {piece_id}  ->  {path}")
    print_record(rec)
    if args.open:
        open_file(path)


def cmd_remix(args) -> None:
    from PIL import Image

    parent = get_piece(args.parent_id)
    parent_path = STORE / parent["image_file"]
    instruction = load_prompt(args.instruction, args.prompt_id)

    sources = []
    contents: list = [instruction, Image.open(parent_path)]
    for src in args.source or []:
        sp = Path(src)
        if not sp.exists():
            sys.exit(f"Source image not found: {sp}")
        sources.append({
            "file_name": sp.name,
            "sha256": sha256_file(sp),
            "owner": args.owner,
            "license": args.license,
            "credit": args.credit or args.owner,
        })
        contents.append(Image.open(sp))
    if sources and not args.owner:
        sys.exit("Every source image needs an owner: add --owner NAME (and --license).")

    piece_id = uuid.uuid4().hex[:10]
    if args.offline:
        image, version, resp_id, usage = offline_image("REMIX of " + parent["piece_id"] + ": " + instruction), None, None, None
    else:
        image, version, resp_id, usage = gemini_generate(args.model, contents, args.aspect)
    path = save_piece(image, piece_id)
    rec = make_record(kind="remix", prompt=parent["prompt"], instruction=instruction,
                      model=args.model, model_version=version, response_id=resp_id,
                      usage=usage, parent_id=parent["piece_id"], sources=sources,
                      image_path=path, offline=args.offline)
    append_event({"event": "generated", "at": rec["created_at"], "record": rec})
    print(f"Created remix {piece_id} (parent {parent['piece_id']})  ->  {path}")
    print_record(rec)
    if args.open:
        open_file(path)


def cmd_approve(args) -> None:
    piece = get_piece(args.piece_id)
    if piece.get("approved_by"):
        print(f"Note: already approved by {piece['approved_by']}; adding a new approval event.")
    ev = {"event": "approved", "piece_id": piece["piece_id"], "approved_by": args.by,
          "approved_at": now_iso(), "note": args.note}
    append_event(ev)
    print_record(get_piece(piece["piece_id"]))


def open_file(path: Path) -> None:
    """Open an image in the default viewer (Preview on Mac, Photos on Windows)."""
    import subprocess
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        elif os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        print(f"(Could not open the image automatically: {exc}. It is at {path})")


def cmd_open(args) -> None:
    piece = get_piece(args.piece_id)
    path = STORE / piece["image_file"]
    print(f"Opening {piece['piece_id']} ({piece['kind']}): {path}")
    open_file(path)


def cmd_show(args) -> None:
    print_record(get_piece(args.piece_id))


def cmd_list(args) -> None:
    pieces = sorted(current_pieces().values(), key=lambda p: p["created_at"])
    if not pieces:
        print("No pieces yet. Try: python lineage_demo.py generate --prompt-id miami_deco")
        return
    print(f"{'piece_id':<11} {'kind':<9} {'parent':<11} {'approved_by':<20} {'model_version':<26} prompt")
    for p in pieces:
        print(f"{p['piece_id']:<11} {p['kind']:<9} {(p['parent_id'] or '-'):<11} "
              f"{(p['approved_by'] or 'NOT APPROVED'):<20} {str(p['model_version'])[:25]:<26} "
              f"{(p['instruction'] or p['prompt'])[:50]}")


def cmd_trace(args) -> None:
    pieces = current_pieces()
    piece = get_piece(args.piece_id)
    chain = []
    seen = set()
    while piece and piece["piece_id"] not in seen:
        seen.add(piece["piece_id"])
        chain.append(piece)
        piece = pieces.get(piece["parent_id"]) if piece["parent_id"] else None
    print(f"Lineage of {chain[0]['piece_id']} ({len(chain)} step{'s' if len(chain) != 1 else ''}, newest first):\n")
    for depth, p in enumerate(chain):
        pad = "    " * depth
        arrow = "" if depth == 0 else "^-- made from "
        print(f"{pad}{arrow}[{p['piece_id']}] {p['kind']}  model={p['model_version']}")
        print(f"{pad}    what: {(p['instruction'] or p['prompt'])[:70]}")
        print(f"{pad}    approved by: {p['approved_by'] or 'NOT APPROVED'}")
        for s in p["source_images"]:
            print(f"{pad}    source: {s['file_name']} by {s['owner']} ({s['license']}) sha256 {short(s['sha256'])}")
    print("\nMermaid (paste into any Mermaid viewer to draw the graph):")
    print("graph BT")
    for p in chain:
        if p["parent_id"]:
            print(f"  {p['piece_id']} -->|remix of| {p['parent_id']}")
        for s in p["source_images"]:
            print(f"  src_{short(s['sha256'], 8)}[\"{s['file_name']} / {s['owner']}\"] -->|source for| {p['piece_id']}")


def cmd_used_source(args) -> None:
    target = args.source
    p = Path(target)
    digest = sha256_file(p) if p.exists() else target.lower()
    hits = [x for x in current_pieces().values()
            if any(s["sha256"].startswith(digest) for s in x["source_images"])]
    print(f"Pieces that used source sha256 {short(digest)}: {len(hits)}")
    for h in hits:
        owners = ", ".join(sorted({s['owner'] for s in h['source_images'] if s['sha256'].startswith(digest)}))
        print(f"  {h['piece_id']}  credit: {owners}  approved_by: {h['approved_by'] or 'NOT APPROVED'}")


def cmd_verify(args) -> None:
    piece = get_piece(args.piece_id)
    path = Path(args.file) if args.file else STORE / piece["image_file"]
    actual = sha256_file(path)
    ok = actual == piece["sha256"]
    print(f"Record sha256: {short(piece['sha256'], 16)}")
    print(f"File   sha256: {short(actual, 16)}  ({path.name})")
    print("MATCH: this is the exact file the record describes." if ok
          else "MISMATCH: this file was changed after it was recorded.")
    sys.exit(0 if ok else 1)


def bq_client(bigquery, project):
    try:
        return bigquery.Client(project=project)
    except Exception as exc:
        if "credentials" in str(exc).lower():
            sys.exit("BigQuery needs you signed in. Run:  gcloud auth application-default login")
        raise


def cmd_push_bq(args) -> None:
    try:
        from google.cloud import bigquery
    except ImportError:
        sys.exit("google-cloud-bigquery is not installed. Run: pip install -r requirements.txt")
    project = args.project or os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        sys.exit("Give --project or set GOOGLE_CLOUD_PROJECT.")
    rows = []
    for p in current_pieces().values():
        row = {k: p.get(k) for k in (
            "piece_id", "run_id", "created_at", "kind", "prompt", "instruction",
            "model_requested", "model_version", "response_id", "generator", "parent_id",
            "image_file", "sha256", "mime_type", "width", "height", "watermark",
            "approved_by", "approved_at", "approval_note")}
        row["source_images"] = p.get("source_images") or []
        rows.append(row)
    client = bq_client(bigquery, project)
    dataset_ref = bigquery.Dataset(f"{project}.{args.dataset}")
    dataset_ref.location = args.location
    client.create_dataset(dataset_ref, exists_ok=True)
    S = bigquery.SchemaField
    schema = [
        S("piece_id", "STRING", "REQUIRED"), S("run_id", "STRING"), S("created_at", "TIMESTAMP"),
        S("kind", "STRING"), S("prompt", "STRING"), S("instruction", "STRING"),
        S("model_requested", "STRING"), S("model_version", "STRING"), S("response_id", "STRING"),
        S("generator", "STRING"), S("parent_id", "STRING"), S("image_file", "STRING"),
        S("sha256", "STRING"), S("mime_type", "STRING"), S("width", "INT64"), S("height", "INT64"),
        S("watermark", "STRING"), S("approved_by", "STRING"), S("approved_at", "TIMESTAMP"),
        S("approval_note", "STRING"),
        S("source_images", "RECORD", "REPEATED", fields=[
            S("file_name", "STRING"), S("sha256", "STRING"), S("owner", "STRING"),
            S("license", "STRING"), S("credit", "STRING")]),
    ]
    table_id = f"{project}.{args.dataset}.{args.table}"
    job_config = bigquery.LoadJobConfig(
        schema=schema, write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE)
    job = client.load_table_from_json(rows, table_id, job_config=job_config)
    job.result()
    print(f"Loaded {len(rows)} pieces into {table_id}. Queries are in bigquery/queries.sql.")


BQ_TRACE_SQL = """WITH RECURSIVE chain AS (
  SELECT piece_id, parent_id, kind, COALESCE(instruction, prompt) AS what,
         model_version, approved_by, 0 AS depth
  FROM `{table}`
  WHERE piece_id = @piece_id
  UNION ALL
  SELECT p.piece_id, p.parent_id, p.kind, COALESCE(p.instruction, p.prompt),
         p.model_version, p.approved_by, c.depth + 1
  FROM `{table}` AS p
  JOIN chain AS c ON p.piece_id = c.parent_id
)
SELECT depth, piece_id, kind, what, model_version, approved_by
FROM chain
ORDER BY depth"""


def cmd_bq_trace(args) -> None:
    try:
        from google.cloud import bigquery
    except ImportError:
        sys.exit("google-cloud-bigquery is not installed. Run: pip install -r requirements.txt")
    project = args.project or os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        sys.exit("Give --project or set GOOGLE_CLOUD_PROJECT.")
    piece = get_piece(args.piece_id)
    table = f"{project}.{args.dataset}.{args.table}"
    sql = BQ_TRACE_SQL.format(table=table)
    print("SQL sent to BigQuery:\n")
    print(sql.replace("@piece_id", f"'{piece['piece_id']}'"))
    print()
    client = bq_client(bigquery, project)
    job = client.query(sql, job_config=bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("piece_id", "STRING", piece["piece_id"])]),
        location=args.location)
    rows = list(job.result())
    print(f"{'depth':<6} {'piece_id':<11} {'kind':<9} {'approved_by':<20} what")
    for r in rows:
        print(f"{r.depth:<6} {r.piece_id:<11} {r.kind:<9} {(r.approved_by or 'NOT APPROVED'):<20} {str(r.what)[:60]}")
    if not rows:
        print("No rows. Did you run push-bq after making this piece?")


# ------------------------------------------------------------------- main ---

def main() -> None:
    ap = argparse.ArgumentParser(description="Lineage records for AI-generated art (DevFest Miami 2026).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def gen_opts(p):
        p.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini image model (default {DEFAULT_MODEL})")
        p.add_argument("--aspect", default=None, help="aspect ratio, for example 1:1, 16:9, 3:4")
        p.add_argument("--offline", action="store_true", help="placeholder image, no API call")
        p.add_argument("--open", action="store_true", help="open the new image in your image viewer")

    g = sub.add_parser("generate", help="make a new piece from a prompt")
    g.add_argument("--prompt")
    g.add_argument("--prompt-id", help="a key from config/image_prompts.json")
    gen_opts(g)
    g.set_defaults(func=cmd_generate)

    r = sub.add_parser("remix", help="make a new piece from an existing piece plus source images")
    r.add_argument("parent_id")
    r.add_argument("--instruction", help="what to change")
    r.add_argument("--prompt-id", help="a key from config/image_prompts.json to use as the instruction")
    r.add_argument("--source", action="append", help="a source image you own (repeatable)")
    r.add_argument("--owner", help="who owns the source image(s)")
    r.add_argument("--license", default="All rights reserved", help="license of the source image(s)")
    r.add_argument("--credit", help="credit line, defaults to the owner")
    gen_opts(r)
    r.set_defaults(func=cmd_remix)

    a = sub.add_parser("approve", help="record a named human approval")
    a.add_argument("piece_id")
    a.add_argument("--by", required=True)
    a.add_argument("--note")
    a.set_defaults(func=cmd_approve)

    s = sub.add_parser("show", help="print a piece's record")
    s.add_argument("piece_id")
    s.set_defaults(func=cmd_show)

    l = sub.add_parser("list", help="list all pieces")
    l.set_defaults(func=cmd_list)

    t = sub.add_parser("trace", help="walk a piece back to its original")
    t.add_argument("piece_id")
    t.set_defaults(func=cmd_trace)

    u = sub.add_parser("used-source", help="find pieces that used a source image (path or sha256 prefix)")
    u.add_argument("source")
    u.set_defaults(func=cmd_used_source)

    v = sub.add_parser("verify", help="check an image file against its record")
    v.add_argument("piece_id")
    v.add_argument("--file", help="a file to check instead of the stored one")
    v.set_defaults(func=cmd_verify)

    b = sub.add_parser("push-bq", help="load all records into BigQuery")
    b.add_argument("--project")
    b.add_argument("--dataset", default="art_lineage")
    b.add_argument("--table", default="pieces")
    b.add_argument("--location", default="US")
    b.set_defaults(func=cmd_push_bq)

    bt = sub.add_parser("bq-trace", help="run the recursive lineage query in BigQuery")
    bt.add_argument("piece_id")
    bt.add_argument("--project")
    bt.add_argument("--dataset", default="art_lineage")
    bt.add_argument("--table", default="pieces")
    bt.add_argument("--location", default="US")
    bt.set_defaults(func=cmd_bq_trace)

    o = sub.add_parser("open", help="open a piece's image in your default viewer")
    o.add_argument("piece_id")
    o.set_defaults(func=cmd_open)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
