"""Runs the full automated test suite and saves a report.

Outputs -> outputs/: test_report.xml (JUnit), test_results.csv, test_summary.json
Run:  python review2/06_code_implementation_functional_progress/run_tests.py      (~1 min)
"""
import json, subprocess, sys, time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import ROOT, out_dir  # noqa: E402
import pandas as pd  # noqa: E402

OUT = out_dir(__file__)
xml = OUT / "test_report.xml"
t0 = time.time()
proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml}", "tests"],
                      cwd=ROOT, capture_output=True, text=True)
print(proc.stdout[-1500:])
rows = []
for case in ET.parse(xml).getroot().iter("testcase"):
    status = "failed" if case.find("failure") is not None or case.find("error") is not None else "skipped" if case.find("skipped") is not None else "passed"
    rows.append(dict(test=case.get("name"), module=case.get("classname"), seconds=float(case.get("time", 0)), status=status))
R = pd.DataFrame(rows)
R.to_csv(OUT / "test_results.csv", index=False)
summary = dict(total=len(R), passed=int((R.status == "passed").sum()), failed=int((R.status == "failed").sum()),
               skipped=int((R.status == "skipped").sum()), wall_seconds=round(time.time() - t0, 1), exit_code=proc.returncode,
               python=sys.version.split()[0], run_at=time.strftime("%Y-%m-%d %H:%M:%S"))
json.dump(summary, open(OUT / "test_summary.json", "w"), indent=2)
print(summary)
