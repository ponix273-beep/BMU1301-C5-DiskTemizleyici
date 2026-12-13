"""Tekrarlanabilir tarama ölçümü. İzleme ve süre ayrı koşularda alınır."""
import csv
import os
import statistics as stats
import subprocess as sp
import tempfile
import time
from pathlib import Path

os.environ["LC_ALL"] = "C"
out = Path("evidence")
out.mkdir(exist_ok=True)


def run(root):
    for group in range(20):
        folder = root / str(group)
        folder.mkdir()
        for number in range(100):
            (folder / f"{number}.tmp").touch()
    methods = ["fts", "getdents"]
    baseline = None
    for method in methods:
        rows = sorted(sp.check_output(["./scan", method, root]).split(b"\0")[:-1])
        assert len(rows) == 2000
        if baseline is not None:
            assert baseline == rows
        baseline = rows
    results = []
    for repeat in range(1, 6):
        for method in methods:
            cmd = ["./scan", method, root]
            prefix = out / f"{method}-{repeat}"
            start = time.perf_counter()
            sp.run(cmd, check=True, stdout=sp.DEVNULL)
            elapsed = (time.perf_counter() - start) * 1000
            sp.run(["strace", "-f", "-c", "-o", f"{prefix}.trace", *cmd],
                   check=True, stdout=sp.DEVNULL)
            trace = prefix.with_suffix(".trace").read_text().splitlines()
            calls = int(trace[-1].split()[3])
            sp.run(["/usr/bin/time", "-v", "-o", f"{prefix}.time", *cmd],
                   check=True, stdout=sp.DEVNULL)
            results.append([method, repeat, len(rows), round(elapsed, 3), calls])
        methods.reverse()
    with (out / "runs.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["method", "run", "files", "ms", "calls"])
        writer.writerows(results)
    for method in methods:
        for index, unit in [(3, "ms"), (4, "calls")]:
            values = [row[index] for row in results if row[0] == method]
            print(method, unit, round(stats.mean(values), 3), "+/-", round(stats.stdev(values), 3))
    sp.run(["strace", "-f", "-c", "-o", out / "preview.trace", "python3",
            "temiz.py", root], stdout=sp.DEVNULL, check=True)
    sp.run(["/usr/bin/time", "-v", "-o", out / "preview.time", "python3",
            "temiz.py", root], stdout=sp.DEVNULL, check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path.home()) as temp:
        run(Path(temp))
