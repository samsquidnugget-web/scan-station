"""Background jobs: photo checks, and COLMAP -> OpenMVS reconstruction.

Only one job runs at a time, because they all share the 4 GB GPU.
"""
import os
import shutil
import struct
import subprocess
import threading
import time
import traceback
from pathlib import Path

import numpy as np
import trimesh

from . import notify
from . import photos as photomod
from . import projects
from .config import COLMAP_EXE, openmvs

# Settings tuned for a 4 GB GTX 1650 (see CLAUDE.md, Phase 1 section 5).
PRESETS = {
    "draft": {
        "label": "Draft (faster, lower detail)",
        "sift_max_image_size": 2000,
        "undistort_max_image_size": 3000,
        "densify_resolution_level": 1,
        "densify_max_resolution": 1600,
        "refine_resolution_level": 2,
        "refine_scales": 1,
        "texture_resolution_level": 1,
    },
    "quality": {
        "label": "Quality (slower, more detail)",
        "sift_max_image_size": 3200,
        "undistort_max_image_size": -1,     # keep full resolution for textures
        "densify_resolution_level": 1,
        "densify_max_resolution": 2560,
        "refine_resolution_level": 1,
        "refine_scales": 2,
        "texture_resolution_level": 0,
    },
}

RECON_STAGES = [
    ("features", "Find features (COLMAP, GPU)"),
    ("matching", "Match photos (COLMAP, GPU)"),
    ("mapping", "Solve cameras (COLMAP)"),
    ("undistort", "Undistort images (COLMAP)"),
    ("interface", "Convert to OpenMVS"),
    ("densify", "Dense point cloud (OpenMVS, GPU)"),
    ("mesh", "Build mesh (OpenMVS)"),
    ("refine", "Refine mesh (OpenMVS)"),
    ("texture", "Texture mesh (OpenMVS)"),
    ("export", "Export OBJ / PLY / GLB"),
]

MAX_VIEWER_POINTS = 2_000_000

# Files in work/mvs each stage writes (removed when resuming from that stage).
STAGE_OUTPUT_PREFIX = {"interface": "scene.", "densify": "scene_dense", "mesh": "scene_mesh",
                       "refine": "scene_refine", "texture": "scene_texture"}
# Stages a run can restart from (everything before them must already be done).
RESUMABLE = ("undistort", "interface", "densify", "mesh", "refine", "texture", "export")
CREATE_NO_WINDOW = 0x08000000


class Cancelled(Exception):
    pass


class StageFailed(Exception):
    pass


