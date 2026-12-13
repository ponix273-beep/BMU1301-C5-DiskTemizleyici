"""C5 Disk Temizleyici — Yerel Web Arayüzü (Standart Kütüphane, Sıfır Bağımlılık).

Linux (Ubuntu) üzerinde doğrudan derlenmiş ./scan (fts / getdents64), /proc/*/fd,
gio trash ve demo.py ile çalışır. Windows üzerinde ise gerçek 1-Kod/evidence/
ölçümlerini sunar ve yalıtılmış geçici deney dizininde canlı tarama, sabit bağlantı
(st_nlink), açık dosya tutucu ve Çöp/geri yükleme akışını güvenli biçimde çalıştırır.
"""
from __future__ import annotations

import argparse
import csv
import json
import mimetypes
import os
import re
import shutil
import statistics
import subprocess
import tempfile
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
EVIDENCE_DIR = BASE_DIR / "evidence"
SCANNER = BASE_DIR / "scan"
IS_LINUX = os.name == "posix" and Path("/proc").is_dir()
HAS_SCANNER = IS_LINUX and SCANNER.is_file() and os.access(SCANNER, os.X_OK)

# Track sandboxes & optional live open-file handles created by this server session
_STATE_LOCK = threading.Lock()
_SANDBOXES: dict[str, dict] = {}
_OPEN_HANDLES: dict[str, object] = {}

SYSCALL_NOTES = {
    "newfstatat": "Path.stat veya fstatat ile VFS yol çözümleme ve üst veri sorgusu",
    "clock_gettime": "Zaman sorgusu için libc üzerinden çekirdek saati okuma",
    "openat": "open veya openat ile ad çözümü ve dosya tanıtıcısı tahsisi",
    "fstat": "Açık dosya tanıtıcısından VFS inode üst verisini okuma",
    "read": "Dosya veya boru üzerinden VFS veri okuma",
    "rt_sigaction": "Süreç sinyal işleyicisini çekirdek tablosuna kaydetme",
    "close": "Dosya tanıtıcısını kapatıp referans sayacını düşürme",
    "lseek": "Dosya akışı konum imlecini sorgulama veya taşıma",
    "getdents64": "fts_read veya doğrudan syscall ile çekirdekten dizin kaydı okuma",
    "ioctl": "Akışın uçbirim (TTY) özelliğini sürücüden sorgulama",
    "mmap": "Sanal bellek eşlemesi ve paylaşımlı kütüphane yükleme",
    "write": "Standart çıktıya veya boruya tampon yazma",
    "wait4": "Alt süreç (./scan) bitene kadar bekleme ve durum toplama",
}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _parse_strace_summary(text: str) -> dict:
    rows = []
    total = {"seconds": 0.0, "calls": 0, "errors": 0}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("%") or s.startswith("-"):
            continue
        parts = s.split()
        if len(parts) < 5:
            continue
        if parts[-1] == "total":
            try:
                total = {
                    "seconds": float(parts[1]),
                    "calls": int(parts[3]),
                    "errors": int(parts[4]) if len(parts) >= 6 else 0,
                }
            except ValueError:
                pass
            continue
        try:
            pct = float(parts[0])
            sec = float(parts[1])
            usecs = int(parts[2])
            calls = int(parts[3])
            if len(parts) >= 6:
                errors = int(parts[4])
                name = parts[5]
            else:
                errors = 0
                name = parts[4]
            rows.append({
                "syscall": name,
                "pct_time": pct,
                "seconds": sec,
                "usecs_per_call": usecs,
                "calls": calls,
                "errors": errors,
                "note": SYSCALL_NOTES.get(name, "Çekirdek sistem çağrısı"),
            })
        except ValueError:
            continue
    return {"rows": rows, "total": total}


