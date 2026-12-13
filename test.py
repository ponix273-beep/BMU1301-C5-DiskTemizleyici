"""Geçici HOME ve XDG_DATA_HOME ile gerçek Çöp işlemlerini yalıt."""
import os
import signal
import subprocess as sp
import tempfile
from pathlib import Path
from temiz import scan


def run(root, *options, answer="", success=True):
    result = sp.run(["python3", "temiz.py", root, *options],
                    text=True, input=answer, capture_output=True)
    print(result.stdout, result.stderr, flush=True)
    assert (result.returncode == 0) == success


def test(base):
    root = base / "veri"
    root.mkdir()
    os.environ["XDG_DATA_HOME"] = str(base / "xdg")
    os.environ["HOME"] = str(base)
    os.environ["GIO_USE_VFS"] = "local"
    cache = root / "cache"
    cache.mkdir()
    log = root / "boş luk.log"
    tmp = root / "عربي.tmp"
    data = cache / "ç\nş"
    keep = root / "kal.txt"
    paths = [log, tmp, data, keep]
    for path in paths:
        path.write_text(path.name)
    (root / "link.tmp").symlink_to(keep)
    (root / "loop").symlink_to(root)
    count, rows = scan(root, "fts")
    assert (count, rows) == scan(root, "getdents")
    assert count == 4 and set(rows) == {tmp, log, data}
    print("OK iki yöntem, Unicode, satır sonu ve sembolik bağlantı")
    run(root, "--trash", answer="hayır\n")
    assert all(p.exists() for p in paths)
    print("OK iptal")
    cache.chmod(0)
    try:
        for method in ["fts", "getdents"]:
            run(root, "--method", method, "--trash", answer="EVET\n", success=False)
    finally:
        cache.chmod(0o700)
    assert all(p.exists() for p in paths)
    print("OK KC1 izin reddi")
    with log.open() as held:
        result = sp.check_output(["python3", "temiz.py", root], text=True)
        assert f"PID={os.getpid()}" in result
        print(result)
    print("OK KC2 açık dosya")
    env = dict(os.environ, COLUMNS="42", LINES="12")
    result = sp.check_output(["nice", "-n", "19", "python3", "temiz.py", root], env=env, text=True)
    assert "aday=3" in result
    print("OK KC4 dar terminal ortam değişkeni ve KC5 nice 19")
    cmd = ["python3", "-u", "temiz.py", root, "--trash"]
    for kill in [True, False]:
        with sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE, text=True) as child:
            while True:
                line = child.stdout.readline()
                assert line
                if "Erişilemeyen" in line:
                    break
            if kill:
                child.kill()
                child.wait()
                assert child.returncode == -signal.SIGKILL
                assert all(p.exists() for p in paths)
                print("OK KC6 onay öncesi SIGKILL")
            else:
                tmp.rename(root / "eski.txt")
                tmp.write_text("yeni")
                print(child.communicate("EVET\n")[0])
                assert child.returncode == 1 and tmp.read_text() == "yeni"
    assert keep.exists() and not log.exists() and not data.exists()
    trash = base / "xdg/Trash"
    assert len(list((trash / "info").glob("*.trashinfo"))) == 2
    (trash / "files" / log.name).rename(log)
    assert log.read_text() == log.name
    print("OK değişen inode korundu, iki dosya Çöp'te, günlük geri alındı")
    bad = base / "bad"
    bad.mkdir()
    (bad / "test.tmp").touch()
    os.environ["XDG_DATA_HOME"] = str(keep)
    run(bad, "--trash", answer="EVET\n", success=False)
    assert (bad / "test.tmp").exists()
    print("OK Çöp yazılamadığında kaynak korundu")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path.home()) as folder:
        test(Path(folder))