class JobRunner:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()
        self.current: str | None = None   # project id

    # ---------- public ----------
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start_check(self, pid: str) -> None:
        self._start(pid, "check", self._run_check, {})

    def start_reconstruction(self, pid: str, preset: str, exclude_flagged: bool,
                             resume_from: str | None = None) -> None:
        if preset not in PRESETS:
            raise ValueError(f"Unknown preset {preset!r}")
        p = projects.load(pid)
        if not all("sharpness" in ph for ph in p["photos"]):
            raise ValueError("Photo checks haven't finished for this project yet.")
        carry = None
        if resume_from:
            if resume_from not in RESUMABLE:
                raise ValueError(f"Can't resume from {resume_from!r}; choose one of {', '.join(RESUMABLE)}.")
            job = p.get("job") or {}
            if job.get("kind") != "reconstruct":
                raise ValueError("No earlier reconstruction to resume.")
            order = [k for k, _ in RECON_STAGES]
            before = order[:order.index(resume_from)]
            prev = {s["key"]: s for s in job["stages"]}
            not_done = [k for k in before if prev.get(k, {}).get("status") not in ("done", "reused")]
            if not_done:
                raise ValueError(f"Can't resume from {resume_from!r}: earlier stage(s) "
                                 f"{', '.join(not_done)} didn't finish.")
            if p.get("cleaned") and resume_from != "undistort":
                raise ValueError("This scan's working files were cleaned, so it can only resume "
                                 "from 'undistort' (the camera solve is kept).")
            # The photo set is fixed by the camera solve, so keep that run's choice.
            exclude_flagged = job["options"].get("exclude_flagged", exclude_flagged)
            carry = {k: {**prev[k], "status": "reused"} for k in before}
        self._start(pid, "reconstruct", self._run_reconstruction,
                    {"preset": preset, "exclude_flagged": exclude_flagged, "resume_from": resume_from},
                    carry)

    def cancel(self, pid: str) -> bool:
        if self.current != pid or not self.busy():
            return False
        self._cancel.set()
        proc = self._proc
        if proc and proc.poll() is None:
            # Kill the whole process tree (OpenMVS/COLMAP may use helpers).
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        return True

    # ---------- internals ----------
    def _start(self, pid, kind, fn, opts, carry: dict | None = None) -> None:
        with self._lock:
            if self.busy():
                raise RuntimeError(f"Another job is running (project {self.current}). "
                                   "Only one job runs at a time because they share the GPU.")
            self._cancel.clear()
            self.current = pid
            stages = ([("check", "Convert and check photos")] if kind == "check" else RECON_STAGES)

            def init(p):
                p["job"] = {
                    "kind": kind, "status": "running", "started": projects.now(),
                    "finished": None, "error": None, "options": opts,
                    "stages": [(carry or {}).get(k) or
                               {"key": k, "label": lbl, "status": "pending", "seconds": None,
                                "detail": None} for k, lbl in stages],
                }
                p["status"] = "checking" if kind == "check" else "running"
            projects.update(pid, init)
            self._thread = threading.Thread(target=self._wrap, args=(pid, kind, fn, opts),
                                            daemon=True)
            self._thread.start()

    def _wrap(self, pid, kind, fn, opts) -> None:
        t0 = time.time()
        status, error = "done", None
        try:
            fn(pid, **opts)
        except Cancelled:
            status, error = "cancelled", "Cancelled by user."
        except StageFailed as e:
            status, error = "failed", str(e)
        except Exception as e:  # noqa: BLE001 - report everything to the UI
            status, error = "failed", f"{type(e).__name__}: {e}"
            log = projects.project_dir(pid) / "logs" / "error.log"
            log.write_text(traceback.format_exc(), "utf-8")
        total = round(time.time() - t0, 1)

        def fin(p):
            j = p["job"]
            j.update(status=status, error=error, finished=projects.now(), seconds=total)
            for s in j["stages"]:
                if s["status"] == "running":
                    s["status"] = "failed" if status == "failed" else status
            if kind == "check":
                p["status"] = "checked" if status == "done" else "check " + status
            else:
                p["status"] = "reconstructed" if status == "done" else status
                p["history"].append({
                    "preset": opts.get("preset"), "started": j["started"], "status": status,
                    "seconds": total, "error": error,
                    "stages": {s["key"]: s["seconds"] for s in j["stages"]},
                    "result": p.get("result") if status == "done" else None,
                })
        p = projects.update(pid, fin)
        self._proc = None
        self.current = None
        self._notify(p, kind, status, error, total)

    @staticmethod
    def _notify(p: dict, kind: str, status: str, error: str | None, total: float) -> None:
        """Windows notification when a scan finishes or fails (not when cancelled)."""
        if not notify.enabled() or status not in ("done", "failed"):
            return
        if kind == "check" and status == "done":
            return  # photo checks are quick; only a failure is worth a popup
        mins = f"{total / 60:.0f} min" if total >= 90 else f"{total:.0f} s"
        what = "Photo check" if kind == "check" else "Scan"
        resumed = (p.get("job") or {}).get("options", {}).get("resume_from")
        if resumed:
            all_secs = sum(s.get("seconds") or 0 for s in p["job"]["stages"])
            whole = f"{all_secs / 60:.0f} min" if all_secs >= 90 else f"{all_secs:.0f} s"
            mins = f"{mins} (resumed; all steps {whole})"
        if status == "done":
            r = p.get("result") or {}
            msg = (f"Finished in {mins}. {r.get('faces', 0):,} faces, "
                   f"{r.get('registered_photos', '?')} photos placed. Click to view.")
            title, sound = f"{what} finished: {p['name']}", "ok"
        else:
            title, sound = f"{what} failed: {p['name']}", "fail"
            msg = f"After {mins}. {(error or '')[:180]}"
        try:
            notify.toast(title, msg, url=f"http://127.0.0.1:8000/#{p['id']}", kind=sound)
        except Exception:  # noqa: BLE001 - a notification must never break a job
            pass

    def _stage(self, pid, key, status, seconds=None, detail=None) -> None:
        def f(p):
            for s in p["job"]["stages"]:
                if s["key"] == key:
                    s["status"] = status
                    if seconds is not None:
                        s["seconds"] = round(seconds, 1)
                    if detail is not None:
                        s["detail"] = detail
        projects.update(pid, f)

    def _exec(self, pid, key, cmd: list, cwd: Path) -> None:
        """Run one external program, logging to logs/<key>.log."""
        if self._cancel.is_set():
            raise Cancelled()
        d = projects.project_dir(pid)
        log_path = d / "logs" / f"{key}.log"
        cwd.mkdir(parents=True, exist_ok=True)
        before = set(cwd.glob("*.log"))
        with open(log_path, "a", encoding="utf-8", errors="replace") as log:
            log.write(f"$ {' '.join(str(c) for c in cmd)}\n\n")
            log.flush()
            self._proc = subprocess.Popen([str(c) for c in cmd], cwd=cwd, stdout=log,
                                          stderr=subprocess.STDOUT,
                                          creationflags=CREATE_NO_WINDOW)
            code = self._proc.wait()
            self._proc = None
            # OpenMVS writes its own log file into the working folder: append it.
            for f in sorted(set(cwd.glob("*.log")) - before):
                log.write(f"\n----- {f.name} -----\n")
                log.write(f.read_text("utf-8", errors="replace"))
                f.unlink()
        if self._cancel.is_set():
            raise Cancelled()
        if code != 0:
            raise StageFailed(f"Stage '{key}' failed (exit code {code}). See logs/{key}.log.")

    def _timed(self, pid, key, fn):
        self._stage(pid, key, "running")
        t = time.time()
        detail = fn()
        self._stage(pid, key, "done", time.time() - t, detail)

    # ---------- job: photo checks ----------
    def _run_check(self, pid) -> None:
        d = projects.project_dir(pid)
        self._stage(pid, "check", "running")
        t = time.time()
        p = projects.load(pid)
        results = []
        for i, ph in enumerate(p["photos"]):
            if self._cancel.is_set():
                raise Cancelled()
            stem = Path(ph["name"]).stem
            info = photomod.prepare_one(d / "photos" / ph["name"],
                                        d / "work" / "images" / f"{stem}.jpg",
                                        d / "work" / "thumbs" / f"{stem}.jpg")
            info["image"] = f"{stem}.jpg"
            results.append(info)
            self._stage(pid, "check", "running", detail=f"{i + 1} / {len(p['photos'])} photos")

        def f(p):
            for ph, info in zip(p["photos"], results):
                ph.update(info)
            photomod.flag_set(p["photos"])
        projects.update(pid, f)
        n_flag = sum(1 for ph in projects.load(pid)["photos"] if ph.get("flags"))
        self._stage(pid, "check", "done", time.time() - t,
                    f"{len(results)} photos converted, {n_flag} flagged")

    # ---------- job: reconstruction ----------
    def _run_reconstruction(self, pid, preset, exclude_flagged, resume_from=None) -> None:
        cfg = PRESETS[preset]
        d = projects.project_dir(pid)
        work = d / "work"
        cdir, dense, mvs = work / "colmap", work / "dense", work / "mvs"
        order = [k for k, _ in RECON_STAGES]
        first = order.index(resume_from) if resume_from else 0

        def todo(key: str) -> bool:
            return order.index(key) >= first

        if first == 0:
            # Fresh run: clear previous intermediates, results and logs.
            for folder in (cdir, dense, mvs):
                shutil.rmtree(folder, ignore_errors=True)
            for f in (d / "logs").glob("*.log"):
                f.unlink()
        else:
            # Resume: keep earlier stages' outputs, remove this stage onwards.
            for key in order[first:]:
                (d / "logs" / f"{key}.log").unlink(missing_ok=True)
                if key == "undistort":
                    shutil.rmtree(dense, ignore_errors=True)
                prefix = STAGE_OUTPUT_PREFIX.get(key)
                if prefix and mvs.is_dir():
                    for f in mvs.glob(prefix + "*"):
                        f.unlink()
        for folder in (d / "models", d / "exports"):
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
        for folder in (cdir, mvs):
            folder.mkdir(parents=True, exist_ok=True)
        projects.update(pid, lambda p: p.update(result=None, cleaned=None))

        images = cdir / "images"
        db = cdir / "database.db"
        sparse = cdir / "sparse"

        if todo("features"):
            p = projects.load(pid)
            use = [ph for ph in p["photos"] if not (exclude_flagged and ph.get("flags"))]
            if len(use) < 3:
                raise StageFailed(f"Only {len(use)} photos left after excluding flagged ones.")
            # One sub-folder per (size, zoom) group, so COLMAP shares one camera
            # calibration per group (single_camera_per_folder). Hard links: no copying.
            groups: dict[tuple, str] = {}
            names = []
            for ph in use:
                key = (ph["width"], ph["height"], ph["focal35"])
                if key not in groups:
                    groups[key] = f"cam{len(groups) + 1}_{ph['width']}x{ph['height']}"
                sub = images / groups[key]
                sub.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(work / "images" / ph["image"], sub / ph["image"])
                except OSError:
                    shutil.copy2(work / "images" / ph["image"], sub / ph["image"])
                names.append(f"{groups[key]}/{ph['image']}")
            (cdir / "image_list.txt").write_text("\n".join(names) + "\n", "utf-8")
            projects.update(pid, lambda p: p.update(photos_used=len(use)))

            self._timed(pid, "features", lambda: self._exec(pid, "features", [
                COLMAP_EXE, "feature_extractor",
                "--database_path", db, "--image_path", images,
                "--image_list_path", cdir / "image_list.txt",
                "--ImageReader.camera_model", "SIMPLE_RADIAL",
                "--ImageReader.single_camera_per_folder", 1,
                "--FeatureExtraction.use_gpu", 1,
                "--FeatureExtraction.max_image_size", cfg["sift_max_image_size"],
            ], cdir) or f"{len(use)} photos, {len(groups)} camera calibration(s): "
                        + ", ".join(f"{g} ({sum(n.startswith(g + '/') for n in names)})"
                                    for g in groups.values()))

        if todo("matching"):
            self._timed(pid, "matching", lambda: self._exec(pid, "matching", [
                COLMAP_EXE, "exhaustive_matcher", "--database_path", db,
                "--FeatureMatching.use_gpu", 1, "--FeatureMatching.guided_matching", 1,
            ], cdir))

        def mapping():
            no_model = ("COLMAP could not work out where the photos were taken from "
                        "(no camera solution). Usually this means too little overlap "
                        "between photos, too few photos, or a plain or shiny surface. "
                        "See logs/mapping.log.")
            try:
                self._exec(pid, "mapping", [
                    COLMAP_EXE, "mapper", "--database_path", db, "--image_path", images,
                    "--output_path", sparse,
                ], cdir)
            except StageFailed as e:
                if not any(m.is_dir() for m in sparse.iterdir()):
                    raise StageFailed(no_model) from e
                raise
            models = [(registered_images(m), m) for m in sparse.iterdir() if m.is_dir()]
            if not models:
                raise StageFailed(no_model)
            n, best = max(models)
            if n < 3:
                raise StageFailed(f"COLMAP only placed {n} photos.")
            projects.update(pid, lambda p: p.update(sparse_model=best.name, registered_photos=n))
            used = projects.load(pid).get("photos_used", "?")
            return (f"{n} of {used} photos placed"
                    + (f" (in {len(models)} separate pieces; using the biggest)" if len(models) > 1 else ""))

        if todo("mapping"):
            shutil.rmtree(sparse, ignore_errors=True)
            sparse.mkdir()
            self._timed(pid, "mapping", mapping)
        best = sparse / projects.load(pid)["sparse_model"]
        if "registered_photos" not in projects.load(pid):
            n_reg = registered_images(best)
            projects.update(pid, lambda p: p.update(registered_photos=n_reg))

        if todo("undistort"):
            self._timed(pid, "undistort", lambda: self._exec(pid, "undistort", [
                COLMAP_EXE, "image_undistorter", "--image_path", images, "--input_path", best,
                "--output_path", dense, "--output_type", "COLMAP",
                "--max_image_size", cfg["undistort_max_image_size"],
            ], cdir))

        def omvs(key, tool, *args, gpu: bool = True):
            """Run an OpenMVS tool. If its GPU code fails with a CUDA error, re-run on CPU."""
            base = [openmvs(tool), *args, "-w", mvs]
            if not gpu:
                self._exec(pid, key, base, mvs)
                return "CPU"
            try:
                self._exec(pid, key, base + ["--cuda-device", -1], mvs)
                return "GPU"
            except StageFailed:
                log = (d / "logs" / f"{key}.log").read_text("utf-8", errors="replace")
                if "CUDA error" not in log:
                    raise
            with open(d / "logs" / f"{key}.log", "a", encoding="utf-8") as f:
                f.write("\n===== GPU run failed with a CUDA error: re-running on CPU =====\n\n")
            self._exec(pid, key, base + ["--cuda-device", -2], mvs)
            return "GPU failed (CUDA error), ran on CPU"

        stages = [
            ("interface", lambda: omvs(
                "interface", "InterfaceCOLMAP", "-i", dense, "-o", mvs / "scene.mvs",
                "--image-folder", dense / "images", gpu=False) and None, "scene.mvs"),
            ("densify", lambda: omvs(
                "densify", "DensifyPointCloud", "-i", "scene.mvs", "-o", "scene_dense.mvs",
                "--resolution-level", cfg["densify_resolution_level"],
                "--max-resolution", cfg["densify_max_resolution"]), "scene_dense.ply"),
            ("mesh", lambda: omvs(
                "mesh", "ReconstructMesh", "-i", "scene_dense.mvs", "-p", "scene_dense.ply",
                "-o", "scene_mesh.ply"), "scene_mesh.ply"),
            ("refine", lambda: omvs(
                "refine", "RefineMesh", "-i", "scene_dense.mvs", "-m", "scene_mesh.ply",
                "-o", "scene_refine.ply", "--resolution-level", cfg["refine_resolution_level"],
                "--scales", cfg["refine_scales"], gpu=False), "scene_refine.ply"),
            ("texture", lambda: omvs(
                "texture", "TextureMesh", "-i", "scene_dense.mvs", "-m", "scene_refine.ply",
                "-o", "scene_texture.obj", "--export-type", "obj",
                "--resolution-level", cfg["texture_resolution_level"],
                # Seam levelling (on by default) blacked out ~17-24 % of the texture
                # atlas on the radio scan, on GPU and CPU alike. Off until understood.
                "--global-seam-leveling", 0, "--local-seam-leveling", 0), "scene_texture.obj"),
        ]
        for key, fn, output in stages:
            if todo(key):
                self._timed(pid, key, fn)
            need(mvs / output, key)

        self._timed(pid, "export", lambda: self._export(pid, mvs, d))

    def _export(self, pid, mvs: Path, d: Path) -> str:
        exports, models = d / "exports", d / "models"
        # OBJ: OpenMVS's own output (obj + mtl + texture images), copied as-is.
        obj = mvs / "scene_texture.obj"
        copied = [obj, mvs / "scene_texture.mtl"]
        for line in (mvs / "scene_texture.mtl").read_text("utf-8").splitlines():
            if line.strip().lower().startswith("map_kd"):
                copied.append(mvs / line.split(None, 1)[1].strip())
        for f in copied:
            need(f, "texture")
            shutil.copy2(f, exports / f.name)

        mesh = trimesh.load(obj, force="mesh", process=False)
        if len(mesh.faces) == 0:
            raise StageFailed("Textured mesh is empty.")
        mesh.export(exports / "scene_texture.glb")
        shutil.copy2(exports / "scene_texture.glb", models / "model.glb")
        # PLY: geometry with colours sampled from the texture (opens in MeshLab etc.).
        colored = mesh.copy()
        colored.visual = mesh.visual.to_color()
        colored.export(exports / "scene_texture.ply")

        # Dense point cloud for the viewer's "points" mode (thinned if huge).
        pts, cols = read_point_ply(mvs / "scene_dense.ply")
        n_dense = len(pts)
        if n_dense > MAX_VIEWER_POINTS:
            idx = np.random.default_rng(0).choice(n_dense, MAX_VIEWER_POINTS, replace=False)
            pts = pts[idx]
            cols = cols[idx] if cols is not None else None
        trimesh.PointCloud(pts, colors=cols).export(models / "points.ply")

        size = mesh.bounds[1] - mesh.bounds[0]
        result = {
            "faces": int(len(mesh.faces)), "vertices": int(len(mesh.vertices)),
            "dense_points": int(n_dense), "registered_photos": projects.load(pid).get("registered_photos"),
            "bbox_size": [round(float(v), 4) for v in size],
            "units": "arbitrary (no scale reference yet)",
            "exports": sorted(f.name for f in exports.iterdir()),
        }
        projects.update(pid, lambda p: p.update(result=result))
        return f"{result['faces']:,} faces, {n_dense:,} dense points"


    # ---------- cleaning ----------
    def clean_intermediates(self, pid: str) -> dict:
        """Delete the big working folders, keeping what's needed to view, download and re-run.

        Kept: photos/, converted photos and thumbnails (work/images, work/thumbs),
        the camera solve (work/colmap), models/, exports/, logs/. Removed:
        work/dense (undistorted photos, depth maps) and work/mvs (OpenMVS scene,
        depth maps, dense cloud, meshes). Afterwards a run can resume from
        "undistort" (the camera solve is reused), but not from later steps.
        """
        with self._lock:
            if self.busy() and self.current == pid:
                raise RuntimeError("This scan is running; wait for it to finish or cancel it first.")
            d = projects.project_dir(pid)
            before = folder_bytes(d)
            removed = []
            for name in CLEANABLE:
                folder = d / "work" / name
                if folder.exists():
                    shutil.rmtree(folder)
                    removed.append(f"work/{name}")
            freed = before - folder_bytes(d)
            info = {"at": projects.now(), "freed_bytes": freed, "removed": removed}
            projects.update(pid, lambda p: p.update(cleaned=info))
            return info


