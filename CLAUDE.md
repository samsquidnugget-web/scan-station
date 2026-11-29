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
| OpenMVS | v2.4.0, CUDA build (`OpenMVS_Windows_x64_CUDA.7z`, SHA-256 matched GitHub) | `C:\Tools\OpenMVS\*.exe` | 27 Nov 2026: InterfaceCOLMAP, DensifyPointCloud, ReconstructMesh, RefineMesh, TextureMesh all start; all needed DLLs present; log shows "CUDA device 0 initialized: NVIDIA GeForce GTX 1650". 29 Nov 2026: on a real scene, InterfaceCOLMAP works, but **DensifyPointCloud on the GPU fails with CUDA error 500** (built for sm_89 only; GTX 1650 is sm_75), so it runs on the CPU. ReconstructMesh and TextureMesh run on the GPU (see Phase 2 status). |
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

## Phase 2 status (updated 29 Nov 2026, 13:45)

**Where we are:** step 9 of the setup plan (build and test v0). **The whole
pipeline has now run end to end on a real object** (UHF radio, Draft
preset): photos → cameras → dense → mesh → refine → texture → OBJ / PLY /
GLB, shown in the browser viewer. **But the scan quality isn't good enough
yet:** the black radio is mostly missing from the model, and the carpet
around it is reconstructed. None of the three agreed test objects has been
scanned yet, so the Phase 2 "done" test is not met.

