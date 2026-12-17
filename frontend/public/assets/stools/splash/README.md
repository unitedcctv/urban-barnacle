# Splash stool image treatment

These files support the development proof only. Use the item colour picker
editor to prepare and publish real products; no static asset rebuild is needed.

The source is the user-supplied photograph, retained as `original.png`.
`top.png`, `body.png` and `pattern.png` are alpha masks in a shared 380 × 684
coordinate space. `shadows.png` and `highlights.png` contain neutral lighting;
`details.png` retains the printed top emblem.

Rebuild with Pillow installed:

```sh
python3 scripts/prepare-stool-photo.py frontend/public/assets/stools/splash/original.png
```

Run from the repository root. The script also writes a comparison proof to
`/tmp/stool-colour-proof.png`. Its geometry and pigment thresholds are specific
to this photograph; another design or camera angle needs its own treatment.

This is an approximate visualisation. Original pigment differences remain
visible as shading, especially when body and pattern use the same pale colour.
Fluorescence, translucency and reflective finishes cannot be reproduced
faithfully from this single photograph.
