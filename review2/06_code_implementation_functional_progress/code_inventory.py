"""Inventory of the working implementation: modules, lines of code, functions, API endpoints and tests.

Outputs -> outputs/: code_inventory.csv, code_by_area.csv, api_endpoints.csv, test_cases.csv, inventory_summary.json
Run:  python review2/06_code_implementation_functional_progress/code_inventory.py
"""
import ast, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import ROOT, out_dir  # noqa: E402
import pandas as pd  # noqa: E402

OUT = out_dir(__file__)
AREAS = [("astraquant/inst", "Platform services (security, risk, execution, data quality, audit, AI ops)"),
         ("astraquant", "Core engine (data, features, regimes, strategies, live + fast inference)"),
         ("pretest", "Research + model training scripts"), ("server", "FastAPI backend"), ("web", "Web trading terminal (JS/HTML/CSS)"),
         ("tests", "Automated tests (pytest)"), ("review2", "Review 2 evidence scripts"), (".", "Top-level runners")]
SKIP = {"__pycache__", "node_modules", "outputs", "data_cache", ".git", "slides", "pretest/results", "pretest/models"}

rows = []
for p in sorted(ROOT.rglob("*")):
    rel = p.relative_to(ROOT).as_posix()
    if p.suffix not in {".py", ".js", ".html", ".css", ".sql"} or any(s in rel.split("/") or rel.startswith(s + "/") for s in SKIP):
        continue
    if rel.startswith("slides/"):
        continue
    text = p.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    code = [l for l in lines if l.strip() and not l.strip().startswith(("#", "//"))]
    funcs = classes = 0
    if p.suffix == ".py":
        try:
            tree = ast.parse(text)
            funcs = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(tree))
            classes = sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree))
        except SyntaxError:
            pass
    elif p.suffix == ".js":
        funcs = len(re.findall(r"\bfunction\b|=>", text))
    area = next((a for a, _ in AREAS if (a == "." and "/" not in rel) or rel.startswith(a + "/")), None)
    if area is None:
        continue
    rows.append(dict(file=rel, area=area, language=p.suffix[1:], lines=len(lines), code_lines=len(code), functions=funcs, classes=classes))
INV = pd.DataFrame(rows)
INV.to_csv(OUT / "code_inventory.csv", index=False)
BY = INV.groupby("area").agg(files=("file", "size"), lines=("lines", "sum"), code_lines=("code_lines", "sum"), functions=("functions", "sum")).reset_index()
BY["description"] = BY.area.map(dict(AREAS))
BY.sort_values("lines", ascending=False).to_csv(OUT / "code_by_area.csv", index=False)
print(BY.sort_values("lines", ascending=False).to_string(index=False))

eps = []
for f in sorted((ROOT / "server").glob("*.py")):
    src = f.read_text(encoding="utf-8")
    prefix = {m.group(1): m.group(2) for m in re.finditer(r'(\w+)\s*=\s*APIRouter\(\s*prefix\s*=\s*"([^"]*)"', src)}
    for m in re.finditer(r'@(\w+)\.(get|post|put|delete|patch|websocket)\(\s*"([^"]+)"', src):
        eps.append(dict(file=f.name, method=m.group(2).upper(), path=prefix.get(m.group(1), "") + m.group(3)))
E = pd.DataFrame(eps)
E.to_csv(OUT / "api_endpoints.csv", index=False)

tests = []
for f in sorted((ROOT / "tests").glob("test_*.py")):
    for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
            tests.append(dict(file=f.name, test=n.name, purpose=(ast.get_docstring(n) or "").split("\n")[0]))
TT = pd.DataFrame(tests)
TT.to_csv(OUT / "test_cases.csv", index=False)
summary = dict(files=len(INV), total_lines=int(INV.lines.sum()), code_lines=int(INV.code_lines.sum()),
               python_files=int((INV.language == "py").sum()), functions=int(INV.functions.sum()), classes=int(INV.classes.sum()),
               api_endpoints=len(E), endpoints_by_method=E.method.value_counts().to_dict(), test_cases=len(TT),
               web_pages=len(re.findall(r'data-r="', (ROOT / "web" / "index.html").read_text(encoding="utf-8"))))
json.dump(summary, open(OUT / "inventory_summary.json", "w"), indent=2)
print(json.dumps(summary, indent=1))
