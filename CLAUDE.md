# Scan Station: instructions for Claude

A home 3D-scanning system. iPhone photos are processed on a Windows laptop with
proven reconstruction engines. We do **not** write our own photogrammetry engine.

This repo is **public**. Anything committed here can be seen by anyone.

## Working rules (from the owner, always apply)

1. **The owner is not an experienced developer.** For every install, explain:
   what it is, why it's needed, where to download it (official source), how to
   install it, and how to check it worked. **Wait for the owner to confirm**
   before moving on to the next install or step.
2. **Free options only.** Ask before anything that costs money.
3. **Never say something works until it has actually run on this laptop.** No
   hidden placeholders, stubs or fake data. If something is unfinished, say so
   plainly.
4. **No passwords, keys, tokens or personal data in the repo.** That includes
   photos (iPhone photos contain GPS location in their EXIF data), scan
   outputs, and `phase1.md.pdf`, which stays local only.
5. **Commit as we go**, with small, clear commits.

## Decisions recorded (27 Nov 2026, final)

From the approved Phase 1 technical investigation:

- **Architecture:** Python Scan Station (FastAPI backend) + local browser UI
  (Vite + TypeScript + Three.js). COLMAP 4.x + OpenMVS are the core engine. Each
  stage reads and writes plain files, so engines can be swapped.
- **RealityScan:** included as a benchmark / max-quality engine (free under
  US$1M revenue, proprietary, needs an Epic account).
- **Mac:** none to buy. iPhone app builds (Phase 4) run on free GitHub Actions
  macOS runners. Sideloadly installs them with a free Apple ID (7-day
  re-signing). Pay for the Apple Developer Program only if that gets annoying.
- **Code hosting:** public GitHub repo (unlimited free macOS builds).
- **PC:** laptop with plenty of free space. Run long jobs plugged in.
- **Test objects** (reused in every phase):
  - easy: a textured shoe or mug
  - accuracy: a metal bracket measured with calipers
  - stress: a glossy or plain-white item

Phase 2 decisions (27 Nov 2026):

- Meshroom is **skipped** for v0.
- Photos move from iPhone to laptop with **LocalSend** over Wi-Fi.
- `phase1.md.pdf` is kept **out** of the repo.
- **The phone is an iPhone 15 Pro Max** (confirmed by the owner and by photo
  EXIF). Phase 1 said iPhone 16 Pro Max; that was wrong. The 15 Pro Max also
  has LiDAR and an A17 Pro chip, so it meets every Phase 1 requirement.
- **Capture at 1x** (main camera, 24 mm equivalent) and move closer instead
  of zooming. Zoomed shots are cropped to 12 MP and make the camera lens
  harder for COLMAP to calibrate.

## Phase 2 goal: "Scan Station v0"

1. Import a folder of iPhone photos (HEIC is converted, blurry or badly exposed
   photos are flagged).
2. Run COLMAP 4.x (camera solving), then OpenMVS: densify, mesh, refine,
   texture.
3. Show the result in a local browser viewer (textured, wireframe and
   point-cloud views; orbit and zoom).
4. Export OBJ, PLY and GLB.
5. Run the same photos through RealityScan and compare.

**Done means:** all three test objects finish unattended, open in the viewer
and export. Processing times and measured-vs-caliper errors are recorded.

## Hardware and environment (checked 27 Nov 2026)

- Windows 11 Home laptop, Intel Iris Xe + **NVIDIA GTX 1650 4 GB** (CUDA
  compute 7.5), 32 GB RAM, ~166 GB free on C:.
- NVIDIA driver 580.97 (CUDA 13.0). Git 2.56.1. GitHub CLI 2.106.0.
- Python 3.12.3 (**use this one**, in a project virtual environment) and 3.13.5.
- Node.js 26.13.1, npm 11.20.0.
- 4 GB VRAM means dense depth maps must be downscaled (about 2,000-3,200 px on
  the long edge). Textures still use full-resolution photos.

## Installed tools (verified on this laptop)

