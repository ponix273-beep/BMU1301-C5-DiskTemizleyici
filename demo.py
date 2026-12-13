"""Açık dosya ve sabit bağlantı deneyleri. Yalnızca kendi geçici dizinini değiştirir."""
import os
import subprocess
import tempfile
from pathlib import Path
from temiz import holders


def create(path):
    with path.open("xb") as file:
        file.write(b"C5")
        os.posix_fallocate(file.fileno(), 0, 64 * 1024 * 1024)
        file.flush()
        os.fsync(file.fileno())


def measure(stage, root, path):
    subprocess.run(["sync", "-f", root], check=True)
    used = subprocess.check_output(["du", "-s", "-B1", root]).split()[0]
    available = subprocess.check_output(["df", "-B1", "--output=avail", root]).split()[-1]
    print(f"{stage:24} du={int(used)} df_avail={int(available)}", end=" ")
    if path.exists():
        st = path.stat()
        print(f"inode={st.st_ino} nlink={st.st_nlink} bytes={st.st_blocks * 512}")
    else:
        print("ad yok")


def demo(root):
    file = root / "ornek.tmp"
    measure("Başlangıç", root, file)
    create(file)
    st = file.stat()
    with subprocess.Popen(["python3", "-c",
                           "import sys; f=open(sys.argv[1],'rb'); print(f.fileno(),flush=True); input()",
                           file], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        fd = int(child.stdout.readline())
        measure("Açık dosya", root, file)
        file.unlink()
        measure("unlink sonrası", root, file)
        link = Path(f"/proc/{child.pid}/fd/{fd}")
        print(os.readlink(link), "nlink=", link.stat().st_nlink)
        holders({(st.st_dev, st.st_ino)})
        child.communicate("\n")
    measure("Son close sonrası", root, file)
    create(file)
    other = root / "ikinci.tmp"
    os.link(file, other)
    measure("İki bağlantı", root, file)
    file.unlink()
    assert other.stat().st_nlink == 1
    with other.open("rb") as stream:
        assert stream.read(2) == b"C5"
    measure("Tek bağlantı", root, other)
    other.unlink()
    measure("Son ad kaldırıldı", root, other)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path.home()) as folder:
        demo(Path(folder))
