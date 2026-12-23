#!/usr/bin/env python3
"""Compare the Android Flutter renderer with the vector PDF export."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

if len(sys.argv) != 5:
    raise SystemExit("usage: compare_pdf_render.py ORIGINAL PDF_RENDER DIFF METRICS")

original_path, pdf_path, diff_path, metrics_path = map(Path, sys.argv[1:])
original = Image.open(original_path).convert("RGB")
pdf = Image.open(pdf_path).convert("RGB")
original_size, pdf_size = original.size, pdf.size

# PDF page points are rendered at 96 dpi, the same logical-pixel basis as
# Flutter's Picture.toImage(). Normalize only raster dimensions, not content.
if pdf.size != original.size:
    pdf = pdf.resize(original.size, Image.Resampling.LANCZOS)

difference = ImageChops.difference(original, pdf)
gray = difference.convert("L")
stats = ImageStat.Stat(difference)
pixels = original.width * original.height
changed = sum(1 for value in gray.getdata() if value > 12)
metrics = {
    "original_size": list(original_size),
    "pdf_raster_size": list(pdf_size),
    "comparison_size": list(original_size),
    "pdf_was_resized": pdf_size != original_size,
    "mae_rgb": round(sum(stats.mean) / 3, 4),
    "rmse_rgb": round((sum(v * v for v in stats.rms) / 3) ** 0.5, 4),
    "pixels_over_delta_12": changed,
    "pixels_over_delta_12_percent": round(changed * 100 / pixels, 4),
}
# Amplify the absolute difference so misplaced text and geometry are visible.
diff = difference.point(lambda value: min(255, value * 4))
diff.save(diff_path)
metrics_path.write_text(json.dumps(metrics, indent=2) + "\n")
print(json.dumps(metrics, indent=2))
