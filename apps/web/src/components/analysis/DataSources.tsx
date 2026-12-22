"use client";

import { useRef, useState } from "react";

import { IconUpload } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, type DatasetInfo } from "@/lib/api";

const t = uz.analysis;
const INDICATORS = Object.keys(t.indicators);
const MAX_INDICATORS = 5;

export function UploadDataset({ onCreated }: { onCreated: (d: DatasetInfo) => void }) {
  const [confidential, setConfidential] = useState(false);
  const [longFormat, setLongFormat] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    try {
      onCreated(await api.uploadDataset(file, confidential, longFormat));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div>
      <div className="row upload-row">
        <label className="button file-button">
          <IconUpload size={16} />
          {uploading ? t.uploading : t.upload}
          <input
            ref={fileRef}
            type="file"
            accept=".csv,.tsv,.txt,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            disabled={uploading}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void upload(file);
            }}
            data-testid="dataset-upload"
          />
        </label>
        <label className="check">
          <input type="checkbox" checked={confidential} onChange={(e) => setConfidential(e.target.checked)} />
          {t.confidentialUpload}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={longFormat}
            onChange={(e) => setLongFormat(e.target.checked)}
            disabled={uploading}
            aria-describedby="long-format-hint"
            data-testid="dataset-long-format"
          />
          {t.longFormat}
        </label>
      </div>
      <p id="long-format-hint" className="muted small">
        {t.longFormatHint}
      </p>
      {error && (
        <p className="error" role="alert" data-testid="upload-error">
          {error}
        </p>
      )}
    </div>
  );
}

export function WorldBankImport({ onCreated }: { onCreated: (d: DatasetInfo) => void }) {
  const [picked, setPicked] = useState<string[]>(["FP.CPI.TOTL.ZG"]);
  const [custom, setCustom] = useState("");
  const [countries, setCountries] = useState("UZB");
  const [from, setFrom] = useState(2000);
  const [to, setTo] = useState(2024);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    const indicators = [...picked, ...custom.split(/[\s,;]+/).filter(Boolean).map((c) => c.toUpperCase())];
    if (!indicators.length) {
      setError(t.wbNeedIndicator);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onCreated(
        await api.importWorldBank({
          indicators: [...new Set(indicators)],
          countries: countries.split(/[\s,;]+/).filter(Boolean).map((c) => c.toUpperCase()),
          year_from: from,
          year_to: to,
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="wb-form"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      {/* The title is the <summary> of the collapsible block around this form (AnalysisApp). */}
      <p className="muted small">{t.wbIntro}</p>
      <fieldset className="checks">
        <legend>{t.wbIndicators}</legend>
        {INDICATORS.map((code) => (
          <label key={code} className="check">
            <input
              type="checkbox"
              checked={picked.includes(code)}
              disabled={!picked.includes(code) && picked.length >= MAX_INDICATORS}
              onChange={(e) => setPicked(e.target.checked ? [...picked, code] : picked.filter((c) => c !== code))}
            />
            <span>
              {t.indicators[code]} <code className="muted small">{code}</code>
            </span>
          </label>
        ))}
      </fieldset>
      <div className="row">
        <label className="field">
          {t.wbCustom}
          <input value={custom} onChange={(e) => setCustom(e.target.value)} placeholder={t.wbCustomHint} />
        </label>
        <label className="field">
          {t.wbCountries}
          <input value={countries} onChange={(e) => setCountries(e.target.value)} placeholder={t.wbCountriesHint} data-testid="wb-countries" />
        </label>
        <label className="field narrow">
          {t.wbFrom}
          <input type="number" min={1960} max={2100} value={from} onChange={(e) => setFrom(Number(e.target.value))} />
        </label>
        <label className="field narrow">
          {t.wbTo}
          <input type="number" min={1960} max={2100} value={to} onChange={(e) => setTo(Number(e.target.value))} />
        </label>
      </div>
      <div className="row">
        <button type="submit" disabled={busy} data-testid="wb-import">
          {busy ? t.wbImporting : t.wbImport}
        </button>
      </div>
      {error && (
        <p className="error" role="alert" data-testid="wb-error">
          {error}
        </p>
      )}
    </form>
  );
}
