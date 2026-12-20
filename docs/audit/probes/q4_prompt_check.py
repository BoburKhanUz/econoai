"""Q4 check: what the interpreting model is given for the describe result of the demo file.

Run from services/api (same code the api image was built from):
  PYTHONPATH=. uv run python ../../docs/audit/probes/q4_prompt_check.py
Compares old and new rounding on the same computed result; no LLM, no database.
"""

import json
import pathlib

from app.analysis.assistant import result_for_prompt
from app.analysis.descriptive import DescribeParams, describe
from app.datasets.parsing import parse_table

name = "respublika_2010_2025.xlsx"
data = pathlib.Path(__file__).resolve().parents[3] / "demo" / "data"
parsed = parse_table((data / name).read_bytes(), name)
r = describe(parsed.frame, DescribeParams(columns=[]))
table = r.tables[0]
row = next(rw for rw in table.rows if rw[0] == "Investitsiya")
MEAN = 3  # describe numeric table: column, n, missing, mean, ...
print(f"table columns: {table.columns[:4]}")
mean = row[MEAN]
print(f"computed mean of Investitsiya: {mean!r}")
prompt = json.loads(result_for_prompt("describe", {"columns": []}, r))
prow = next(rw for rw in prompt["tables"][0]["rows"] if rw[0] == "Investitsiya")
print(f"value in the prompt now:       {prow[MEAN]!r}")
print(f"old rounding would send:       {float(f'{mean:.6g}')!r}")
