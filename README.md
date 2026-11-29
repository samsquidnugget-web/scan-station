# Scan Station

A home 3D-scanning setup. It turns iPhone photos into textured 3D models on a
Windows laptop, using COLMAP + OpenMVS (open source), with RealityScan as a
quality benchmark.

**Status:** Phase 2, Scan Station v0. The full pipeline (photos → COLMAP →
OpenMVS → textured OBJ/PLY/GLB → browser viewer) has run end to end on one
real object (a radio, 84 photos, about 2 hours on a GTX 1650 laptop). Scan
quality is still being worked on: the dark radio itself came out mostly
missing. The planned test objects haven't been scanned yet.

See [CLAUDE.md](CLAUDE.md) for the rules and decisions behind the project.
