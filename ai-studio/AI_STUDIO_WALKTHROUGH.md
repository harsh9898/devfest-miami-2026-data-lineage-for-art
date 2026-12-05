# The no-code version, in Google AI Studio

Five minutes in a browser with a Google account. You make one image, remix it with a photo of your own, and write each one's lineage record by hand. Doing it by hand twice is the quickest way to see why it has to be automatic, which is what `lineage_demo.py` does.

Screen names in AI Studio move around. If a button below has moved, look for the nearest match.

## Steps

1. Open Google AI Studio (aistudio.google.com) and sign in.
2. Start a new prompt and pick the Gemini image model. As of late 2026 that's Nano Banana 2 (`gemini-3.1-flash-image`); Nano Banana 2 Lite is cheaper and faster, Nano Banana Pro is for harder jobs.
3. Paste a prompt and run it. For example:
   > A pastel Art Deco hotel facade on Ocean Drive at blue hour, glowing neon sign that reads LINEAGE, long palm shadows across the stucco, painterly gouache texture, no people, square composition
4. Download the image and fill in a record for it (template below).
5. Click Get code (the code icon) and choose Python. That `generate_content` call is the same one `lineage_demo.py` makes. The script's only extra job is writing the record.
6. Upload a photo you took yourself, ask Gemini to repaint the first image using that photo's colors, and fill a second record. Set `parent_id` to the first piece and list your photo as a source with its owner and license.

## Record template

```
piece_id:        (make one up, e.g. miami-001)
created_at:      (date and time)
kind:            original | remix
prompt:
instruction:     (remixes only)
model:           (the model you picked)
parent_id:       (remixes only)
source_images:   (file name, owner, license, credit)
approved_by:     (your name, once you're happy with it)
watermark:       SynthID (Google adds it to images its models make)
```

Two images in, you'll notice it's slow and easy to skip a field. That's the case for logging it automatically at creation time.

## Costs

The Gemini API has no free tier for image models, so `lineage_demo.py` needs a paid-tier key or Vertex AI on a billed Google Cloud project (about 7 US cents per image). Whether AI Studio's own interface lets a free account make images can change; try it with yours.