Setup plan: 1 GitHub ✔ · 2 repo + CLAUDE.md ✔ · 3 7-Zip ✔ · 4 COLMAP ✔ ·
5 OpenMVS ✔ (GPU dense doesn't work, see below) · 6 LocalSend ✔ ·
7 Python packages ✔ · 8 viewer packages ✔ · **9 build + test v0: pipeline
works; quality and test objects outstanding** · 10 RealityScan: not
started (needs the owner's Epic account).

### First scan: UHF radio (project `Scans/2026-11-29_radio`)
- Object: black plastic, thin aerial, glossy screen, on a patterned carpet.
  **Not one of the three agreed test objects.** It is a stress case (dark,
  thin, glossy).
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
| Dense point cloud (OpenMVS, GPU) | fails at once | ✖ CUDA error 500 (see below) |
| Dense point cloud (OpenMVS, **CPU** fallback) | **1 h 29 min 34 s** | ✔ 636,016 points (radio mostly missing) |
| Build mesh (OpenMVS, GPU) | 41 s | ✔ (GPU works for this step) |
| Refine mesh (OpenMVS, CPU) | 6 min 25 s | ✔ 134,710 faces |
| Texture (OpenMVS, GPU) | 1 min 16 s | ✔ after the seam-levelling fix below |
| Export OBJ / PLY / GLB | 7 s | ✔ |
| **Total** | **about 2 h 6 min** (plus 1 min 19 s photo check) | |

Result: 134,710 faces, 67,621 vertices, 2048x2048 texture, 84 photos
placed. Size 15.1 x 15.7 x 9.0 in arbitrary units (no scale yet). Exports:
`scene_texture.obj` (+ `.mtl` + texture JPG), `scene_texture.glb`,
`scene_texture.ply` (vertex colours). All three downloaded through the page
and reloaded correctly (29 Nov). Disk used by this one scan: **9.1 GB**,
mostly `work/dense` (5.3 GB) and `work/mvs` (2.8 GB).

### What worked
- LocalSend Media transfer, import, HEIC conversion, blur/exposure flags.
- COLMAP on the GPU (features, matching, and dense `patch_match_stereo`).
  Camera solve placed all 84 photos on the first try.
- One shared calibration per photo size (`single_camera_per_folder`).
- Resume from a step (used three times today: it skipped redoing the
  15-minute camera solve and the 90-minute dense step).
- Automatic GPU → CPU fallback for OpenMVS.
- Viewer: textured, shaded, wireframe and points views. Downloads work.
  A `../` path in a download URL is refused (404).
- **Windows notifications with sound** (`backend/scanstation/notify.py`):
  "Scan finished / failed: <name>" with the time and face count. Clicking it
  opens the scan. Verified: both the test notification and a real "Scan
  finished: radio" were delivered to Windows' notification centre. The
  owner hasn't yet confirmed seeing or hearing one. There's a **Test
  notification** button in the page header. Turn off with
  `SCANSTATION_NOTIFY=0`.
- Stale page fix: the page and API are sent with `Cache-Control: no-cache`.
  Verified: after a rebuild, a normal visit loaded the new version. A
  browser that cached the page *before* this fix needs one refresh (F5).

### What didn't work / problems found (and fixes)
- **OpenMVS v2.4.0 CUDA build has no GPU code for the GTX 1650.**
  `DensifyPointCloud.exe` contains GPU code only for `sm_89` (RTX 40
  series); the GTX 1650 is `sm_75`. COLMAP's files do include `sm_75`.
  Result: "CUDA error ... named symbol not found (code 500)". Dense runs on
  the CPU (90 min for 84 photos at Draft). OpenMVS mesh and texture steps
  *do* run on the GPU.
- **Export failed** at first ("PLY is unexpected length"). trimesh can't read
  OpenMVS's dense PLY, which stores a variable-length list of photos per
  point. Fixed with our own reader, `read_point_ply` in `pipeline.py`
  (1.8 s for 636,016 points).
- **Texture came out ~23 % black.** OpenMVS's seam levelling blacked out
  most texture patches, on GPU and CPU alike (global only: 24 %; local
  only: 17 %; both off: 0.5 %). Both are now **off** in `pipeline.py` until
  understood. Side effect: brightness steps between patches may show.
- **The radio itself is mostly missing** from the dense cloud. COLMAP's
  sparse cloud found it (3,008 dark points, 8.8 %), but OpenMVS dense kept
  only 1,761 dark points out of 636,016 (0.3 %). In the viewer it's a hole
  in the carpet. Expected for black, low-detail plastic (Phase 1 section 11).
- Viewer framed the model off-centre. Fixed (bounding box measured before
  the upright flip was applied).
- Camera solve is slow (15.5 min for 84 photos, CPU-bound incremental
  mapper).

### Experiment: COLMAP GPU dense instead of OpenMVS CPU dense (29 Nov)
Ran by hand on the radio (not part of the pipeline):
`colmap patch_match_stereo` (max_image_size 1600, geometric consistency) +
`stereo_fusion` on `work/dense`.
- It runs on the GTX 1650: 98-100 % GPU load, about 0.7-0.9 GB of video
  memory.
- Time: **1 h 20 min 52 s** depth maps + 1 min 10 s fusion = about 82 min,
  hardly faster than OpenMVS CPU (90 min). First pass about 24 s per photo;
  geometric pass about 42 s per photo.
- Points: 1,674,700 (2.6x OpenMVS). Dark points: 18,225 overall vs 1,761
  for OpenMVS (about 10x); in a box around the radio, 4,936 vs 1,442. So
  more of the radio survives, but it's still a small fraction. **Not
  checked visually**, and these counts are a rough measure.
- It used the GPU at 100 % for 80 minutes. While it ran, the owner's
  browser didn't show the model (probably fighting for the GPU). The page
  rendered fine in Claude's browser panel, which used the Intel graphics.
- Leftovers: `work/dense/stereo/` (COLMAP depth maps) and
  `work/dense/fused.ply`. A resume from "undistort" removes them. A resume
  from "interface" would let InterfaceCOLMAP read these depth maps (not
  tested).
- Conclusion so far: no speed win on this card at these settings. A possible
  quality win on dark surfaces. Not yet adopted into the pipeline.

### Next steps
1. **Owner:** confirm you saw and heard a Scan Station notification (use
   the **Test notification** button if needed).
2. **Scan the easy test object** (mug or shoe), at 1x, one resolution
   setting, 60-120 photos in 2-3 rings. This is the real Phase 2 check.
   Expect about 2 hours at Draft with the current CPU dense step.
3. Decide the dense engine using the mug: compare OpenMVS CPU and COLMAP
   GPU dense on the same photos (time and visual quality). If COLMAP is as
   good or better, add it as a pipeline option.
4. Look for an OpenMVS Windows CUDA build that includes `sm_75`, or build
   OpenMVS from source (needs Visual Studio Build Tools, several GB: ask
   the owner first).
5. ~~Add a "clean intermediates" button~~ Done 29 Nov: **Disk space → Clean
   intermediates** on each scan's page (`POST /api/projects/{id}/clean`).
   Deletes `work/dense` and `work/mvs`; keeps photos, converted photos,
   camera solve (`work/colmap`), models, exports, logs. Tested on a
   hard-linked copy of the radio: freed 8.5 GB (9.3 → 0.76 GB), model still
   showed and downloaded, resume limited to "undistort". Not yet tested: an
   actual resume from "undistort" after cleaning. The radio itself has
   **not** been cleaned (owner to decide).
6. Try COLMAP's `global_mapper` to cut the 15-minute camera solve.
7. Bracket (accuracy) needs a scale reference: ArUco scale bar or two-point
   scale in the viewer. Not built yet. Then the glossy or white item.
8. Install RealityScan (owner creates a free Epic account) and compare.
9. For dark objects like the radio: better light, a matte backdrop, and
   possibly a removable matte coating (Phase 1 section 11).

## Conventions

- Third-party engines (COLMAP, OpenMVS) are unzipped into `C:\Tools\`, not
  committed.
- Scan projects live in `Scans/` (git-ignored). Layout per scan:
  `project.json`, `photos/` (originals, never modified), `work/`, `models/`,
  `exports/`, `logs/`.
- Git commits use the GitHub noreply email, not a personal address.
