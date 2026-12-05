#!/usr/bin/env python3
"""Make a QR code PNG for a link, for example your public kit download.

  pip install "qrcode[pil]"
  python tools/make_qr.py "https://drive.google.com/..." kit_qr.png
"""
import sys

try:
    import qrcode
except ImportError:
    sys.exit('Install it first: pip install "qrcode[pil]"')

if len(sys.argv) != 3:
    sys.exit("Usage: python tools/make_qr.py <url> <out.png>")
url, out = sys.argv[1], sys.argv[2]
qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=12, border=2)
qr.add_data(url)
qr.make(fit=True)
qr.make_image(fill_color="black", back_color="white").save(out)
print(f"Saved {out}. Scan it with your phone before you put it on a slide.")
