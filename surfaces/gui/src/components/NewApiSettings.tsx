import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  addModel,
  announceModelsChanged,
  createCustomProvider,
  fetchMetaOnticModels,
  getImageSettings,
  getProviders,
  getSettings,
  getVideoSettings,
  removeProvider,
  saveImageSettings,
  saveVideoSettings,
  setDefaultModel,
  setProvider,
  type ImageSettings,
  type MetaOnticModelChannel,
  type ModelSettings,
  type ProviderInfo,
  type VideoSettings,
} from "../api";

const NEWAPI = "newapi";
const NEWAPI_TITLE = "MetaOntic AI";
const METAONTIC_ENDPOINT = "https://ai.bileego.com/v1";
const CARD = "rounded-xl2 border border-line bg-panel p-5";
const INPUT =
  "mt-1 w-full px-3 py-2 rounded-lg border border-line bg-paper text-ui text-ink outline-none focus:border-accent";
const LABEL = "block text-ui font-medium text-ink";
const BTN = "text-ui px-3 py-2 rounded-lg border border-line bg-paper hover:border-lineStrong shrink-0 disabled:opacity-40";
const BTN_PRIMARY = "text-ui px-3 py-2 rounded-lg bg-accent text-white shrink-0 disabled:opacity-40";

/** Stored models carry the provider's route prefix; the form edits the bare model id. */
export function newApiModelId(value: string): string {
  return value.trim().replace(/^newapi:/, "");
}

function chatModelFrom(settings: ModelSettings): string {
  if (settings.model.startsWith(`${NEWAPI}:`)) return newApiModelId(settings.model);
  const configured = settings.models.find((model) => model.startsWith(`${NEWAPI}:`));
  return configured ? newApiModelId(configured) : "";
}

type Loaded = {
  settings: ModelSettings;
  image: ImageSettings;
  video: VideoSettings;
  providers: ProviderInfo[];
};

function ModelPicker({
  id,
  label,
  placeholder,
  value,
  options,
  error,
  loading,
  fetched,
  onChange,
  onFetch,
}: {
  id: string;
  label: string;
  placeholder: string;
  value: string;
  options: string[];
  error: string;
  loading: boolean;
  fetched: boolean;
  onChange: (value: string) => void;
  onFetch: () => void;
}) {
  const { t } = useTranslation();
  const currentNotListed = Boolean(value && !options.includes(value));
  const stale = fetched && currentNotListed;
  const empty = fetched && options.length === 0;
  const notice = error
    || (empty ? t("settings.newapi_models_empty") : stale ? t("settings.newapi_model_unavailable") : options.length ? t("settings.newapi_models_found", { count: options.length }) : t("settings.newapi_models_hint"));
  return (
    <div>
      <label className={LABEL}>
        {label}
        <select
          className={INPUT}
          value={value}
          data-testid={id}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="">{placeholder}</option>
          {currentNotListed && <option value={value}>{value}{stale ? ` · ${t("settings.newapi_model_unavailable_option")}` : ""}</option>}
          {options.map((model) => <option key={model} value={model}>{model}</option>)}
        </select>
      </label>
      <div className="mt-1.5 flex items-center justify-between gap-2">
        <span className={`min-w-0 truncate text-label ${error || empty || stale ? "text-red-600" : "text-muted"}`} data-testid={`${id}-hint`}>
          {notice}
        </span>
        <button type="button" className="shrink-0 text-label text-accent hover:underline disabled:opacity-40" data-testid={`${id}-fetch`} disabled={loading} onClick={onFetch}>
          {loading ? t("settings.newapi_fetching_models") : t("settings.newapi_fetch_models")}
        </button>
      </div>
    </div>
  );
}

