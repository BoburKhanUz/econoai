"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type DatasetInfo, type ToolName } from "@/lib/api";
import { columnLabels, columnOption } from "@/lib/columnLabels";
import { guessTimeColumn, measureColumns } from "@/lib/toolDefaults";

const t = uz.analysis;
const f = t.fields;
const TOOLS: ToolName[] = ["describe", "correlation", "ols", "panel", "forecast", "unit_root", "granger"];

function Checks({
  label,
  options,
  value,
  onChange,
  labels,
  testid,
}: {
  label: string;
  options: string[];
  value: string[];
  onChange: (v: string[]) => void;
  labels?: Record<string, string>;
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
          {labels?.[o] ?? o}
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
  // SIAT columns are `siat_<id>`: pickers show the indicator name from the source metadata next to it.
  const meanings = columnLabels(dataset);
  const col = Object.fromEntries(all.map((c) => [c, columnOption(c, meanings)]));
  const guessTime = guessTimeColumn(timeLike);
  const measures = measureColumns(numeric, guessTime);

  const [tool, setTool] = useState<ToolName>("describe");
  const [columns, setColumns] = useState<string[]>([]);
  const [method, setMethod] = useState("pearson");
  const [y, setY] = useState(measures[0] ?? "");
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
  const [trend, setTrend] = useState("c");
  const [adfLag, setAdfLag] = useState("");
  const [differences, setDifferences] = useState(true);
  const [grangerX, setGrangerX] = useState(measures[1] ?? "");
  const [grangerLag, setGrangerLag] = useState(2);
  const [grangerDiff, setGrangerDiff] = useState(false);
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
      case "unit_root":
        return {
          columns: columns.filter((c) => c !== time),
          time: time || null,
          trend,
          max_lag: adfLag === "" ? null : Number(adfLag),
          differences,
        };
      case "granger":
        return { y, x: grangerX, time: time || null, max_lag: grangerLag, differences: grangerDiff };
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

  const xOptions = measures.filter((c) => c !== y);
  return (
    <form
      className="tool-form"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <Select label={t.tool} value={tool} options={TOOLS} labels={t.tools} onChange={(v) => setTool(v as ToolName)} testid="tool-select" />

      {tool === "describe" && <Checks label={f.columns} options={all} value={columns} labels={col} onChange={setColumns} />}
      {tool === "correlation" && (
        <>
          <Checks label={f.corrColumns} options={numeric} value={columns} labels={col} onChange={setColumns} />
          <Select label={f.method} value={method} options={["pearson", "spearman"]} labels={t.options} onChange={setMethod} />
        </>
      )}
      {(tool === "ols" || tool === "panel") && (
        <>
          <Select label={f.y} value={y} options={numeric} labels={col} onChange={setY} testid="y-select" />
          <Checks label={f.x} options={xOptions} value={x.filter((c) => c !== y)} labels={col} onChange={setX} testid="x-checks" />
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
          <Select label={f.entity} value={entity} options={all} labels={col} onChange={setEntity} allowNone />
          <Select label={f.time} value={time} options={all} labels={col} onChange={setTime} allowNone />
          <Select label={f.model} value={model} options={["compare", "fe", "re", "pooled"]} labels={t.options} onChange={setModel} />
          <label className="check">
            <input type="checkbox" checked={timeEffects} onChange={(e) => setTimeEffects(e.target.checked)} />
            {f.timeEffects}
          </label>
        </>
      )}
      {tool === "forecast" && (
        <>
          <Select label={f.value} value={y} options={numeric} labels={col} onChange={setY} testid="value-select" />
          <Select label={f.timeOptional} value={time} options={timeLike} labels={col} onChange={setTime} allowNone testid="time-select" />
          <label className="field">
            {f.horizon}
            <input type="number" min={1} max={36} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} />
          </label>
          <Select label={f.method} value={fcMethod} options={["auto", "arima", "ets", "naive"]} labels={t.options} onChange={setFcMethod} />
          <Select label={f.confidence} value={confidence} options={["0.8", "0.9", "0.95", "0.99"]} onChange={setConfidence} />
        </>
      )}
      {tool === "unit_root" && (
        <>
          <Checks label={f.adfColumns} options={numeric.filter((c) => c !== time)} value={columns} labels={col} onChange={setColumns} testid="adf-checks" />
          <Select label={f.timeOptional} value={time} options={timeLike} labels={col} onChange={setTime} allowNone />
          <Select label={f.trend} value={trend} options={["c", "ct"]} labels={t.options} onChange={setTrend} />
          <Select
            label={f.adfLag}
            value={adfLag}
            options={["", "0", "1", "2", "3", "4"]}
            labels={{ "": t.options.aic }}
            onChange={setAdfLag}
          />
          <label className="check">
            <input type="checkbox" checked={differences} onChange={(e) => setDifferences(e.target.checked)} />
            {f.adfDifferences}
          </label>
        </>
      )}
      {tool === "granger" && (
        <>
          <Select label={f.grangerY} value={y} options={numeric} labels={col} onChange={setY} testid="granger-y" />
          <Select label={f.grangerX} value={grangerX} options={numeric.filter((c) => c !== y)} labels={col} onChange={setGrangerX} testid="granger-x" />
          <Select label={f.timeOptional} value={time} options={timeLike} labels={col} onChange={setTime} allowNone />
          <label className="field">
            {f.grangerLag}
            <input type="number" min={1} max={8} value={grangerLag} onChange={(e) => setGrangerLag(Number(e.target.value))} />
          </label>
          <label className="check">
            <input type="checkbox" checked={grangerDiff} onChange={(e) => setGrangerDiff(e.target.checked)} />
            {f.grangerDifferences}
          </label>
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
