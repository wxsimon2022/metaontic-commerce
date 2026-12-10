import { useEffect, useRef, useState } from "react";
import i18n from "i18next";
import { useTranslation } from "react-i18next";
import {
  generateImage,
  getImageSettings,
  getImageTask,
  getImageTaskFile,
  type ImageSettings,
  type ImageTask,
} from "../api";
import { Icon } from "./Icon";

const field = "w-full rounded-xl border border-line bg-panel px-3 py-2.5 text-ui text-ink outline-none focus:border-accent";
const SUCCESS = new Set(["succeeded", "success", "completed", "complete", "done", "finished"]);
const TERMINAL = new Set([...SUCCESS, "failed", "failure", "error", "cancelled", "canceled", "expired"]);
const RATIOS = ["1:1", "4:3", "3:2", "16:9", "3:4", "2:3", "9:16"] as const;
type Ratio = (typeof RATIOS)[number];

export function imageGenerationPrompt(prompt: string): string {
  return prompt.trim();
}

export function imageSizeLabel(quality: "preview" | "high"): string {
  return i18n.t(quality === "high" ? "image_studio.quality_high" : "image_studio.quality_preview");
}

export function ImageStudioPage({ onBack, onOpenSettings }: { onBack: () => void; onOpenSettings: () => void }) {
  const { t } = useTranslation();
  const [settings, setSettings] = useState<ImageSettings | null>(null);
  const [prompt, setPrompt] = useState("");
  const [ratio, setRatio] = useState<Ratio>("16:9");
  const [quality, setQuality] = useState<"preview" | "high">("preview");
  const [busy, setBusy] = useState(false);
  const [task, setTask] = useState<ImageTask | null>(null);
  const [preview, setPreview] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const runRef = useRef(0);
  const mountedRef = useRef(true);
  const previewRef = useRef("");

  useEffect(() => {
    mountedRef.current = true;
    getImageSettings()
      .then((next) => {
        if (!mountedRef.current) return;
        setSettings(next);
      })
      .catch((cause) => {
        if (mountedRef.current) setError(cause instanceof Error ? cause.message : t("image_studio.error_load_settings"));
      });
    return () => {
      mountedRef.current = false;
      runRef.current += 1;
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    };
  }, []);

  const setPreviewUrl = (url: string) => {
    if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    previewRef.current = url;
    setPreview(url);
  };

  const generate = async () => {
    setError(""); setNotice("");
    const cleaned = imageGenerationPrompt(prompt);
    if (!cleaned) { setError(t("image_studio.error_prompt_required")); return; }
    if (!settings?.configured) {
      setError(t("image_studio.error_not_configured"));
      return;
    }
    const run = ++runRef.current;
    setBusy(true);
    setTask(null);
    setPreviewUrl("");
    try {
      const started = await generateImage({ prompt: cleaned, ratio, quality });
      if (run !== runRef.current) return;
      if (!started.ok || !started.task) { setError(started.error || t("image_studio.error_submit")); return; }
      let current = started.task;
      setTask(current);
      const deadline = Date.now() + Math.max(30, settings.timeout_seconds || 300) * 1000;
      while (!TERMINAL.has(current.status)) {
        if (Date.now() >= deadline) {
          setError(t("image_studio.error_timeout", { id: current.id }));
          return;
        }
        await new Promise((resolve) => window.setTimeout(resolve, 2500));
        if (run !== runRef.current || !mountedRef.current) return;
        const next = await getImageTask(current.id);
        if (run !== runRef.current || !mountedRef.current) return;
        if (!next.ok || !next.task) { setError(next.error || t("image_studio.error_query")); return; }
        current = next.task;
        setTask(current);
      }
      if (!SUCCESS.has(current.status)) {
        setError(current.error || t("image_studio.error_generate"));
        return;
      }
      const blob = await getImageTaskFile(current.id);
      if (run !== runRef.current || !mountedRef.current) return;
      setPreviewUrl(URL.createObjectURL(blob));
      setNotice(t("image_studio.generated"));
    } catch (cause) {
      if (mountedRef.current && run === runRef.current) {
        setError(cause instanceof Error ? cause.message : t("image_studio.error_request"));
      }
    } finally {
      if (mountedRef.current && run === runRef.current) setBusy(false);
    }
  };

  return <main className="flex-1 min-w-0 overflow-y-auto bg-paper px-8 py-7" data-testid="image-studio-page">
    <div className="mx-auto max-w-5xl">
      <button className="mb-5 inline-flex items-center gap-2 text-meta text-muted hover:text-ink" onClick={onBack}><Icon name="arrowLeft" size={14} />{t("image_studio.back")}</button>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold text-ink"><Icon name="image" size={22} />{t("image_studio.title")}</h1>
          <p className="mt-2 text-ui text-muted">{t("image_studio.subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          <span className={`rounded-full px-2.5 py-1 text-label ${settings?.configured ? "bg-accent/10 text-ink" : "bg-chromeHover text-muted"}`}>{settings?.configured ? t("image_studio.ready") : t("image_studio.not_configured")}</span>
          <button className="btn" onClick={onOpenSettings}>{t("image_studio.open_settings")}</button>
        </div>
      </div>

      {!settings?.configured && <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-panel px-5 py-4">
        <p className="text-ui text-ink">{t("image_studio.config_hint")}</p>
        <button className="btn" onClick={onOpenSettings}>{t("image_studio.configure")}</button>
      </div>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1.05fr)_minmax(320px,0.95fr)]">
        <section className="rounded-2xl border border-line bg-panel p-6">
          <h2 className="text-lg font-semibold text-ink">{t("image_studio.prompt_title")}</h2>
          <textarea className={field + " mt-4 min-h-52 resize-y"} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder={t("image_studio.prompt_placeholder")} />
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div><label className="mb-1 block text-meta text-muted">{t("image_studio.ratio")}</label><select className={field} value={ratio} onChange={(e) => setRatio(e.target.value as Ratio)}>{RATIOS.map((value) => <option key={value} value={value}>{value}</option>)}</select></div>
            <div><label className="mb-1 block text-meta text-muted">{t("image_studio.quality")}</label><select className={field} value={quality} onChange={(e) => setQuality(e.target.value as "preview" | "high")}><option value="preview">{imageSizeLabel("preview")} ({t("image_studio.recommended")})</option><option value="high">{imageSizeLabel("high")}</option></select></div>
          </div>
          {task && <p className="mt-4 text-meta text-muted">{t("image_studio.task_line", { id: task.id, status: statusLabel(task.status), size: task.size })}{task.error ? ` · ${task.error}` : ""}</p>}
          {error && <p role="alert" className="mt-4 rounded-lg bg-red-500/10 px-3 py-2 text-meta text-red-600">{error}</p>}
          {notice && <p role="status" className="mt-4 rounded-lg bg-accent/10 px-3 py-2 text-meta text-ink">{notice}</p>}
          <div className="mt-6 flex justify-end gap-3">
            <button className="btn" disabled={busy} onClick={() => { setPrompt(""); setTask(null); setPreviewUrl(""); setError(""); setNotice(""); }}>{t("image_studio.clear")}</button>
            <button className="btn primary" disabled={busy} onClick={() => void generate()}>{busy ? t("image_studio.generating") : t("image_studio.generate")}</button>
          </div>
        </section>

        <section className="flex min-h-[420px] flex-col rounded-2xl border border-line bg-panel p-4">
          <div className="flex items-center justify-between px-2 py-1"><h2 className="text-lg font-semibold text-ink">{t("image_studio.result")}</h2>{task?.quality && <span className="text-label text-muted">{task.ratio} · {task.quality === "high" ? "2K" : "1K"}</span>}</div>
          {preview ? <div className="flex flex-1 flex-col">
            <div className="flex flex-1 items-center justify-center overflow-hidden rounded-xl bg-paper p-3"><img src={preview} alt={t("image_studio.image_alt")} className="max-h-[560px] max-w-full rounded-lg object-contain" /></div>
            <div className="mt-3 flex justify-end"><a className="btn primary" href={preview} download={`image-${task?.id || "result"}.png`}>{t("image_studio.download")}</a></div>
          </div> : <div className="flex flex-1 flex-col items-center justify-center rounded-xl bg-paper/60 px-6 text-center"><Icon name="image" size={28} className="text-faint" /><p className="mt-3 text-ui text-muted">{busy ? t("image_studio.generating_placeholder") : t("image_studio.result_placeholder")}</p></div>}
        </section>
      </div>
    </div>
  </main>;
}

function statusLabel(status: string): string {
  if (SUCCESS.has(status)) return i18n.t("image_studio.status_done");
  if (TERMINAL.has(status)) return i18n.t("image_studio.status_failed");
  if (status === "submitted") return i18n.t("image_studio.status_submitted");
  return i18n.t("image_studio.status_processing");
}
