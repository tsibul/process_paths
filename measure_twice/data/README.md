# Data files

## Inter font

`Inter-Regular.ttf`, `Inter-SemiBold.ttf` and `Inter-Bold.ttf` are the static weights
400, 600 and 700 of Inter (SIL OFL, `OFL.txt`) with Latin, Cyrillic and Greek. Qt cannot choose
a weight inside a variable font, so they are cut out of the variable file
`InterVariable-subset.woff2` (taken from `ui/web/pwa/` of VATelse) with fontTools, saved as `.ttf` (the Qt of Windows does not load `.woff2`), which is
not a dependency of the project:

```bash
uvx --with brotli --from fonttools python tools/inter_instances.py InterVariable-subset.woff2
```

The script `tools/inter_instances.py` writes the three files here.
