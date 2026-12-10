import { afterEach, expect, it, vi } from "vitest";
import { MODELS_CHANGED, setDefaultModel } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("announces a successful default-model change for mounted conversation views", async () => {
  const listener = vi.fn();
  window.addEventListener(MODELS_CHANGED, listener);
  try {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      json: async () => ({ ok: true, model: "newapi:GLM-5.3" }),
    }) as Response));

    await setDefaultModel("newapi:GLM-5.3");

    expect(listener).toHaveBeenCalledOnce();
    expect((listener.mock.calls[0][0] as CustomEvent).detail).toEqual({ model: "newapi:GLM-5.3" });
  } finally {
    window.removeEventListener(MODELS_CHANGED, listener);
  }
});

it("does not announce a rejected default-model change", async () => {
  const listener = vi.fn();
  window.addEventListener(MODELS_CHANGED, listener);
  try {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      json: async () => ({ ok: false, error: "unavailable" }),
    }) as Response));

    await setDefaultModel("newapi:missing");

    expect(listener).not.toHaveBeenCalled();
  } finally {
    window.removeEventListener(MODELS_CHANGED, listener);
  }
});