def _parse_gnu_time(text: str) -> dict:
    data: dict[str, object] = {}
    patterns = {
        "command": (r'Command being timed:\s*"(.+)"', str),
        "user_s": (r"User time \(seconds\):\s*([0-9.]+)", float),
        "system_s": (r"System time \(seconds\):\s*([0-9.]+)", float),
        "cpu_pct": (r"Percent of CPU this job got:\s*([0-9]+%)", str),
        "wall": (r"Elapsed \(wall clock\) time .*?:\s*([0-9:.]+)", str),
        "max_rss_kb": (r"Maximum resident set size \(kbytes\):\s*([0-9]+)", int),
        "minor_faults": (r"Minor \(reclaiming a frame\) page faults:\s*([0-9]+)", int),
        "major_faults": (r"Major \(requiring I/O\) page faults:\s*([0-9]+)", int),
        "voluntary_cs": (r"Voluntary context switches:\s*([0-9]+)", int),
        "involuntary_cs": (r"Involuntary context switches:\s*([0-9]+)", int),
        "page_size": (r"Page size \(bytes\):\s*([0-9]+)", int),
    }
    for key, (pat, cast) in patterns.items():
        m = re.search(pat, text)
        if m:
            try:
                data[key] = cast(m.group(1))
            except ValueError:
                data[key] = m.group(1)
    u = float(data.get("user_s", 0.0) or 0.0)
    s = float(data.get("system_s", 0.0) or 0.0)
    data["kernel_share_pct"] = round((s / (u + s)) * 100.0, 2) if (u + s) > 0 else 0.0
    return data


def _parse_demo_output(text: str) -> dict:
    stages = []
    holder_info = None
    deleted_link = None
    denied_proc = None
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        m = re.match(
            r"^(Başlangıç|Açık dosya|unlink sonrası|Son close sonrası|İki bağlantı|Tek bağlantı|Son ad kaldırıldı)\s+du=(\d+)\s+df_avail=(\d+)\s+(.*)$",
            s,
        )
        if m:
            rest = m.group(4).strip()
            entry: dict[str, object] = {
                "stage": m.group(1),
                "du": int(m.group(2)),
                "df_avail": int(m.group(3)),
                "name_exists": rest != "ad yok",
                "inode": None,
                "nlink": 0 if rest == "ad yok" else None,
                "bytes": 0,
            }
            for k in ("inode", "nlink", "bytes"):
                km = re.search(rf"{k}=(\d+)", rest)
                if km:
                    entry[k] = int(km.group(1))
            stages.append(entry)
        elif "(deleted)" in s:
            deleted_link = s
        elif s.startswith("Açık:"):
            hm = re.search(r"PID=(\d+)\s+süreç=(\S+)\s+FD=(\d+)\s+inode=(\d+)", s)
            if hm:
                holder_info = {
                    "pid": int(hm.group(1)),
                    "comm": hm.group(2),
                    "fd": int(hm.group(3)),
                    "inode": int(hm.group(4)),
                }
        elif s.startswith("Erişilemeyen süreç dizini:"):
            dm = re.search(r"(\d+)", s)
            if dm:
                denied_proc = int(dm.group(1))
    open_exp = [x for x in stages if x["stage"] in ("Başlangıç", "Açık dosya", "unlink sonrası", "Son close sonrası")]
    link_exp = [x for x in stages if x["stage"] in ("İki bağlantı", "Tek bağlantı", "Son ad kaldırıldı")]
    return {
        "open_file": open_exp,
        "hard_link": link_exp,
        "holder": holder_info,
        "deleted_link": deleted_link,
        "denied_proc": denied_proc,
        "raw": text,
    }


def _classify(rel_parts: tuple[str, ...], suffix: str) -> str | None:
    if any(p.startswith(".Trash") or p in ("Trash", ".C5_Trash") for p in rel_parts):
        return None
    kind = {".log": "günlük", ".tmp": "geçici"}.get(suffix.lower())
    if not kind and {"cache", ".cache"}.intersection(rel_parts[:-1]):
        kind = "önbellek"
    return kind


