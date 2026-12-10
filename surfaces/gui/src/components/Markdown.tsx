import { useEffect, useMemo, useState } from "react";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import { useTranslation } from "react-i18next";
import remarkGfm from "remark-gfm";
import { readArtifact } from "../api";
import { TaskChip } from "./TaskChip";
import { Icon } from "./Icon";

// §34 (UX-016): the agent ends a deliverable turn with plain markdown —
// [Title](artifact:relative/path) — and the renderer turns it into a chip that opens the
// artifact viewer in place. Plumbing is a window event (the viewer lives in RightRail;
// this component renders deep inside the transcript): RightRail resolves the path against
// the session's artifact list, App un-hides the rail.
export const OPEN_ARTIFACT_EVENT = "ocw-open-artifact";

// Seventeenth pass: the lead mentions the board ONCE — [Board · 5 items](board:) — and the
// chip opens the drawer on its Board section. Same event plumbing as artifact chips: App
// un-hides the rail and bumps the key that expands the section.
export const OPEN_BOARD_EVENT = "ocw-open-board";

function BoardChip({ label }: { label: string }) {
  return (
    <button
      className="boardlink-chip"
      data-testid="board-chip"
      title="Open the board"
      onClick={() => window.dispatchEvent(new CustomEvent(OPEN_BOARD_EVENT))}
    >
      <Icon name="table" size={12} />
      <span>{label || "Board"}</span>
    </button>
  );
}

const IMAGE_EXT = /\.(png|jpe?g|gif|webp|avif|bmp|svg)$/i;
const IMAGE_CACHE_TTL_MS = 5 * 60 * 1000;
const IMAGE_CACHE_LIMIT = 40;
const imageCache = new Map<string, { url: string; at: number }>();

function imageCacheKey(sessionId: string, path: string): string {
  return `${sessionId}\u0000${path}`;
}

function cachedImage(sessionId: string, path: string): string {
  const key = imageCacheKey(sessionId, path);
  const hit = imageCache.get(key);
  if (!hit) return "";
  if (Date.now() - hit.at > IMAGE_CACHE_TTL_MS) {
    imageCache.delete(key);
    return "";
  }
  return hit.url;
}

function rememberImage(sessionId: string, path: string, url: string) {
  const key = imageCacheKey(sessionId, path);
  imageCache.delete(key);
  imageCache.set(key, { url, at: Date.now() });
  while (imageCache.size > IMAGE_CACHE_LIMIT) {
    const oldest = imageCache.keys().next().value;
    if (oldest === undefined) break;
    imageCache.delete(oldest);
  }
}

function ArtifactChip({
  path,
  title,
  sessionId,
}: {
  path: string;
  title: string;
  sessionId?: string;
}) {
  const { t } = useTranslation();
  let decodedPath = path;
  try {
    decodedPath = decodeURIComponent(path);
  } catch {
    // Literal percent signs are valid in filenames even when they are not URL encoding.
  }
  const file = decodedPath.split(/[\\/]/).pop() || decodedPath;
  const isImage = IMAGE_EXT.test(decodedPath.split(/[?#]/)[0]);
  const [imageUrl, setImageUrl] = useState(() =>
    sessionId && isImage ? cachedImage(sessionId, decodedPath) : "",
  );

  useEffect(() => {
    if (!sessionId || !isImage) {
      setImageUrl("");
      return;
    }
    const cached = cachedImage(sessionId, decodedPath);
    if (cached) {
      setImageUrl(cached);
      return;
    }
    let canceled = false;
    setImageUrl("");
    readArtifact(sessionId, decodedPath)
      .then((content) => {
        if (canceled || !content.ok || !content.data_url) return;
        rememberImage(sessionId, decodedPath, content.data_url);
        setImageUrl(content.data_url);
      })
      .catch(() => {
        // The chip remains the fallback when the file vanished or is too large to read.
      });
    return () => {
      canceled = true;
    };
  }, [sessionId, decodedPath, isImage]);

  const open = () =>
    window.dispatchEvent(
      new CustomEvent(OPEN_ARTIFACT_EVENT, { detail: { path: decodedPath } }),
    );

  // Image deliverables are visible in the conversation immediately. Clicking the image
  // still opens the full-size viewer (and its download/reveal actions).
  if (isImage && imageUrl) {
    return (
      <span className="md-artifact-image" data-testid="inline-artifact-image">
        <button type="button" className="md-artifact-image-open" title={decodedPath} onClick={open}>
          <img src={imageUrl} alt={title || file} loading="lazy" />
        </button>
        <span className="md-artifact-image-caption">
          <span className="md-artifact-image-title">{title || file}</span>
          {title && title !== file && <span className="md-artifact-image-file">{file}</span>}
          <span className="md-artifact-image-hint">{t("transcript.image_preview_hint")}</span>
        </span>
      </span>
    );
  }
  return (
    <button
      className="art-chip"
      data-testid="artifact-chip"
      title={decodedPath}
      onClick={open}
    >
      <span className="art-chip-ico">
        <Icon name="file" size={14} />
      </span>
      <span className="art-chip-meta">
        <b>{title || file}</b>
        {title && title !== file && <span>{file}</span>}
      </span>
      <span className="art-chip-open">{t("rail.open")} ›</span>
    </button>
  );
}

// Assistant messages rendered as GitHub-flavored markdown (headings, lists, tables, code,
// links). Links open externally — never navigate the app shell — except artifact: links,
// which open the session's artifact viewer.
export function Markdown({ text, sessionId }: { text: string; sessionId?: string }) {
  // ReactMarkdown treats a new `a` renderer function as a new component type. Without
  // useMemo every transcript update would remount every artifact image (blank → loaded),
  // which read as flicker while text streamed or the app re-rendered.
  const components = useMemo<Components>(
    () => ({
      a: ({ node: _n, href, children, ...props }) => {
        if (href?.startsWith("task:")) return <TaskChip id={href.slice(5)}>{children}</TaskChip>;
        if (href?.startsWith("artifact:")) {
          const title = Array.isArray(children) ? children.join("") : String(children ?? "");
          return (
            <ArtifactChip
              path={href.slice("artifact:".length)}
              title={title}
              sessionId={sessionId}
            />
          );
        }
        if (href?.startsWith("board:")) {
          const label = Array.isArray(children) ? children.join("") : String(children ?? "");
          return <BoardChip label={label} />;
        }
        return (
          <a href={href} {...props} target="_blank" rel="noreferrer">
            {children}
          </a>
        );
      },
      img: ({ src, alt }) => {
        if (typeof src === "string" && src.startsWith("artifact:")) {
          return (
            <ArtifactChip
              path={src.slice("artifact:".length)}
              title={alt || ""}
              sessionId={sessionId}
            />
          );
        }
        return <img src={src} alt={alt || ""} loading="lazy" />;
      },
    }),
    [sessionId],
  );

  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        // artifact:/board: are ours — keep them through the sanitizer (everything else gets
        // the default http/https/mailto policy).
        urlTransform={(url) =>
          url.startsWith("task:") || url.startsWith("artifact:") || url.startsWith("board:") ? url : defaultUrlTransform(url)
        }
        components={components}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
