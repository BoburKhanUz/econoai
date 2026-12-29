"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type DatasetInfo, type ToolName } from "@/lib/api";
import { columnLabels, columnOption } from "@/lib/columnLabels";
import { guessTimeColumn, measureColumns } from "@/lib/toolDefaults";

const t = uz.analysis;
const f = t.fields;
const v = uz.analysisVar;
const mm = uz.analysisMethods;
const pf = uz.analysisProfit;
/** `dynamics` is chosen by rule for a question about data the program loaded: it has no form. */
type FormTool = Exclude<ToolName, "dynamics">;
const TOOLS: FormTool[] = [
  "describe",
  "correlation",
  "ols",
  "panel",
  "forecast",
  "unit_root",
  "granger",
  "var",
  "irf",
  "cointegration",
  "fevd",
  "engle_granger",
  "did",
  "profitability",
];
const LAG_CHOICES = ["", "1", "2", "3", "4", "6", "8", "12"];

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
        {/* a value of a stored run that this list does not offer is still shown as it is */}
        {(value === "" || options.includes(value) ? options : [...options, value]).map((o) => (
          <option key={o} value={o}>
            {labels?.[o] ?? o}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Parameters of a stored run read back into the form; anything missing keeps the form's own default. */
function presets(run: AnalysisRun | null | undefined) {
  const p = run?.params ?? {};
  const names = (v: unknown) => (Array.isArray(v) ? v.filter((c): c is string => typeof c === "string") : []);
  return {
    run,
    // «Ko‘rsatkich dinamikasi» has no form: its series is offered as a forecast.
    tool: (run ? (run.tool === "dynamics" ? "forecast" : run.tool) : "describe") as FormTool,
    text: (key: string, otherwise: string) => {
      if (!run || !(key in p)) return otherwise;
      const v = p[key];
      return v === null || v === undefined ? "" : String(v);
    },
    number: (key: string, otherwise: number) => (typeof p[key] === "number" ? p[key] : otherwise),
    flag: (key: string, otherwise: boolean) => (typeof p[key] === "boolean" ? p[key] : otherwise),
    names: (key: string) => names(p[key]),
    first: names(p.columns)[0],
  };
}

export function ToolForm({
  dataset,
  onRun,
  initial,
}: {
  dataset: DatasetInfo;
  onRun: (run: AnalysisRun) => void;
  /** «Modelni o‘zgartirish»: start from this run's model and parameters */
  initial?: AnalysisRun | null;
}) {
  const all = dataset.columns.map((c) => c.name);
  const numeric = dataset.columns.filter((c) => c.type === "integer" || c.type === "numeric").map((c) => c.name);
  const timeLike = dataset.columns.filter((c) => c.type !== "text" && c.type !== "numeric").map((c) => c.name);
  // SIAT columns are `siat_<id>`: pickers show the indicator name from the source metadata next to it.
  const meanings = columnLabels(dataset);
  const col = Object.fromEntries(all.map((c) => [c, columnOption(c, meanings)]));
  const guessTime = guessTimeColumn(timeLike);
  const measures = measureColumns(numeric, guessTime);

  const [was] = useState(() => presets(initial));
  const has = (...tools: ToolName[]) => was.run !== undefined && was.run !== null && tools.includes(was.run.tool);
  const [tool, setTool] = useState<FormTool>(was.tool);
  const [columns, setColumns] = useState<string[]>(has("describe", "correlation", "unit_root") ? was.names("columns") : []);
  const [method, setMethod] = useState(has("correlation") ? was.text("method", "pearson") : "pearson");
  const [y, setY] = useState(was.text("y", was.text("value", (has("dynamics") && was.first) || (measures[0] ?? ""))));
  const [x, setX] = useState<string[]>(was.names("x"));
  const [robust, setRobust] = useState(was.text("robust", "HC1"));
  const [logY, setLogY] = useState(was.flag("log_y", false));
  const [entity, setEntity] = useState(was.text("entity", all.find((c) => !numeric.includes(c)) ?? ""));
  const [time, setTime] = useState(was.text("time", guessTime));
  const [model, setModel] = useState(was.text("model", "compare"));
  const [timeEffects, setTimeEffects] = useState(was.flag("time_effects", false));
  const [horizon, setHorizon] = useState(has("forecast") ? was.number("horizon", 5) : 5);
  const [fcMethod, setFcMethod] = useState(has("forecast") ? was.text("method", "auto") : "auto");
  const [confidence, setConfidence] = useState(was.text("confidence", "0.95"));
  const [trend, setTrend] = useState(has("unit_root") ? was.text("trend", "c") : "c");
  const [adfLag, setAdfLag] = useState(has("unit_root") ? was.text("max_lag", "") : "");
  const [differences, setDifferences] = useState(has("unit_root") ? was.flag("differences", true) : true);
  const [grangerX, setGrangerX] = useState(has("granger", "engle_granger") ? was.text("x", "") : (measures[1] ?? ""));
  const [grangerLag, setGrangerLag] = useState(has("granger") ? was.number("max_lag", 2) : 2);
  const [grangerDiff, setGrangerDiff] = useState(has("granger") && was.flag("differences", false));
  // VAR / IRF / Johansen: the order of the ticked series is the Cholesky order of the impulse responses.
  const several = has("var", "irf", "fevd", "cointegration");
  const [varCols, setVarCols] = useState<string[]>(several ? was.names("columns") : measures.slice(0, 2));
  const [varLags, setVarLags] = useState(has("var", "irf", "fevd") ? was.text("lags", "") : "");
  const [varMaxLag, setVarMaxLag] = useState(has("var", "irf", "fevd") ? was.text("max_lag", "") : "");
  const [criterion, setCriterion] = useState(was.text("criterion", "aic"));
  const [varDiff, setVarDiff] = useState(has("var", "irf", "fevd") && was.flag("differences", false));
  const [irfHorizon, setIrfHorizon] = useState(has("irf", "fevd") ? was.number("horizon", 10) : 10);
  const [impulse, setImpulse] = useState(was.text("impulse", ""));
  const [response, setResponse] = useState(was.text("response", ""));
  const [detOrder, setDetOrder] = useState(was.text("det_order", "0"));
  const [johLags, setJohLags] = useState(has("cointegration") ? was.text("lags", "") : "");
  // Engle–Granger and difference-in-differences
  const [egTrend, setEgTrend] = useState(has("engle_granger") ? was.text("trend", "c") : "c");
  const [egLags, setEgLags] = useState(has("engle_granger") ? was.text("lags", "") : "");
  const [treated, setTreated] = useState(was.text("treated", ""));
  const [postMode, setPostMode] = useState(was.text("treatment_start", "") ? "start" : "column");
  const [post, setPost] = useState(was.text("post", ""));
  const [treatmentStart, setTreatmentStart] = useState(was.text("treatment_start", ""));
  const [controls, setControls] = useState<string[]>(was.names("controls"));
  const [fixedEffects, setFixedEffects] = useState(was.flag("fixed_effects", false));
  // profitability: revenue and cost columns, optional product/period/area/output, fixed costs for break-even
  const [revenue, setRevenue] = useState(was.text("revenue", ""));
  const [costs, setCosts] = useState<string[]>(was.names("costs"));
  const [group, setGroup] = useState(was.text("group", ""));
  const [area, setArea] = useState(was.text("area", ""));
  const [output, setOutput] = useState(was.text("output", ""));
  const [fixedCosts, setFixedCosts] = useState<string[]>(was.names("fixed_costs"));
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
      case "var":
      case "irf":
      case "fevd": {
        const columns = varCols.filter((c) => c !== time);
        const base = {
          columns,
          time: time || null,
          lags: varLags === "" ? null : Number(varLags),
          max_lag: varMaxLag === "" ? null : Number(varMaxLag),
          criterion,
          differences: varDiff,
        };
        if (tool === "var") return base;
        if (tool === "fevd") return { ...base, horizon: irfHorizon };
        return {
          ...base,
          horizon: irfHorizon,
          impulse: columns.includes(impulse) ? impulse : null,
          response: columns.includes(response) ? response : null,
        };
      }
      case "cointegration":
        return {
          columns: varCols.filter((c) => c !== time),
          time: time || null,
          det_order: Number(detOrder),
          lags: johLags === "" ? null : Number(johLags),
        };
      case "engle_granger":
        return { y, x: grangerX, time: time || null, trend: egTrend, lags: egLags === "" ? null : Number(egLags) };
      case "did":
        return {
          y,
          treated,
          post: postMode === "column" ? post || null : null,
          treatment_start: postMode === "start" && treatmentStart !== "" ? Number(treatmentStart) : null,
          time: time || null,
          entity: entity || null,
          controls: controls.filter((c) => ![y, treated, post].includes(c)),
          fixed_effects: fixedEffects,
        };
      case "profitability": {
        const picked = costs.filter((c) => c !== revenue);
        return {
          revenue,
          costs: picked,
          group: group || null,
          time: time || null,
          area: area || null,
          output: output || null,
          fixed_costs: output ? fixedCosts.filter((c) => picked.includes(c)) : [],
        };
      }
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
      <Select label={t.tool} value={tool} options={TOOLS} labels={t.tools} onChange={(v) => setTool(v as FormTool)} testid="tool-select" />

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
      {(tool === "var" || tool === "irf" || tool === "fevd" || tool === "cointegration") && (
        <>
          <Checks
            label={v.fields.columns}
            options={numeric.filter((c) => c !== time)}
            value={varCols.filter((c) => c !== time)}
            labels={col}
            onChange={setVarCols}
            testid="var-checks"
          />
          <Select label={f.timeOptional} value={time} options={timeLike} labels={col} onChange={setTime} allowNone />
        </>
      )}
      {(tool === "var" || tool === "irf" || tool === "fevd") && (
        <>
          <Select
            label={v.fields.lags}
            value={varLags}
            options={LAG_CHOICES}
            labels={{ "": v.options.autoLag }}
            onChange={setVarLags}
            testid="var-lags"
          />
          {varLags === "" && (
            <>
              <Select
                label={v.fields.criterion}
                value={criterion}
                options={["aic", "bic"]}
                labels={{ aic: v.options.aicName, bic: v.options.bic }}
                onChange={setCriterion}
              />
              <Select
                label={v.fields.maxLag}
                value={varMaxLag}
                options={LAG_CHOICES}
                labels={{ "": v.options.autoMax }}
                onChange={setVarMaxLag}
              />
            </>
          )}
          <label className="check">
            <input type="checkbox" checked={varDiff} onChange={(e) => setVarDiff(e.target.checked)} />
            {v.fields.differences}
          </label>
        </>
      )}
      {tool === "irf" && (
        <>
          <label className="field">
            {v.fields.horizon}
            <input type="number" min={1} max={40} value={irfHorizon} onChange={(e) => setIrfHorizon(Number(e.target.value))} />
          </label>
          <Select
            label={v.fields.impulse}
            value={impulse}
            options={["", ...varCols.filter((c) => c !== time)]}
            labels={{ ...col, "": v.fields.all }}
            onChange={setImpulse}
          />
          <Select
            label={v.fields.response}
            value={response}
            options={["", ...varCols.filter((c) => c !== time)]}
            labels={{ ...col, "": v.fields.all }}
            onChange={setResponse}
          />
          <p className="muted small">{v.fields.cholesky}</p>
        </>
      )}
      {tool === "fevd" && (
        <>
          <label className="field">
            {mm.fields.fevdHorizon}
            <input type="number" min={1} max={40} value={irfHorizon} onChange={(e) => setIrfHorizon(Number(e.target.value))} />
          </label>
          <p className="muted small">{v.fields.cholesky}</p>
        </>
      )}
      {tool === "engle_granger" && (
        <>
          <Select label={mm.fields.egY} value={y} options={numeric} labels={col} onChange={setY} testid="eg-y" />
          <Select label={mm.fields.egX} value={grangerX} options={numeric.filter((c) => c !== y)} labels={col} onChange={setGrangerX} testid="eg-x" />
          <Select label={f.timeOptional} value={time} options={timeLike} labels={col} onChange={setTime} allowNone />
          <Select label={mm.fields.egTrend} value={egTrend} options={["c", "ct"]} labels={{ c: mm.options.egC, ct: mm.options.egCt }} onChange={setEgTrend} />
          <Select
            label={mm.fields.egLags}
            value={egLags}
            options={["", "0", "1", "2", "3", "4", "6", "8"]}
            labels={{ "": t.options.aic }}
            onChange={setEgLags}
          />
        </>
      )}
      {tool === "did" && (
        <>
          <Select label={mm.fields.didY} value={y} options={numeric} labels={col} onChange={setY} testid="did-y" />
          <Select label={mm.fields.treated} value={treated} options={numeric.filter((c) => c !== y)} labels={col} onChange={setTreated} allowNone testid="did-treated" />
          <Select label={f.time} value={time} options={all} labels={col} onChange={setTime} allowNone />
          <Select
            label={mm.fields.postMode}
            value={postMode}
            options={["column", "start"]}
            labels={{ column: mm.options.postColumn, start: mm.options.postStart }}
            onChange={setPostMode}
          />
          {postMode === "column" ? (
            <Select label={mm.fields.post} value={post} options={numeric.filter((c) => c !== y && c !== treated)} labels={col} onChange={setPost} allowNone testid="did-post" />
          ) : (
            <label className="field">
              {mm.fields.treatmentStart}
              <input type="number" value={treatmentStart} onChange={(e) => setTreatmentStart(e.target.value)} data-testid="did-start" />
            </label>
          )}
          <Select label={mm.fields.entityCluster} value={entity} options={all} labels={col} onChange={setEntity} allowNone />
          <Checks
            label={mm.fields.controls}
            options={numeric.filter((c) => ![y, treated, post, time].includes(c))}
            value={controls}
            labels={col}
            onChange={setControls}
          />
          <label className="check">
            <input type="checkbox" checked={fixedEffects} onChange={(e) => setFixedEffects(e.target.checked)} />
            {mm.fields.fixedEffects}
          </label>
        </>
      )}
      {tool === "profitability" && (
        <>
          <Select label={pf.fields.revenue} value={revenue} options={numeric} labels={col} onChange={setRevenue} allowNone testid="profit-revenue" />
          <Checks label={pf.fields.costs} options={numeric.filter((c) => c !== revenue)} value={costs} labels={col} onChange={setCosts} testid="profit-costs" />
          <p className="muted small">{pf.fields.hint}</p>
          <Select label={pf.fields.group} value={group} options={all.filter((c) => c !== revenue && !costs.includes(c))} labels={col} onChange={setGroup} allowNone testid="profit-group" />
          <Select label={pf.fields.time} value={time} options={all.filter((c) => c !== revenue && !costs.includes(c))} labels={col} onChange={setTime} allowNone />
          <Select label={pf.fields.area} value={area} options={numeric.filter((c) => c !== revenue && !costs.includes(c))} labels={col} onChange={setArea} allowNone />
          <Select label={pf.fields.output} value={output} options={numeric.filter((c) => c !== revenue && !costs.includes(c))} labels={col} onChange={setOutput} allowNone testid="profit-output" />
          {output && costs.length > 1 && (
            <Checks label={pf.fields.fixedCosts} options={costs.filter((c) => c !== revenue)} value={fixedCosts} labels={col} onChange={setFixedCosts} testid="profit-fixed" />
          )}
        </>
      )}
      {tool === "cointegration" && (
        <>
          <Select label={v.fields.detOrder} value={detOrder} options={["0", "-1"]} labels={v.options} onChange={setDetOrder} />
          <Select
            label={v.fields.johansenLags}
            value={johLags}
            options={["", "2", "3", "4", "6", "8"]}
            labels={{ "": v.options.autoLag }}
            onChange={setJohLags}
          />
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