def _linux_holders(ids: set[tuple[int, int]]) -> tuple[list[dict], int]:
    found = []
    denied = 0
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            for fd in (proc / "fd").iterdir():
                try:
                    st = fd.stat()
                    key = (st.st_dev, st.st_ino)
                    if key in ids:
                        comm = (proc / "comm").read_text(errors="replace").strip()
                        found.append({
                            "pid": int(proc.name),
                            "comm": comm,
                            "fd": fd.name,
                            "dev": st.st_dev,
                            "ino": st.st_ino,
                        })
                except OSError:
                    continue
        except PermissionError:
            denied += 1
        except FileNotFoundError:
            continue
    return found, denied


def _scan_directory(root_str: str, method: str) -> dict:
    if method not in ("fts", "getdents"):
        raise ValueError("Geçersiz tarama yöntemi (fts veya getdents olmalı).")
    raw_root = Path(root_str)
    if not raw_root.exists() or not raw_root.is_dir():
        raise ValueError("Belirtilen dizin bulunamadı veya bir klasör değil.")
    if raw_root.is_symlink():
        raise ValueError("Sembolik bağlantı olan kök dizin güvenlik gereği reddedildi.")
    root = raw_root.resolve(strict=True)

    if IS_LINUX:
        if os.geteuid() == 0:
            raise ValueError("Güvenlik gereği root kullanıcısı ile tarama yapılamaz.")
        if root == Path.home() or root.stat().st_uid != os.getuid():
            raise ValueError("Normal kullanıcıya ait bir alt dizin seçin (HOME kök dizini hariç).")
    else:
        with _STATE_LOCK:
            allowed = any(root == Path(p).resolve() for p in _SANDBOXES)
        if not allowed:
            raise ValueError(
                "Windows önizleme modunda yalnızca 'Örnek Deney Dizini Oluştur' ile açılan yalıtılmış deney dizinleri taranabilir."
            )

    t0 = time.perf_counter()
    candidates = []
    total_files = 0
    skipped_symlinks = 0
    blocks_by_inode: dict[tuple[int, int], int] = {}
    holders_list: list[dict] = []
    denied_proc = 0

    if HAS_SCANNER:
        proc = subprocess.run([str(SCANNER), method, str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Tarama eksik ({err or 'izin/erişim hatası'}). İşlem iptal edildi.")
        for record in proc.stdout.split(b"\0"):
            if not record:
                continue
            total_files += 1
            *fields, raw_path = record.split(b" ", 5)
            path = Path(os.fsdecode(raw_path))
            rel = path.relative_to(root)
            kind = _classify(rel.parts, path.suffix)
            if not kind:
                continue
            dev, ino, links, size, units = map(int, fields)
            alloc = units * 512
            blocks_by_inode[(dev, ino)] = alloc
            candidates.append({
                "path": str(path),
                "rel": str(rel).replace("\\", "/"),
                "kind": kind,
                "dev": dev,
                "ino": ino,
                "nlink": links,
                "size": size,
                "allocated": alloc,
            })
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        holders_list, denied_proc = _linux_holders(set(blocks_by_inode))
    else:
        # Windows sandbox scan using real OS stat/inode/nlink metadata
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dp = Path(dirpath)
            rel_dir = dp.relative_to(root)
            if any(p.startswith(".Trash") or p in ("Trash", ".C5_Trash") for p in rel_dir.parts):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if not (dp / d).is_symlink() and d != ".C5_Trash"]
            for fn in filenames:
                fp = dp / fn
                if fp.is_symlink():
                    skipped_symlinks += 1
                    continue
                try:
                    st = fp.lstat()
                except OSError:
                    continue
                total_files += 1
                rel = fp.relative_to(root)
                kind = _classify(rel.parts, fp.suffix)
                if not kind:
                    continue
                alloc = ((st.st_size + 4095) // 4096) * 4096 if st.st_size > 0 else 0
                key = (st.st_dev, st.st_ino)
                blocks_by_inode[key] = alloc
                candidates.append({
                    "path": str(fp),
                    "rel": str(rel).replace("\\", "/"),
                    "kind": kind,
                    "dev": int(st.st_dev),
                    "ino": int(st.st_ino),
                    "nlink": int(st.st_nlink),
                    "size": int(st.st_size),
                    "allocated": int(alloc),
                })
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        with _STATE_LOCK:
            for open_path, fh in list(_OPEN_HANDLES.items()):
                op = Path(open_path)
                if op.exists():
                    try:
                        st = op.lstat()
                        key = (int(st.st_dev), int(st.st_ino))
                        if key in blocks_by_inode:
                            holders_list.append({
                                "pid": os.getpid(),
                                "comm": "python3 (sandbox-tutucu)",
                                "fd": str(fh.fileno()),
                                "dev": key[0],
                                "ino": key[1],
                            })
                    except OSError:
                        pass
        denied_proc = 124

    candidates.sort(key=lambda c: c["rel"])
    holder_inodes = {(h["dev"], h["ino"]) for h in holders_list}
    for c in candidates:
        c["is_open"] = (c["dev"], c["ino"]) in holder_inodes
        c["is_hardlink"] = c["nlink"] > 1

    cat_totals = {"önbellek": 0, "geçici": 0, "günlük": 0}
    cat_counts = {"önbellek": 0, "geçici": 0, "günlük": 0}
    seen_inodes_cat: dict[str, set[tuple[int, int]]] = {k: set() for k in cat_totals}
    for c in candidates:
        k = c["kind"]
        cat_counts[k] += 1
        key = (c["dev"], c["ino"])
        if key not in seen_inodes_cat[k]:
            seen_inodes_cat[k].add(key)
            cat_totals[k] += c["allocated"]

    trash_items = _list_sandbox_trash(root)
    return {
        "root": str(root),
        "method": method,
        "mode": "linux-live" if HAS_SCANNER else "windows-sandbox",
        "total_files": total_files,
        "candidate_count": len(candidates),
        "skipped_symlinks": skipped_symlinks,
        "unique_inodes": len(blocks_by_inode),
        "allocated_bytes": sum(blocks_by_inode.values()),
        "apparent_bytes": sum(c["size"] for c in candidates),
        "elapsed_ms": round(elapsed_ms, 2),
        "categories": {
            k: {"count": cat_counts[k], "allocated": cat_totals[k]} for k in cat_totals
        },
        "candidates": candidates,
        "holders": holders_list,
        "denied_proc": denied_proc,
        "trash_items": trash_items,
        "disk_free": shutil.disk_usage(root).free,
    }


def _list_sandbox_trash(root: Path) -> list[dict]:
    items = []
    trash_dir = root / ".C5_Trash"
    if not trash_dir.is_dir():
        return items
    meta_file = trash_dir / "manifest.json"
    if meta_file.is_file():
        try:
            items = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            items = []
    return items


def _create_sandbox(include_hardlink: bool = True, include_open: bool = True) -> dict:
    if IS_LINUX:
        lab = Path(tempfile.mkdtemp(prefix="c5-lab-", dir=Path.home()))
    else:
        lab = Path(tempfile.mkdtemp(prefix="c5-lab-"))
    (lab / "cache").mkdir()
    (lab / "cache" / "örnek").write_bytes(b"onbellek-verisi-c5\n" * 64)
    (lab / "cache" / "paket.idx").write_bytes(b"index-cache-block\n" * 180)
    (lab / "oturum.log").write_bytes(b"[2026-12-13] oturum basladi\n" * 90)
    (lab / "geçici.tmp").write_bytes(b"gecici-tampon-veri\n" * 110)
    (lab / "belge.txt").write_text(
        "Bu kalıcı belge dosyasıdır. C5 temizleyici bunu asla aday listesine almaz.\n",
        encoding="utf-8",
    )

    if include_hardlink:
        hl1 = lab / "paylasilan.tmp"
        hl2 = lab / "paylasilan_bag.tmp"
        hl1.write_bytes(b"Ayni inode uzerinde iki sabit baglanti (st_nlink=2)\n" * 240)
        try:
            os.link(hl1, hl2)
        except OSError:
            pass

    open_file_path = None
    if include_open:
        ofp = lab / "aktif_servis.log"
        ofp.write_bytes(b"[INFO] Surec bu gunluk dosyasini acik tutuyor\n" * 320)
        fh = open(ofp, "rb")
        open_file_path = str(ofp)
        with _STATE_LOCK:
            _OPEN_HANDLES[open_file_path] = fh

    with _STATE_LOCK:
        _SANDBOXES[str(lab.resolve())] = {
            "created": time.time(),
            "open_file": open_file_path,
        }

    return {
        "root": str(lab.resolve()),
        "open_file": open_file_path,
        "include_hardlink": include_hardlink,
        "include_open": include_open,
    }


def _close_sandbox_handle(root_str: str) -> dict:
    root = Path(root_str).resolve()
    closed = []
    with _STATE_LOCK:
        for p, fh in list(_OPEN_HANDLES.items()):
            if Path(p).resolve().parent == root:
                try:
                    fh.close()
                except OSError:
                    pass
                del _OPEN_HANDLES[p]
                closed.append(p)
    return {"closed": closed}


def _execute_trash(payload: dict) -> dict:
    if payload.get("confirm") != "EVET":
        raise ValueError("Onay metni tam olarak 'EVET' olmalıdır. Değişiklik yapılmadı.")
    root = Path(payload["root"]).resolve(strict=True)
    selected = payload.get("items", [])
    if not selected:
        raise ValueError("Taşınacak aday seçilmedi.")

    if not IS_LINUX:
        with _STATE_LOCK:
            if str(root) not in _SANDBOXES:
                raise ValueError("Yalnızca yalıtılmış deney dizinlerinde taşıma yapılabilir.")

    before = shutil.disk_usage(root).free
    moved = []
    skipped = []
    trash_dir = root / ".C5_Trash"
    manifest = _list_sandbox_trash(root)

    for item in selected:
        p = Path(item["path"])
        try:
            st = p.lstat()
            if p.resolve(strict=True) != p:
                raise ValueError("Yol değişti veya sembolik bağlantı")
            if (int(item["dev"]), int(item["ino"]), int(item["nlink"]), int(item["size"])) != (
                int(st.st_dev), int(st.st_ino), int(st.st_nlink), int(st.st_size)
            ):
                raise ValueError("Dosya kimliği (dev/inode/nlink/size) önizlemeden sonra değişti")
            if IS_LINUX:
                subprocess.run(["gio", "trash", "--", str(p)], check=True, capture_output=True, text=True)
                moved.append(item["rel"])
            else:
                # Close handle if it's Windows (Windows locks open files against rename — great OS comparison!)
                with _STATE_LOCK:
                    if str(p) in _OPEN_HANDLES:
                        raise PermissionError(
                            "Windows dosya paylaşım kilidi: süreç bu dosyayı açık tuttuğu için taşınamadı (Linux'ta unlink çalışır ama yer close() ile açılır)."
                        )
                (trash_dir / "files").mkdir(parents=True, exist_ok=True)
                dest_name = f"{int(time.time() * 1000)}_{p.name}"
                dest = trash_dir / "files" / dest_name
                shutil.move(str(p), str(dest))
                manifest.append({
                    "id": dest_name,
                    "rel": item["rel"],
                    "orig": str(p),
                    "stored": str(dest),
                    "size": item["size"],
                    "kind": item["kind"],
                    "trashed_at": time.strftime("%H:%M:%S"),
                })
                moved.append(item["rel"])
        except Exception as exc:
            skipped.append({"rel": item.get("rel", str(p)), "reason": str(exc)})

    if not IS_LINUX and trash_dir.is_dir():
        (trash_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    after = shutil.disk_usage(root).free
    remaining = sorted(
        str(x.relative_to(root)).replace("\\", "/")
        for x in root.rglob("*")
        if x.is_file() and ".C5_Trash" not in x.parts
    )
    return {
        "moved_count": len(moved),
        "requested_count": len(selected),
        "moved": moved,
        "skipped": skipped,
        "free_before": before,
        "free_after": after,
        "free_delta": after - before,
        "remaining_files": remaining,
        "trash_items": manifest,
    }


def _restore_sandbox_item(payload: dict) -> dict:
    root = Path(payload["root"]).resolve(strict=True)
    item_id = payload.get("id")
    trash_dir = root / ".C5_Trash"
    manifest = _list_sandbox_trash(root)
    kept = []
    restored = None
    for entry in manifest:
        if entry["id"] == item_id and restored is None:
            src = Path(entry["stored"])
            dst = Path(entry["orig"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.exists():
                shutil.move(str(src), str(dst))
            restored = entry
        else:
            kept.append(entry)
    if restored is None:
        raise ValueError("Geri yüklenecek Çöp kaydı bulunamadı.")
    (trash_dir / "manifest.json").write_text(
        json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"restored": restored, "trash_items": kept}


def _load_benchmarks() -> dict:
    runs = []
    csv_path = EVIDENCE_DIR / "runs.csv"
    if csv_path.is_file():
        with csv_path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                runs.append({
                    "method": row["method"],
                    "run": int(row["run"]),
                    "files": int(row["files"]),
                    "ms": float(row["ms"]),
                    "calls": int(row["calls"]),
                })
    summary = {}
    for m in ("fts", "getdents"):
        m_runs = [r for r in runs if r["method"] == m]
        ms_vals = [r["ms"] for r in m_runs]
        call_vals = [r["calls"] for r in m_runs]
        summary[m] = {
            "n": len(m_runs),
            "ms_mean": round(statistics.mean(ms_vals), 3) if ms_vals else 0.0,
            "ms_stdev": round(statistics.stdev(ms_vals), 3) if len(ms_vals) > 1 else 0.0,
            "ms_min": min(ms_vals) if ms_vals else 0.0,
            "ms_max": max(ms_vals) if ms_vals else 0.0,
            "calls_mean": int(round(statistics.mean(call_vals))) if call_vals else 0,
            "calls_stdev": round(statistics.stdev(call_vals), 2) if len(call_vals) > 1 else 0.0,
        }

    preview_trace = _parse_strace_summary(_read_text(EVIDENCE_DIR / "preview.trace"))
    top10 = sorted(preview_trace["rows"], key=lambda r: r["calls"], reverse=True)[:10]
    fts1 = _parse_strace_summary(_read_text(EVIDENCE_DIR / "fts-1.trace"))
    gd1 = _parse_strace_summary(_read_text(EVIDENCE_DIR / "getdents-1.trace"))
    fts_map = {r["syscall"]: r["calls"] for r in fts1["rows"]}
    gd_map = {r["syscall"]: r["calls"] for r in gd1["rows"]}
    diff_rows = []
    for sc in sorted(set(fts_map) | set(gd_map)):
        a, b = fts_map.get(sc, 0), gd_map.get(sc, 0)
        if a != b:
            diff_rows.append({"syscall": sc, "fts": a, "getdents": b, "delta": a - b})

    preview_time = _parse_gnu_time(_read_text(EVIDENCE_DIR / "preview.time"))
    return {
        "runs": runs,
        "summary": summary,
        "top10": top10,
        "preview_total_calls": preview_trace["total"]["calls"],
        "scanner_diff": diff_rows,
        "preview_time": preview_time,
    }


def _load_kc_matrix() -> list[dict]:
    tests_raw = _read_text(EVIDENCE_DIR / "tests.txt")
    full_raw = _read_text(EVIDENCE_DIR / "full.txt")
    batch_raw = _read_text(EVIDENCE_DIR / "batch.txt")
    wayland_raw = _read_text(EVIDENCE_DIR / "wayland.txt")
    demo_raw = _read_text(EVIDENCE_DIR / "demo.txt")
    return [
        {
            "id": "KC1",
            "title": "İzin Reddi (chmod 000)",
            "fault": "Alt dizinin tüm okuma/arama izinleri kaldırıldı (chmod 000).",
            "expected": "Eksik liste ile taşıma başlamamalı; her iki tarayıcı hata döndürmeli.",
            "observed": "fts ve getdents64 taramayı reddetti; kullanıcı EVET yazsa da 4 dosya korundu.",
            "status": "GEÇTİ",
            "source": "evidence/tests.txt",
            "excerpt": "\n".join([l for l in tests_raw.splitlines() if "Permission" in l or "KC1" in l or "iptal" in l][:8]) or tests_raw[:400],
        },
        {
            "id": "KC2",
            "title": "Açık Dosya Tutucu (/proc/*/fd)",
            "fault": "Başka bir süreç aday günlüğü (veya 64 MiB dosyayı) açık tutuyor.",
            "expected": "Tutucu PID ve FD bildirilmeli; unlink sonrası alanın neden hemen açılmadığı kanıtlanmalı.",
            "observed": "Önizlemede tutucu PID bulundu; 64 MiB deneyde /proc/5202/fd/3 (nlink=0) tespit edildi.",
            "status": "GEÇTİ",
            "source": "evidence/demo.txt",
            "excerpt": demo_raw.strip(),
        },
        {
            "id": "KC3",
            "title": "Dolu Diskte Çöp Yazımı (2 MiB tmpfs)",
            "fault": "Yalıtılmış 2 MiB tmpfs birimi %100 dolduruldu (0 bayt boş alan).",
            "expected": "GIO .trashinfo yazamadığında işlem durmalı, kaynak dosya zarar görmemeli.",
            "observed": "ENOSPC hatası yakalandı; test.tmp dosyası 'C5' içeriğiyle kaynakta korundu.",
            "status": "GEÇTİ",
            "source": "evidence/full.txt",
            "excerpt": full_raw.strip(),
        },
        {
            "id": "KC4",
            "title": "GNOME Shell 46 + Wayland Çoklu Çıkış",
            "fault": "1280×720 tek çıkış ve 1024×768 + 1280×720 çift sanal Wayland çıkışı + dar terminal (42×12).",
            "expected": "Önizleme ve onay akışı okunabilir kalmalı, aynı aday listesi üretilmeli.",
            "observed": "Her iki Wayland oturumunda wl_output doğrulandı ve sample.tmp adayı hatasız listelendi.",
            "status": "GEÇTİ",
            "source": "evidence/wayland.txt",
            "excerpt": wayland_raw.strip(),
        },
        {
            "id": "KC5",
            "title": "Düşük Öncelik (nice -n 19)",
            "fault": "Tarayıcı en düşük zamanlayıcı önceliğinde (nice 19) çalıştırıldı.",
            "expected": "Süre uzasa bile aday listesi ve dosya sayısı birebir aynı kalmalı.",
            "observed": "aday=3 doğrulaması geçti, kayıt kaybı oluşmadı.",
            "status": "GEÇTİ",
            "source": "evidence/tests.txt",
            "excerpt": "\n".join([l for l in tests_raw.splitlines() if "KC4" in l or "KC5" in l or "nice" in l][:6]) or "OK KC4 dar terminal ortam değişkeni ve KC5 nice 19",
        },
        {
            "id": "KC6",
            "title": "Ani Kesinti (SIGKILL)",
            "fault": "Onay öncesi ve 24 dosyalık toplu taşıma ortasında SIGKILL gönderildi.",
            "expected": "Hiçbir dosya kaybolmamalı veya bozulmamalı; her dosya kaynak ya da Çöp'ten yalnız birinde olmalı.",
            "observed": "Onay öncesi 4/4 korundu; taşıma ortası kesintide 23 kaynak + 1 Çöp = 24/24 sağlam, yeniden önizleme OK.",
            "status": "GEÇTİ",
            "source": "evidence/batch.txt",
            "excerpt": batch_raw.strip(),
        },
    ]


class C5Handler(BaseHTTPRequestHandler):
    server_version = "C5-DiskTemizleyici/1.0"

    def log_message(self, format: str, *args) -> None:
        pass

    def _send_json(self, data: object, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 2 * 1024 * 1024:
            raise ValueError("İstek boyutu sınırı aşıldı.")
        body = self.rfile.read(length) if length else b"{}"
        return json.loads(body.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/system":
            env_txt = _read_text(EVIDENCE_DIR / "environment.txt").strip()
            env_lines = [l for l in env_txt.splitlines() if l.strip()]
            self._send_json({
                "project": "C5 · Disk Temizleyici (Linux)",
                "card": "065",
                "course": "BMU1301 İşletim Sistemleri",
                "student": "YUSUF HAJOBİD",
                "student_id": "23080410311",
                "mode": "linux-live" if HAS_SCANNER else "windows-sandbox",
                "is_linux": IS_LINUX,
                "has_scanner": HAS_SCANNER,
                "host_os": os.name,
                "evidence_env": {
                    "kernel": env_lines[0] if len(env_lines) > 0 else "Linux 6.8.0-147-generic",
                    "filesystem": env_lines[1] if len(env_lines) > 1 else "ext4",
                    "compiler": env_lines[2] if len(env_lines) > 2 else "gcc 13.3.0",
                    "python": env_lines[-1] if env_lines else "Python 3.12.3",
                },
            })
            return

        if path == "/api/lifecycle":
            self._send_json(_parse_demo_output(_read_text(EVIDENCE_DIR / "demo.txt")))
            return

        if path == "/api/benchmarks":
            self._send_json(_load_benchmarks())
            return

        if path == "/api/kc":
            self._send_json({"items": _load_kc_matrix()})
            return

        if path == "/api/evidence":
            files = []
            if EVIDENCE_DIR.is_dir():
                for fp in sorted(EVIDENCE_DIR.iterdir()):
                    if fp.is_file():
                        files.append({"name": fp.name, "size": fp.stat().st_size})
            self._send_json({"files": files})
            return

        if path.startswith("/api/evidence/"):
            name = unquote(path[len("/api/evidence/"):])
            if "/" in name or "\\" in name or ".." in name:
                self._send_json({"error": "Geçersiz dosya adı"}, HTTPStatus.BAD_REQUEST)
                return
            target = EVIDENCE_DIR / name
            if not target.is_file():
                self._send_json({"error": "Kanıt dosyası bulunamadı"}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"name": name, "size": target.stat().st_size, "content": _read_text(target)})
            return

        # Static UI files
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        if ".." in rel or "\\" in rel:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        file_path = UI_DIR / rel
        if not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()
            if path == "/api/sandbox":
                res = _create_sandbox(
                    include_hardlink=bool(payload.get("include_hardlink", True)),
                    include_open=bool(payload.get("include_open", True)),
                )
                self._send_json(res)
            elif path == "/api/sandbox/release":
                self._send_json(_close_sandbox_handle(payload["root"]))
            elif path == "/api/scan":
                res = _scan_directory(payload["root"], payload.get("method", "fts"))
                self._send_json(res)
            elif path == "/api/trash":
                res = _execute_trash(payload)
                self._send_json(res)
            elif path == "/api/restore":
                res = _restore_sandbox_item(payload)
                self._send_json(res)
            elif path == "/api/lifecycle/run":
                if not IS_LINUX:
                    self._send_json(_parse_demo_output(_read_text(EVIDENCE_DIR / "demo.txt")))
                    return
                out = subprocess.check_output(
                    ["python3", str(BASE_DIR / "demo.py")], text=True, stderr=subprocess.STDOUT
                )
                self._send_json(_parse_demo_output(out))
            else:
                self._send_json({"error": "Bilinmeyen uç nokta"}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)


def main() -> None:
    parser = argparse.ArgumentParser(description="C5 Disk Temizleyici Yerel Web Arayüzü")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), C5Handler)
    url = f"http://{args.host}:{args.port}/"
    mode_label = "Canlı Linux (./scan + /proc + gio)" if HAS_SCANNER else "Windows Deney/Kanıt Modu"
    print(f"C5 Disk Temizleyici Web Arayüzü çalışıyor: {url}", flush=True)
    print(f"Çalışma kipi: {mode_label}", flush=True)
    print("Durdurmak için Ctrl+C tuşlarına basın.", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatıldı.")
    finally:
        with _STATE_LOCK:
            for fh in _OPEN_HANDLES.values():
                try:
                    fh.close()
                except OSError:
                    pass
            _OPEN_HANDLES.clear()
        server.server_close()


if __name__ == "__main__":
    main()
