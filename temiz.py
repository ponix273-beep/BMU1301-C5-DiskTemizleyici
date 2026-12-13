"""C5: Kullanıcıya ait bir çalışma dizininde önizleme ve Çöp."""
import argparse
import os
import shutil
import subprocess
import time
from pathlib import Path

SCANNER = Path(__file__).with_name("scan").absolute()


def holders(ids):
    """Aynı nesneye işaret eden açık tanıtıcıları ara."""
    denied = 0
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            for fd in (proc / "fd").iterdir():
                try:
                    st = fd.stat()
                    key = (st.st_dev, st.st_ino)
                    if key in ids:
                        name = (proc / "comm").read_text().strip()
                        print(f"Açık: PID={proc.name} süreç={name} FD={fd.name} inode={st.st_ino}", flush=True)
                except OSError:
                    continue
        except PermissionError:
            denied += 1
        except FileNotFoundError:
            continue
    print(f"Erişilemeyen süreç dizini: {denied}", flush=True)


def scan(root, method):
    result = subprocess.run([SCANNER, method, root], stdout=subprocess.PIPE)
    if result.returncode:
        raise SystemExit("Tarama eksik. İşlem iptal edildi.")
    rows = {}
    count = 0
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        count += 1
        *fields, raw = record.split(b" ", 5)
        path = Path(os.fsdecode(raw))
        parts = path.relative_to(root).parts
        if any(p.startswith(".Trash") or p == "Trash" for p in parts):
            continue
        kind = {".log": "günlük", ".tmp": "geçici"}.get(path.suffix.lower())
        if not kind and {"cache", ".cache"}.intersection(parts[:-1]):
            kind = "önbellek"
        if kind:
            rows[path] = (kind, *map(int, fields))
    return count, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--method", choices=["fts", "getdents"], default="fts")
    parser.add_argument("--trash", action="store_true", help="Onayla Çöp'e taşı")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if os.geteuid() == 0 or root == Path.home() or root.stat().st_uid != os.getuid() or args.root.is_symlink():
        parser.error("Normal kullanıcıya ait bir alt dizin seçin.")
    start = time.perf_counter()
    total, rows = scan(root, args.method)
    elapsed = (time.perf_counter() - start) * 1000
    blocks = {}
    for path, (kind, dev, ino, links, size, units) in sorted(rows.items()):
        blocks[dev, ino] = units * 512
        print(f"{kind:10} {size:9} B  bağlantı={links}  {str(path.relative_to(root))!r}")
    print(f"Dosya={total} aday={len(rows)} ayrılmış={sum(blocks.values())} B süre={elapsed:.2f} ms")
    if not rows:
        return
    holders(blocks)
    if not args.trash or input("Adayları Çöp'e taşımak için EVET yazın: ") != "EVET":
        print("Değişiklik yapılmadı.")
        return
    before = shutil.disk_usage(root).free
    moved = 0
    for path, (_, dev, ino, links, size, _) in rows.items():
        try:
            st = path.lstat()
            if path.resolve(strict=True) != path or (dev, ino, links, size) != (
                st.st_dev, st.st_ino, st.st_nlink, st.st_size
            ):
                raise ValueError("Dosya değişti")
            subprocess.run(["gio", "trash", "--", path], check=True)
            moved += 1
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"Atlandı {str(path)!r}: {error}")
    print(f"Taşınan={moved}/{len(rows)} boş alan farkı={shutil.disk_usage(root).free-before} B")
    if moved != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
