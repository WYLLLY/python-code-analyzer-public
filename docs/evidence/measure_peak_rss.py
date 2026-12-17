"""Measure analyzer peak RSS on isolated synthetic repositories (Linux/macOS)."""

import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

PROFILES = {"wide": (6000, 0), "sparse": (2400, 2), "dense": (360, 359)}
CAPS = (800, 2000)
RUNS = 3
WORKER = """
import json
import resource
import sys
from pathlib import Path

from python_code_analyzer.analysis import analyze
from python_code_analyzer.models import AnalysisOptions

root, *caps = sys.argv[1:]
options = (
    AnalysisOptions(max_files=int(caps[0]), max_references=int(caps[1]))
    if caps else AnalysisOptions()
)
report = analyze(Path(root), options)
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(json.dumps({
    "rss_kib": round(rss / 1024) if sys.platform == "darwin" else rss,
    "status": report.status,
    "files": report.files_discovered,
    "references": len(report.imports),
    "diagnostics": sorted({d.code for d in report.diagnostics if d.severity == "error"}),
}))
"""


def build_fixture(root: Path, file_count: int, imports_per_file: int) -> None:
    for source in range(file_count):
        imports = "".join(
            f"import m{(source + offset) % file_count:05d}\n"
            for offset in range(1, imports_per_file + 1)
        )
        (root / f"m{source:05d}.py").write_text(f"{imports}VALUE = {source}\n", encoding="utf-8")


def main() -> None:
    if sys.platform not in {"darwin", "linux"}:
        raise SystemExit("ru_maxrss units are supported by this script only on macOS and Linux")
    repo = Path(__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": str(repo / "src"), "PYTHONHASHSEED": "0"}
    print(f"{platform.platform()} | Python {platform.python_version()} | {RUNS} runs per mode")
    print(f"caps: --max-files {CAPS[0]} --max-references {CAPS[1]}")
    for profile, (file_count, imports_per_file) in PROFILES.items():
        with tempfile.TemporaryDirectory(prefix="analyzer-rss-") as directory:
            build_fixture(Path(directory), file_count, imports_per_file)
            for mode, caps in (("uncapped", ()), ("capped", CAPS)):
                runs = [
                    json.loads(
                        subprocess.check_output(
                            [sys.executable, "-c", WORKER, directory, *map(str, caps)],
                            env=env,
                            text=True,
                        )
                    )
                    for _ in range(RUNS)
                ]
                rss = [run.pop("rss_kib") for run in runs]
                if not all(run == runs[0] for run in runs):
                    raise RuntimeError(f"Inconsistent analyzer results for {profile}/{mode}")
                files = min(file_count, CAPS[0]) if caps else file_count
                references = files * imports_per_file
                diagnostics = []
                if caps and files < file_count:
                    diagnostics.append("file_budget_exceeded")
                if caps and references > CAPS[1]:
                    diagnostics.append("reference_budget_exceeded")
                    references = CAPS[1]
                expected = {
                    "status": "partial" if diagnostics else "complete",
                    "files": files,
                    "references": references,
                    "diagnostics": diagnostics,
                }
                if runs[0] != expected:
                    raise RuntimeError(
                        f"Unexpected analyzer results for {profile}/{mode}: {runs[0]}"
                    )
                print(
                    f"{profile:6} {mode:8} {runs[0]} | "
                    f"RSS KiB: median {statistics.median(rss):g}; runs {rss}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
