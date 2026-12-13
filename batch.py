"""Bir grup taşıma sırasında üst süreci durdur ve veri bütünlüğünü denetle."""
import os
import subprocess
import tempfile
import time
from pathlib import Path

with tempfile.TemporaryDirectory(dir=Path.home()) as temp:
    base = Path(temp)
    source = base / "src"
    source.mkdir()
    dest = base / "data/Trash/files"
    env = dict(os.environ, HOME=temp, XDG_DATA_HOME=str(base / "data"), GIO_USE_VFS="local")
    names = [f"item-{number}.tmp" for number in range(24)]
    for name in names:
        (source / name).write_text(name)
    with subprocess.Popen(["python3", "temiz.py", source, "--trash"], env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as child:
        child.stdin.write(b"EVET\n")
        child.stdin.flush()
        deadline = time.monotonic() + 45
        while not list(dest.glob("*.tmp")):
            if child.poll() is not None or time.monotonic() > deadline:
                child.kill()
                raise RuntimeError("İlk taşıma görülmedi")
            time.sleep(0.005)
        child.kill()
        child.wait()
    # Başlamış bir gio alt süreci son dosyayı taşımaya devam edebilir.
    time.sleep(2)
    count = 0
    for name in names:
        files = [p for p in (source / name, dest / name) if p.exists()]
        assert len(files) == 1 and files[0].read_text() == name
        count += files[0].parent == dest
    assert 0 < count < len(names)
    print(f"KC6 SIGKILL: kaynak={len(names)-count}, Çöp={count}, sağlam={len(names)}")
    subprocess.run(["python3", "temiz.py", source], env=env, check=True, stdout=subprocess.DEVNULL)
    print("OK yeniden önizleme")
