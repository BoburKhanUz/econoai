"""Deep Research (S5-4): plan → search → write → synthesize → check ⇄ revise → assemble (LangGraph, ADR-016).

LangGraph is imported only inside this package (ADR-005). The graph runs in the worker (`deep_research` job);
`runs.py` stores the run, its progress and its result in `research_runs`.
"""
