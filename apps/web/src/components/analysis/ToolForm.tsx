"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type DatasetInfo, type ToolName } from "@/lib/api";

const t = uz.analysis;
const f = t.fields;
const TOOLS: ToolName[] = ["describe", "correlation", "ols", "panel", "forecast"];

function Checks({
  label,
  options,
  value,
  onChange,
  testid,
}: {
  label: string;
  options: string[];
  value: string[];
  onChange: (v: string[]) => void;
  testid?: string;
}) {
  return (
    <fieldset className="checks" data-testid={testid}>
      <legend>{label}</legend>
      {options.map((o) => (
        <label key={o} className="check">
          <input
            type="checkbox"
            checked={value.includes(o)}
            onChange={(e) => onChange(e.target.checked ? [...value, o] : value.filter((x) => x !== o))}
          />
          {o}
        </label>
      ))}
    </fieldset>
  );
}

function Select({
  label,
  value,
  options,
  onChange,
  allowNone = false,
  labels,
  testid,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
  allowNone?: boolean;
  labels?: Record<string, string>;
  testid?: string;
}) {
  return (
    <label className="field">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} data-testid={testid}>
        {allowNone && <option value="">{f.none}</option>}
        {options.map((o) => (
          <option key={o} value={o}>
            {labels?.[o] ?? o}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ToolForm({ dataset, onRun }: { dataset: DatasetInfo; onRun: (run: AnalysisRun) => void }) {
  const all = dataset.columns.map((c) => c.name);
  const numeric = dataset.columns.filter((c) => c.type === "integer" || c.type === "numeric").map((c) => c.name);
  const timeLike = dataset.columns.filter((c) => c.type !== "text" && c.type !== "numeric").map((c) => c.name);
  const guessTime = timeLike.find((c) => /yil|year|sana|date|davr|period/i.test(c)) ?? "";

  const [tool, setTool] = useState<ToolName>("describe");
  const [columns, setColumns] = useState<string[]>([]);
  const [method, setMethod] = useState("pearson");
  const [y, setY] = useState(numeric[0] ?? "");
  const [x, setX] = useState<string[]>([]);
  const [robust, setRobust] = useState("HC1");
  const [logY, setLogY] = useState(false);
  const [entity, setEntity] = useState(all.find((c) => !numeric.includes(c)) ?? "");
  const [time, setTime] = useState(guessTime);
  const [model, setModel] = useState("compare");
  const [timeEffects, setTimeEffects] = useState(false);
  const [horizon, setHorizon] = useState(5);
  const [fcMethod, setFcMethod] = useState("auto");
  const [confidence, setConfidence] = useState("0.95");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function params(): Record<string, unknown> {
    switch (tool) {
      case "describe":
        return columns.length ? { columns } : {};
      case "correlation":
        return { columns, method };
      case "ols":
        return { y, x, robust, log_y: logY };
      case "panel":
        return { y, x, entity, time, model, time_effects: timeEffects };
      case "forecast":
        return { value: y, time: time || null, horizon, method: fcMethod, confidence: Number(confidence) };
    }
  }

  async function submit() {
    setRunning(true);
    setError(null);
    try {
      onRun(await api.runTool(dataset.id, tool, params()));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setRunning(false);
    }
  }

  const xOptions = numeric.filter((c) => c !== y);
  return (
    <form
      className="tool-form"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <Select label={t.tool} value={tool} options={TOOLS} labels={t.tools} onChange={(v) => setTool(v as ToolName)} testid="tool-select" />

      {tool === "describe" && <Checks label={f.columns} options={all} value={columns} onChange={setColumns} />}
      {tool === "correlation" && (
        <>
          <Checks label={f.corrColumns} options={numeric} value={columns} onChange={setColumns} />
          <Select label={f.method} value={method} options={["pearson", "spearman"]} labels={t.options} onChange={setMethod} />
        </>
      )}
      {(tool === "ols" || tool === "panel") && (
        <>
          <Select label={f.y} value={y} options={numeric} onChange={setY} testid="y-select" />
          <Checks label={f.x} options={xOptions} value={x.filter((c) => c !== y)} onChange={setX} testid="x-checks" />
        </>
      )}
      {tool === "ols" && (
        <>
          <Select label={f.robust} value={robust} options={["HC1", "HC3", "none"]} labels={t.options} onChange={setRobust} />
          <label className="check">
            <input type="checkbox" checked={logY} onChange={(e) => setLogY(e.target.checked)} />
            {f.logY}
          </label>
        </>
      )}
      {tool === "panel" && (
        <>
          <Select label={f.entity} value={entity} options={all} onChange={setEntity} allowNone />
          <Select label={f.time} value={time} options={all} onChange={setTime} allowNone />
          <Select label={f.model} value={model} options={["compare", "fe", "re", "pooled"]} labels={t.options} onChange={setModel} />
          <label className="check">
            <input type="checkbox" checked={timeEffects} onChange={(e) => setTimeEffects(e.target.checked)} />
            {f.timeEffects}
          </label>
        </>
      )}
      {tool === "forecast" && (
        <>
          <Select label={f.value} value={y} options={numeric} onChange={setY} testid="value-select" />
          <Select label={f.timeOptional} value={time} options={timeLike} onChange={setTime} allowNone testid="time-select" />
          <label className="field">
            {f.horizon}
            <input type="number" min={1} max={36} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} />
          </label>
          <Select label={f.method} value={fcMethod} options={["auto", "arima", "ets", "naive"]} labels={t.options} onChange={setFcMethod} />
          <Select label={f.confidence} value={confidence} options={["0.8", "0.9", "0.95", "0.99"]} onChange={setConfidence} />
        </>
      )}

      <div className="row">
        <button type="submit" disabled={running} data-testid="run-tool">
          {running ? t.running : t.run}
        </button>
      </div>
      {error && (
        <p className="error" role="alert" data-testid="run-error">
          {error}
        </p>
      )}
    </form>
  );
}