export function NewApiSettings() {
  const { t } = useTranslation();
  const [state, setState] = useState<Loaded | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [chatApiKey, setChatApiKey] = useState("");
  const [imageApiKey, setImageApiKey] = useState("");
  const [videoApiKey, setVideoApiKey] = useState("");
  const [chatModel, setChatModel] = useState("");
  const [imageModel, setImageModel] = useState("");
  const [videoModel, setVideoModel] = useState("");
  const [modelChoices, setModelChoices] = useState<Record<MetaOnticModelChannel, string[]>>({ chat: [], image: [], video: [] });
  const [modelErrors, setModelErrors] = useState<Record<MetaOnticModelChannel, string>>({ chat: "", image: "", video: "" });
  const [fetchedChannels, setFetchedChannels] = useState<Record<MetaOnticModelChannel, boolean>>({ chat: false, image: false, video: false });
  const [fetchingModels, setFetchingModels] = useState<MetaOnticModelChannel | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    setLoading(true);
    setLoadError(false);
    try {
      const [settings, image, video, providers] = await Promise.all([
        getSettings(),
        getImageSettings(),
        getVideoSettings(),
        getProviders(),
      ]);
      setState({ settings, image, video, providers });
      setChatModel(chatModelFrom(settings));
      setImageModel(image.model || image.default_model || "");
      setVideoModel(video.model || "");
    } catch {
      setLoadError(true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const provider = state?.providers.find((row) => row.name === NEWAPI);
  const hasChatKey = Boolean(provider?.configured);
  const hasImageKey = Boolean(state?.image.has_key);
  const hasVideoKey = Boolean(state?.video.has_key);
  const hasKey = hasChatKey || hasImageKey || hasVideoKey;

  const loadModels = async (channel: MetaOnticModelChannel, key: string) => {
    setFetchingModels(channel);
    setModelErrors((current) => ({ ...current, [channel]: "" }));
    try {
      const result = await fetchMetaOnticModels(channel, key);
      if (!result.ok) {
        setModelErrors((current) => ({ ...current, [channel]: result.error || t("settings.newapi_models_failed") }));
        return;
      }
      setModelChoices((current) => ({ ...current, [channel]: result.models }));
      setFetchedChannels((current) => ({ ...current, [channel]: true }));
    } catch {
      setModelErrors((current) => ({ ...current, [channel]: t("settings.newapi_unreachable") }));
    } finally {
      setFetchingModels(null);
    }
  };

  const changeKey = (channel: MetaOnticModelChannel, value: string) => {
    if (channel === "chat") setChatApiKey(value);
    else if (channel === "image") setImageApiKey(value);
    else setVideoApiKey(value);
    setModelChoices((current) => ({ ...current, [channel]: [] }));
    setModelErrors((current) => ({ ...current, [channel]: "" }));
    setFetchedChannels((current) => ({ ...current, [channel]: false }));
  };

  const save = async () => {
    setError("");
    setNotice("");
    const url = METAONTIC_ENDPOINT;
    const chat = newApiModelId(chatModel);
    const image = newApiModelId(imageModel);
    const video = newApiModelId(videoModel);
    const chatKey = chatApiKey.trim();
    const imageKey = imageApiKey.trim();
    const videoKey = videoApiKey.trim();
    const modelAvailable = (channel: MetaOnticModelChannel, model: string) =>
      Boolean(model) && (!fetchedChannels[channel] || modelChoices[channel].includes(model));
    const chatModelAvailable = modelAvailable("chat", chat);
    const imageModelAvailable = modelAvailable("image", image);
    const videoModelAvailable = modelAvailable("video", video);
    if ((chat && !chatModelAvailable) || (image && !imageModelAvailable) || (video && !videoModelAvailable)) {
      setError(t("settings.newapi_model_unavailable"));
      return;
    }
    const chatReady = Boolean(chat && (hasChatKey || chatKey) && chatModelAvailable);
    const imageReady = Boolean(image && (hasImageKey || imageKey) && imageModelAvailable);
    const videoReady = Boolean(video && (hasVideoKey || videoKey) && videoModelAvailable);
    if (!chatReady && !imageReady && !videoReady) {
      setError(t("settings.newapi_required"));
      return;
    }
    setSaving(true);
    try {
      if (chatReady) {
        const savedProvider = provider
          ? await setProvider(NEWAPI, { base_url: url, api_key: chatKey }, NEWAPI_TITLE)
          : await createCustomProvider(NEWAPI, NEWAPI_TITLE, { base_url: url, api_key: chatKey });
        if (!savedProvider.ok) {
          setError(savedProvider.error || t("settings.newapi_save_failed"));
          return;
        }

        const fullModel = `${NEWAPI}:${chat}`;
        let added = await addModel(fullModel);
        if (!added.ok && (added.reason === "not_on_key" || added.reason === "unavailable")) {
          added = await addModel(fullModel, true);
        }
        if (!added.ok) {
          setError(t("settings.newapi_add_model_failed", { error: added.error || fullModel }));
          return;
        }
        const madeDefault = await setDefaultModel(fullModel);
        if (!madeDefault.ok) {
          setError(t("settings.newapi_default_failed", { error: madeDefault.error || fullModel }));
          return;
        }
      }
      if (imageReady) {
        const savedImage = await saveImageSettings({
          base_url: url,
          model: image,
          api_key: imageKey,
        });
        if (!savedImage.ok) {
          setError(t("settings.newapi_image_failed", { error: savedImage.error || image }));
          return;
        }
      }
      if (videoReady) {
        const savedVideo = await saveVideoSettings({ base_url: url, model: video, api_key: videoKey });
        if (!savedVideo.ok) {
          setError(t("settings.newapi_video_failed", { error: savedVideo.error || t("settings.newapi_video_required") }));
          return;
        }
      }

      setChatApiKey("");
      setImageApiKey("");
      setVideoApiKey("");
      setNotice(t("settings.newapi_saved"));
      await load();
    } catch {
      setError(t("settings.newapi_unreachable"));
    } finally {
      setSaving(false);
    }
  };

  const clearKey = async () => {
    if (!window.confirm(t("settings.newapi_remove_confirm"))) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const removed = await removeProvider(NEWAPI);
      if (!removed.ok) {
        setError(removed.error || t("settings.newapi_save_failed"));
        return;
      }
      await saveImageSettings({ clear_api_key: true });
      await saveVideoSettings({ clear_api_key: true });
      setChatApiKey("");
      setImageApiKey("");
      setVideoApiKey("");
      // Removing the provider can repick the machine default. Refresh the composer too,
      // which stays mounted behind the Settings surface.
      announceModelsChanged();
      await load();
      setNotice(t("settings.newapi_cleared"));
    } catch {
      setError(t("settings.newapi_unreachable"));
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="text-ui text-muted" data-testid="newapi-loading">{t("settings.newapi_loading")}</div>;
  }

  if (loadError || !state) {
    return (
      <div className="text-ui text-warnInk" data-testid="newapi-load-error">
        {t("settings.newapi_load_failed")}{" "}
        <button className="text-muted underline underline-offset-2 hover:text-ink" data-testid="newapi-retry" onClick={() => void load()}>
          {t("settings.newapi_retry")}
        </button>
      </div>
    );
  }

  return (
    <section className={CARD} data-testid="newapi-settings">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-body font-semibold text-ink">{NEWAPI_TITLE}</h2>
          <p className="mt-1 max-w-2xl text-meta leading-relaxed text-muted">{t("settings.newapi_desc")}</p>
          <p className="mt-1 text-meta text-muted">{t("settings.newapi_fixed_endpoint", { endpoint: METAONTIC_ENDPOINT })}</p>
        </div>
        <span className={`rounded-full px-2.5 py-1 text-label ${hasKey ? "bg-accent/10 text-ink" : "bg-chromeHover text-muted"}`}>
          {hasKey ? t("settings.newapi_ready") : t("settings.newapi_not_ready")}
        </span>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <h3 className="text-meta font-semibold uppercase tracking-wide text-muted sm:col-span-2">{t("settings.newapi_chat_section")}</h3>
        <label className={LABEL}>
          {t("settings.newapi_key")}
          <input
            className={INPUT}
            type="password"
            value={chatApiKey}
            autoComplete="off"
            placeholder={provider?.key_hint
              ? t("settings.newapi_key_saved_masked", { key: provider.key_hint })
              : hasChatKey ? t("settings.newapi_key_saved") : t("settings.newapi_key_placeholder")}
            data-testid="newapi-key"
            onChange={(event) => changeKey("chat", event.target.value)}
          />
        </label>
        <ModelPicker
          id="newapi-chat-model"
          label={t("settings.newapi_chat_model")}
          placeholder={t("settings.newapi_chat_model_placeholder")}
          value={chatModel}
          options={modelChoices.chat}
          error={modelErrors.chat}
          loading={fetchingModels === "chat"}
          fetched={fetchedChannels.chat}
          onChange={setChatModel}
          onFetch={() => void loadModels("chat", chatApiKey)}
        />
        <h3 className="mt-1 text-meta font-semibold uppercase tracking-wide text-muted sm:col-span-2">{t("settings.newapi_image_section")}</h3>
        <label className={LABEL}>
          {t("settings.newapi_image_key")}
          <input
            className={INPUT}
            type="password"
            value={imageApiKey}
            autoComplete="off"
            placeholder={state.image.key_hint
              ? t("settings.newapi_key_saved_masked", { key: state.image.key_hint })
              : hasImageKey ? t("settings.newapi_key_saved") : t("settings.newapi_image_key_placeholder")}
            data-testid="newapi-image-key"
            onChange={(event) => changeKey("image", event.target.value)}
          />
        </label>
        <ModelPicker
          id="newapi-image-model"
          label={t("settings.newapi_image_model")}
          placeholder={t("settings.newapi_image_model_placeholder")}
          value={imageModel}
          options={modelChoices.image}
          error={modelErrors.image}
          loading={fetchingModels === "image"}
          fetched={fetchedChannels.image}
          onChange={setImageModel}
          onFetch={() => void loadModels("image", imageApiKey)}
        />
        <h3 className="mt-1 text-meta font-semibold uppercase tracking-wide text-muted sm:col-span-2">{t("settings.newapi_video_section")}</h3>
        <label className={LABEL}>
          {t("settings.newapi_video_key")}
          <input
            className={INPUT}
            type="password"
            value={videoApiKey}
            autoComplete="off"
            placeholder={state.video.key_hint
              ? t("settings.newapi_key_saved_masked", { key: state.video.key_hint })
              : hasVideoKey ? t("settings.newapi_key_saved") : t("settings.newapi_video_key_placeholder")}
            data-testid="newapi-video-key"
            onChange={(event) => changeKey("video", event.target.value)}
          />
        </label>
        <ModelPicker
          id="newapi-video-model"
          label={t("settings.newapi_video_model")}
          placeholder={t("settings.newapi_video_model_placeholder")}
          value={videoModel}
          options={modelChoices.video}
          error={modelErrors.video}
          loading={fetchingModels === "video"}
          fetched={fetchedChannels.video}
          onChange={setVideoModel}
          onFetch={() => void loadModels("video", videoApiKey)}
        />
      </div>

      {error && <p role="alert" className="mt-4 rounded-lg bg-red-500/10 px-3 py-2 text-meta text-red-600" data-testid="newapi-error">{error}</p>}
      {notice && <p role="status" className="mt-4 rounded-lg bg-accent/10 px-3 py-2 text-meta text-ink" data-testid="newapi-notice">{notice}</p>}

      <div className="mt-5 flex flex-wrap items-center justify-end gap-2">
        {hasKey && <button className={BTN} disabled={saving} onClick={() => void clearKey()}>{t("settings.newapi_clear_key")}</button>}
        <button className={BTN_PRIMARY} disabled={saving} data-testid="newapi-save" onClick={() => void save()}>
          {saving ? t("settings.newapi_saving") : t("settings.newapi_save")}
        </button>
      </div>
    </section>
  );
}
