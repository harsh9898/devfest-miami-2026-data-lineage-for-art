#!/usr/bin/env python3
"""
Guided demo: runs the seven lineage steps in order, one at a time.

Before each step it prints the step's title, then waits:
  Enter = run it    s = skip    q = quit
The command and its output show as each step runs.

Piece ids are picked for you (`last-original`, `last-remix`), so there is
nothing to copy and paste.

  python guided_demo.py                   live: calls Gemini (needs a key or Vertex AI)
  python guided_demo.py --offline         placeholder images, no API, no cost
  python guided_demo.py --skip-bq         leave out the BigQuery step
  python guided_demo.py --hook-id abc123  piece whose record to show at the end
  python guided_demo.py --notes           also print a one-line note on what each step shows
"""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE / "lineage_demo.py"
PHOTO = HERE / "assets" / "my_photo.jpg"
OWNER = ""  # set from DEMO_OWNER in main()

BOLD, DIM, CYAN, YEL, GRN, RED, END = "\033[1m", "\033[2m", "\033[36m", "\033[33m", "\033[32m", "\033[31m", "\033[0m"
if os.name == "nt" and not os.environ.get("WT_SESSION"):
    BOLD = DIM = CYAN = YEL = GRN = RED = END = ""


def run(cmd: list[str], allow_fail: bool = False) -> int:
    shown = " ".join(shlex.quote(c) for c in cmd)
    print(f"\n{CYAN}$ python lineage_demo.py {shown}{END}\n", flush=True)
    rc = subprocess.call([sys.executable, str(DEMO), *cmd], cwd=HERE)
    if rc != 0 and not allow_fail:
        print(f"\n{RED}That step failed (exit {rc}). Press Enter to go on, or rerun it with --offline.{END}")
    return rc


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(HERE))
    except ValueError:
        return str(path)


def tamper_copy() -> Path:
    """Copy the newest remix and change one pixel, to show verify catching it."""
    from PIL import Image
    sys.path.insert(0, str(HERE))
    import lineage_demo as ld
    piece = ld.get_piece("last-remix")
    src = ld.STORE / piece["image_file"]
    out = ld.STORE / "edited_copy.png"
    with Image.open(src) as im:
        im = im.convert("RGB")
        r, g, b = im.getpixel((0, 0))
        im.putpixel((0, 0), ((r + 1) % 256, g, b))
        im.save(out)
    return out


def preflight(args) -> None:
    problems = []
    if not PHOTO.exists():
        problems.append(f"Put a photo you took yourself at {PHOTO.relative_to(HERE)} (the remix step uses it).")
    sys.path.insert(0, str(HERE))
    import lineage_demo  # noqa: F401  (loads .env into the environment)
    if os.environ.get("DEMO_OWNER", "Your Name") == "Your Name":
        problems.append("Set DEMO_OWNER=Your Name in .env. It is used as the approver and as the owner of your photo.")
    if not args.offline:
        vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true", "yes")
        sys.path.insert(0, str(HERE))
        import lineage_demo  # noqa: F401  (loads .env into the environment)
        vertex = vertex or os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("1", "true", "yes")
        if not vertex and not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
            problems.append("No Gemini access: set GEMINI_API_KEY, or Vertex AI variables, in .env (RUNBOOK step 2). Or add --offline.")
    if not args.skip_bq and not (args.project or os.environ.get("GOOGLE_CLOUD_PROJECT")):
        problems.append("No GOOGLE_CLOUD_PROJECT for the BigQuery step. Set it in .env, or add --skip-bq.")
    if problems:
        print(f"{RED}{BOLD}Not ready yet:{END}")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the lineage demo one step at a time.")
    ap.add_argument("--offline", action="store_true", help="placeholder images, no API calls")
    ap.add_argument("--skip-bq", action="store_true", help="leave out the BigQuery step")
    ap.add_argument("--project", help="Google Cloud project for BigQuery (else GOOGLE_CLOUD_PROJECT)")
    ap.add_argument("--hook-id", help="piece id whose record to show in the last step")
    ap.add_argument("--no-open", action="store_true", help="don't pop new images open in the viewer")
    ap.add_argument("--notes", action="store_true", help="print a one-line note on what each step shows")
    args = ap.parse_args()
    preflight(args)
    global OWNER
    OWNER = os.environ["DEMO_OWNER"]

    off = ["--offline"] if args.offline else []
    opn = [] if args.no_open else ["--open"]
    proj = ["--project", args.project] if args.project else []

    steps = [
        ("1. Generate an original",
         "One Gemini call. The only extra work is the receipt it prints.",
         lambda: run(["generate", "--prompt-id", "miami_deco", *off, *opn])),
        ("2. A human approves it",
         "The record is never edited. Approval is a new event, append-only, like a bank statement.",
         lambda: run(["approve", "last-original", "--by", OWNER, "--note", "Approved in the guided demo"])),
        ("3. Remix it with my own photo",
         "Your own photo goes in as a source. The remix refuses to run without an owner.",
         lambda: run(["remix", "last-original", "--prompt-id", "remix_palette",
                      "--source", str(PHOTO.relative_to(HERE)), "--owner", OWNER,
                      "--license", "CC BY 4.0", *off, *opn])),
        ("4. Trace it, and ask the artist's question",
         "Where did this come from, and where did my photo end up? One command each.",
         lambda: (run(["trace", "last-remix"]),
                  run(["used-source", str(PHOTO.relative_to(HERE))]))),
        ("5. Verify the fingerprint",
         "The real file matches. A copy with one pixel changed does not.",
         lambda: (run(["verify", "last-remix"]),
                  run(["verify", "last-remix", "--file", rel(tamper_copy())], allow_fail=True))),
    ]
    if not args.skip_bq:
        steps.append((
            "6. Same trace in BigQuery",
            "For a studio with a million pieces, the same question is one SQL query.",
            lambda: (run(["push-bq", *proj]), run(["bq-trace", "last-remix", *proj]))))
    reveal = args.hook_id or "last-original"
    steps.append((
        f"{len(steps) + 1}. The reveal",
        "The full record for the first image: prompt, model, approver, all of it.",
        lambda: (run(["show", reveal]), None if args.no_open else run(["open", reveal], allow_fail=True))))

    mode = "offline, placeholder images" if args.offline else "live"
    print(f"{BOLD}Data Lineage for Art: guided demo ({mode}){END}")
    print(f"{DIM}Enter = run   s = skip   q = quit{END}")
    for title, line, action in steps:
        print(f"\n{BOLD}{YEL}{'=' * 64}\n{title}{END}")
        if args.notes:
            print(f"{DIM}{line}{END}")
        try:
            choice = input(f"{DIM}[Enter/s/q] {END}").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if choice == "q":
            return
        if choice == "s":
            continue
        action()
    print(f"\n{BOLD}{GRN}Done. Every step is recorded in the lineage log; try: bash run_demo.sh lineage list{END}")


if __name__ == "__main__":
    main()