CLEANABLE = ("dense", "mvs")


def folder_bytes(folder: Path) -> int:
    """Disk used by a folder. Hard-linked files are counted once."""
    seen, total = set(), 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            try:
                st = os.stat(os.path.join(root, f))
            except OSError:
                continue
            if (st.st_dev, st.st_ino) in seen:
                continue
            seen.add((st.st_dev, st.st_ino))
            total += st.st_size
    return total


def disk_usage(pid: str) -> dict:
    d = projects.project_dir(pid)
    return {"total_bytes": folder_bytes(d),
            "cleanable_bytes": sum(folder_bytes(d / "work" / n) for n in CLEANABLE)}


def need(path: Path, stage: str) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise StageFailed(f"Stage '{stage}' finished but {path.name} is missing. See logs/{stage}.log.")


_PLY_TYPES = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "<i2",
              "int16": "<i2", "ushort": "<u2", "uint16": "<u2", "int": "<i4", "int32": "<i4",
              "uint": "<u4", "uint32": "<u4", "float": "<f4", "float32": "<f4",
              "double": "<f8", "float64": "<f8"}


def read_point_ply(path: Path) -> tuple[np.ndarray, np.ndarray | None]:
    """Read x/y/z (and red/green/blue if present) from a binary little-endian PLY.

    OpenMVS's dense cloud stores a variable-length list per point (which photos
    saw it), which trimesh can't read. This walks each point's record, using
    numpy for the fixed-size parts.
    """
    data = path.read_bytes()
    end = data.index(b"end_header") + len(b"end_header")
    end += 2 if data[end:end + 2] == b"\r\n" else 1
    header = data[:end].decode("ascii").splitlines()
    if "format binary_little_endian 1.0" not in header:
        raise StageFailed(f"{path.name}: only binary little-endian PLY is supported")
    count, props, in_vertex = 0, [], False
    for line in header:
        parts = line.split()
        if parts[:2] == ["element", "vertex"]:
            count, in_vertex = int(parts[2]), True
        elif parts and parts[0] == "element":
            in_vertex = False
        elif in_vertex and parts[:2] == ["property", "list"]:
            props.append(("list", parts[4], np.dtype(_PLY_TYPES[parts[2]]), np.dtype(_PLY_TYPES[parts[3]])))
        elif in_vertex and parts and parts[0] == "property":
            props.append(("scalar", parts[2], np.dtype(_PLY_TYPES[parts[1]]), None))

    # Fixed-size properties before the first list share one numpy record type.
    fixed = []
    for kind, name, dt, _ in props:
        if kind == "list":
            break
        fixed.append((name, dt))
    rec = np.dtype(fixed)
    tail = props[len(fixed):]

    if not tail:  # no lists: read the whole block at once
        arr = np.frombuffer(data, dtype=rec, count=count, offset=end)
    else:
        if any(k == "scalar" for k, *_ in tail):
            raise StageFailed(f"{path.name}: scalar after list property isn't supported")
        arr = np.empty(count, dtype=rec)
        raw = memoryview(data)
        pos, size = end, rec.itemsize
        lists = [(cdt.itemsize, cdt, idt.itemsize) for _, _, cdt, idt in tail]
        for i in range(count):
            arr[i] = np.frombuffer(raw[pos:pos + size], dtype=rec)[0]
            pos += size
            for csize, cdt, isize in lists:
                n = int(np.frombuffer(raw[pos:pos + csize], dtype=cdt)[0])
                pos += csize + n * isize
    pts = np.stack([arr["x"], arr["y"], arr["z"]], axis=1).astype(np.float64)
    names = rec.names
    cols = (np.stack([arr["red"], arr["green"], arr["blue"]], axis=1).astype(np.uint8)
            if {"red", "green", "blue"} <= set(names) else None)
    return pts, cols


def registered_images(model_dir: Path) -> int:
    """Number of images in a COLMAP binary model (first uint64 of images.bin)."""
    f = model_dir / "images.bin"
    if not f.is_file():
        return 0
    with open(f, "rb") as fh:
        return struct.unpack("<Q", fh.read(8))[0]


runner = JobRunner()