| Tool | Version | Location | Verified |
|---|---|---|---|
| 7-Zip | 26.06 | `C:\Program Files\7-Zip\7z.exe` | runs (27 Nov 2026) |
| COLMAP | 4.2.1, CUDA build (`colmap-x64-windows-cuda.zip`, SHA-256 matched GitHub) | `C:\Tools\COLMAP\bin\colmap.exe` | 27 Nov 2026: GPU SIFT extraction + GPU matching ran on two synthetic images (~3,060 features each, 2,819 verified matches). Not yet run on real photos. |
| OpenMVS | v2.4.0, CUDA build (`OpenMVS_Windows_x64_CUDA.7z`, SHA-256 matched GitHub) | `C:\Tools\OpenMVS\*.exe` | 27 Nov 2026: InterfaceCOLMAP, DensifyPointCloud, ReconstructMesh, RefineMesh, TextureMesh all start; all needed DLLs present; log shows "CUDA device 0 initialized: NVIDIA GeForce GTX 1650". 29 Nov 2026: on a real scene, InterfaceCOLMAP works, but **DensifyPointCloud on the GPU fails with CUDA error 500**, so it runs on the CPU instead (see Phase 2 status). |
| NVIDIA CUDA Toolkit | 13.0 | `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0` | Was already installed; neither COLMAP nor OpenMVS depends on it. |
| Python packages | see `backend/requirements.txt` | `.venv\` (Python 3.12.3) | 27 Nov 2026: HEIC write+read, OpenCV blur score, trimesh OBJ/PLY/GLB export+reload all ran. |
| Viewer packages | three 0.187.0, vite 8.4.0, typescript 7.0.2 | `viewer\node_modules\` | 27 Nov 2026: vite and tsc run; three loads in Node and builds geometry. 0 npm vulnerabilities. |
| LocalSend | 1.19.0 (winget `LocalSend.LocalSend`, installer hash matched GitHub release) | `%LOCALAPPDATA%\Programs\LocalSend\localsend_app.exe` | 27 Nov 2026: app starts, listens on TCP/UDP 53317; Wi-Fi profile is Private; firewall inbound allow rules (TCP + UDP) limited to **Private** networks only, at the owner's request. 27 Nov 2026: iPhone-to-laptop transfer worked (file lands in `Downloads`, arrived intact), but the test image was a 1122x1402 PNG with no EXIF, not an original camera photo. Second test, a fresh Camera-app photo sent with Send → Media, arrived as the original HEIC with full EXIF (Make/Model, lens, focal length, exposure; 44 tags). So LocalSend's Media option keeps originals. |

Notes on tools:
- OpenMVS prints `--help` output to a `.log` file in the working folder,
  not to the console, and exits with code 1 for `--help`. That is normal.
- `RefineMesh` defaults to CPU (`--cuda-device -2`).
- Not installed on purpose (yet): pymeshlab, open3d, usd-core, pycolmap.
  Phase 1 lists them, but v0 doesn't need them. Add them when a feature needs
  them.

Recreate the Python environment:
`py -3.12 -m venv .venv` then
`.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`.
Recreate the viewer packages: `cd viewer` then `npm ci`.

Downloaded archives are kept in `C:\Tools\_downloads\` (outside the repo).

## Code layout and how to run (v0)

- `backend/scanstation/`: FastAPI app (`api.py`), project folders
  (`projects.py`), HEIC conversion + blur/exposure checks (`photos.py`), job
  runner and COLMAP/OpenMVS stages (`pipeline.py`), paths (`config.py`).
- `viewer/`: Vite + TypeScript + Three.js page (`src/main.ts` UI,
  `src/viewer3d.ts` 3D view). The backend serves the built `viewer/dist`.
- Start: `.\run.ps1` then open http://127.0.0.1:8000 (backend binds to
  127.0.0.1 only). For Claude: `.claude/launch.json` config `scanstation`.
- Pipeline: photo check (HEIC→upright landscape JPEG, EXIF kept, GPS
  dropped) → COLMAP feature_extractor / exhaustive_matcher / mapper /
  image_undistorter → OpenMVS InterfaceCOLMAP / DensifyPointCloud /
  ReconstructMesh / RefineMesh / TextureMesh (OBJ) → trimesh writes GLB and
  vertex-coloured PLY. Presets `draft` and `quality` are in `pipeline.py`.

- A failed or stopped run can **resume from a later step** (undistort onwards)
  from the page or `POST /api/projects/{id}/run` with `resume_from`.
  Earlier steps are reused, not redone.
- OpenMVS GPU steps automatically **re-run on the CPU** if the GPU run fails
  with a CUDA error. The step's detail and log say so.

## Phase 2 status (updated 29 Nov 2026, 10:27)

**Where we are:** step 9 of the setup plan (build and test v0). The first
real scan (a UHF radio) is part-way through. **v0 is not yet proven end to
end.** No model has been produced, viewed or exported yet.

Setup plan: 1 GitHub ✔ · 2 repo + CLAUDE.md ✔ · 3 7-Zip ✔ · 4 COLMAP ✔ ·
5 OpenMVS ✔ (GPU dense doesn't work, see below) · 6 LocalSend ✔ ·
7 Python packages ✔ · 8 viewer packages ✔ · **9 build + test v0: in
progress** · 10 RealityScan: not started (needs the owner's Epic account).

### First scan: UHF radio (project `Scans/2026-11-29_radio`)
- Object: black plastic, thin aerial, glossy screen, on a patterned carpet.
  **Not one of the three agreed test objects.** It is a stress case (dark,
  thin, glossy). The planned easy object (mug or shoe) hasn't been scanned
  yet.
- Photos: the owner put 88 files in `Scans/radio/photos` (git-ignored):
  87 HEIC + 1 MOV. The MOV is skipped automatically. Two photo sizes at the
  same 28 mm-equivalent framing: 44 at 5712x4284 (24 MP), 43 at 4032x3024
  (12 MP). The camera's resolution setting probably changed mid-shoot. Next
  time keep one setting for the whole set.
- Photo check: 87 converted, all well exposed (brightness 134-158). 3 flagged
  blurry and left out (IMG_1538, 1542, 1543; sharpness ~230 vs set median
  667). Visual check agrees they're softer.
- Run settings: Draft preset, flagged photos left out, so 84 photos.

| Step | Time (Draft, 84 photos) | Result |
|---|---|---|
| Photo check (87 photos) | 1 min 19 s | ✔ 3 flagged blurry |
| Find features (COLMAP, GPU) | 26 s | ✔ 2 camera calibrations (one per photo size) |
| Match photos (COLMAP, GPU, exhaustive) | 1 min 58 s | ✔ |
| Solve cameras (COLMAP mapper) | 15 min 29 s | ✔ **84 of 84 photos placed**, one model |
| Undistort images | 8 s | ✔ |
| Convert to OpenMVS | 1 s | ✔ 84 images, 34,307 sparse points |
| Dense point cloud (OpenMVS, GPU) | fails at once | ✖ `CUDA error ... named symbol not found (code 500)` |
| Dense point cloud (OpenMVS, CPU fallback) | running since 10:25 | ⏳ about 40-45 s per depth map so far (2 of 84 written at 10:26) |
| Mesh, refine, texture, export | not reached | - |

### What worked
- LocalSend Media transfer (original HEIC + EXIF), import, HEIC conversion,
  blur/exposure flags, thumbnails.
- COLMAP on the GPU (features + matching) and the camera solve: all 84 photos
  placed, on the first try.
- One shared calibration per photo size (`single_camera_per_folder`, with
  images hard-linked into `work/colmap/images/camN_WxH/`).
- Resume from a step (used here to restart at the dense step without
  redoing the 15-minute camera solve). The CPU fallback triggered correctly.

### What didn't work / problems found
- **OpenMVS v2.4.0 CUDA build: GPU dense matching fails on the GTX 1650**
  (compute 7.5) with CUDA error 500, "named symbol not found". The GPU starts,
  but the patch-match code isn't found for this card. Most likely the
  download wasn't built with code for this GPU generation (not yet
  confirmed). Dense now runs on the CPU, which is much slower.
- Camera solve is slow (15.5 min for 84 photos, CPU-bound incremental
  mapper).
- After an update the browser kept showing the old page (cached
  `index.html`). Fixed in code with a `no-cache` header on the page and API.
  **The fix isn't active or tested yet:** it needs a server restart after
  the current run.
- Owner's message gave the photo folder as `C:\ScanStation\scans\radio\photos`.
  It's actually `C:\Claude Code Stuff\ScanStation\Scans\radio\photos`.

### Next steps
1. Let the CPU dense step finish. Then mesh, refine (CPU), texture and export.
   Record their times here.
2. Check the result in the viewer (textured, shaded, wireframe, points) and
   that the OBJ / PLY / GLB downloads open. Only then call v0 working.
3. Restart the server and confirm the page no longer shows stale versions.
4. Fix GPU dense, then measure the difference. Options, in order:
   a) look for an OpenMVS Windows CUDA build that includes compute 7.5;
   b) use COLMAP's own GPU dense step (`patch_match_stereo`, which runs on
      this card) and feed its depth maps to OpenMVS;
   c) keep CPU dense if the times are acceptable.
5. Try COLMAP's `global_mapper` (GLOMAP) to cut the 15-minute camera solve.
6. Scan the agreed test objects: mug or shoe (easy), then the metal bracket
   (accuracy). The bracket needs a scale reference (ArUco scale bar or
   two-point scale in the viewer), which isn't built yet. Then the glossy or
   white item (stress).
7. Install RealityScan (owner creates a free Epic account) and run the same
   photos through it for comparison.

## Conventions

- Third-party engines (COLMAP, OpenMVS) are unzipped into `C:\Tools\`, not
  committed.
- Scan projects live in `Scans/` (git-ignored). Layout per scan:
  `project.json`, `photos/` (originals, never modified), `work/`, `models/`,
  `exports/`, `logs/`.
- Git commits use the GitHub noreply email, not a personal address.
