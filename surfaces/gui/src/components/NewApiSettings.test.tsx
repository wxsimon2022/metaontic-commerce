import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";

vi.mock("../api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api")>()),
  addModel: vi.fn(),
  createCustomProvider: vi.fn(),
  fetchMetaOnticModels: vi.fn(),
  getImageSettings: vi.fn(),
  getProviders: vi.fn(),
  getSettings: vi.fn(),
  getVideoSettings: vi.fn(),
  removeProvider: vi.fn(),
  saveImageSettings: vi.fn(),
  saveVideoSettings: vi.fn(),
  setDefaultModel: vi.fn(),
  setProvider: vi.fn(),
}));

import {
  addModel,
  createCustomProvider,
  fetchMetaOnticModels,
  getImageSettings,
  getProviders,
  getSettings,
  getVideoSettings,
  saveImageSettings,
  saveVideoSettings,
  setDefaultModel,
  setProvider,
} from "../api";
import { NewApiSettings } from "./NewApiSettings";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("NewApiSettings", () => {
  it("shows masked hints for saved keys without returning the full values", async () => {
    vi.mocked(getSettings).mockResolvedValue({
      provider: "newapi",
      model: "newapi:gpt-5.6-sol",
      models: ["newapi:gpt-5.6-sol"],
    } as never);
    vi.mocked(getImageSettings).mockResolvedValue({
      configured: true,
      base_url: "https://ai.bileego.com/v1",
      model: "seedream-x",
      has_key: true,
      key_hint: "sk-i…mage",
    } as never);
    vi.mocked(getVideoSettings).mockResolvedValue({
      configured: true,
      base_url: "https://ai.bileego.com/v1",
      model: "seedance-x",
      has_key: true,
      key_hint: "sk-v…ideo",
    } as never);
    vi.mocked(getProviders).mockResolvedValue([
      {
        name: "newapi",
        title: "MetaOntic AI",
        configured: true,
        key_hint: "sk-c…chat",
        values: { base_url: "https://ai.bileego.com/v1" },
      },
    ] as never);

    render(<NewApiSettings />);

    expect((await screen.findByTestId("newapi-key")).getAttribute("placeholder")).toBe("Saved: sk-c…chat — leave blank to keep it");
    expect(screen.getByTestId("newapi-image-key").getAttribute("placeholder")).toBe("Saved: sk-i…mage — leave blank to keep it");
    expect(screen.getByTestId("newapi-video-key").getAttribute("placeholder")).toBe("Saved: sk-v…ideo — leave blank to keep it");
  });

  it("saves different API keys for chat, images and video", async () => {
    vi.mocked(getSettings).mockResolvedValue({
      provider: "openai",
      model: "gpt-5.6-sol",
      models: ["gpt-5.6-sol"],
    } as never);
    vi.mocked(getImageSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "seedream-x",
      has_key: false,
    } as never);
    vi.mocked(getVideoSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "",
      has_key: false,
    } as never);
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(createCustomProvider).mockResolvedValue({ ok: true, provider: "newapi" });
    vi.mocked(fetchMetaOnticModels).mockImplementation(async (channel) => ({
      ok: true,
      models: channel === "chat" ? ["gpt-5.6-sol"] : channel === "image" ? ["seedream-x"] : ["seedance-x"],
    }));
    vi.mocked(addModel).mockResolvedValue({ ok: true } as never);
    vi.mocked(setDefaultModel).mockResolvedValue({ ok: true });
    vi.mocked(saveImageSettings).mockResolvedValue({ ok: true });
    vi.mocked(saveVideoSettings).mockResolvedValue({ ok: true });

    render(<NewApiSettings />);

    fireEvent.change(await screen.findByTestId("newapi-key"), { target: { value: "sk-chat" } });
    fireEvent.change(screen.getByTestId("newapi-image-key"), { target: { value: "sk-image" } });
    fireEvent.change(screen.getByTestId("newapi-video-key"), { target: { value: "sk-video" } });

    fireEvent.click(screen.getByTestId("newapi-chat-model-fetch"));
    await waitFor(() => expect(fetchMetaOnticModels).toHaveBeenCalledWith("chat", "sk-chat"));
    await waitFor(() => expect((screen.getByTestId("newapi-chat-model") as HTMLSelectElement).options.length).toBe(2));
    fireEvent.click(screen.getByTestId("newapi-image-model-fetch"));
    await waitFor(() => expect(fetchMetaOnticModels).toHaveBeenCalledWith("image", "sk-image"));
    await waitFor(() => expect((screen.getByTestId("newapi-image-model") as HTMLSelectElement).options.length).toBe(2));
    fireEvent.click(screen.getByTestId("newapi-video-model-fetch"));
    await waitFor(() => expect(fetchMetaOnticModels).toHaveBeenCalledWith("video", "sk-video"));
    await waitFor(() => expect((screen.getByTestId("newapi-video-model") as HTMLSelectElement).options.length).toBe(2));

    fireEvent.change(screen.getByTestId("newapi-chat-model"), { target: { value: "gpt-5.6-sol" } });
    fireEvent.change(screen.getByTestId("newapi-image-model"), { target: { value: "seedream-x" } });
    fireEvent.change(screen.getByTestId("newapi-video-model"), { target: { value: "seedance-x" } });
    fireEvent.click(screen.getByTestId("newapi-save"));

    await waitFor(() => {
      expect(createCustomProvider).toHaveBeenCalledWith("newapi", "MetaOntic AI", {
        base_url: "https://ai.bileego.com/v1",
        api_key: "sk-chat",
      });
    });
    expect(addModel).toHaveBeenCalledWith("newapi:gpt-5.6-sol");
    expect(setDefaultModel).toHaveBeenCalledWith("newapi:gpt-5.6-sol");
    expect(saveImageSettings).toHaveBeenCalledWith({
      base_url: "https://ai.bileego.com/v1",
      model: "seedream-x",
      api_key: "sk-image",
    });
    expect(saveVideoSettings).toHaveBeenCalledWith({
      base_url: "https://ai.bileego.com/v1",
      model: "seedance-x",
      api_key: "sk-video",
    });
  });

  it("renames an existing custom provider while keeping its stored key", async () => {
    vi.mocked(getSettings).mockResolvedValue({
      provider: "newapi",
      model: "newapi:gpt-5.6-sol",
      models: ["newapi:gpt-5.6-sol"],
    } as never);
    vi.mocked(getImageSettings).mockResolvedValue({
      configured: true,
      base_url: "https://ai.bileego.com/v1",
      model: "seedream-x",
      has_key: true,
    } as never);
    vi.mocked(getVideoSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "",
      has_key: false,
    } as never);
    vi.mocked(getProviders).mockResolvedValue([
      {
        name: "newapi",
        title: "MetaOntic AI",
        configured: true,
        values: { base_url: "https://ai.bileego.com/v1" },
      },
    ] as never);
    vi.mocked(setProvider).mockResolvedValue({ ok: true, provider: "newapi" });
    vi.mocked(addModel).mockResolvedValue({ ok: true } as never);
    vi.mocked(setDefaultModel).mockResolvedValue({ ok: true });
    vi.mocked(saveImageSettings).mockResolvedValue({ ok: true });

    render(<NewApiSettings />);

    fireEvent.click(await screen.findByTestId("newapi-save"));

    await waitFor(() => {
      expect(setProvider).toHaveBeenCalledWith(
        "newapi",
        { base_url: "https://ai.bileego.com/v1", api_key: "" },
        "MetaOntic AI",
      );
    });
  });

  it("fetches models with the API key entered for that channel", async () => {
    vi.mocked(getSettings).mockResolvedValue({
      provider: "newapi",
      model: "newapi:gpt-5.6-sol",
      models: ["newapi:gpt-5.6-sol"],
    } as never);
    vi.mocked(getImageSettings).mockResolvedValue({
      configured: true,
      base_url: "https://ai.bileego.com/v1",
      model: "seedream-x",
      has_key: true,
    } as never);
    vi.mocked(getVideoSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "",
      has_key: false,
    } as never);
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(fetchMetaOnticModels).mockResolvedValue({ ok: true, models: ["seedream-x", "seedream-y"] });

    render(<NewApiSettings />);

    fireEvent.change(await screen.findByTestId("newapi-image-key"), { target: { value: "sk-image" } });
    fireEvent.click(screen.getByTestId("newapi-image-model-fetch"));

    await waitFor(() => {
      expect(fetchMetaOnticModels).toHaveBeenCalledWith("image", "sk-image");
    });
    expect(await screen.findByText("2 currently available models")).toBeTruthy();
    const options = Array.from((screen.getByTestId("newapi-image-model") as HTMLSelectElement).options).map((option) => option.value);
    expect(options).toEqual(["", "seedream-x", "seedream-y"]);
  });

  it("only lets the user choose fetched models and blocks a stale saved model until reselected", async () => {
    vi.mocked(getSettings).mockResolvedValue({
      provider: "newapi",
      model: "newapi:gpt-5.6-sol",
      models: ["newapi:gpt-5.6-sol"],
    } as never);
    vi.mocked(getImageSettings).mockResolvedValue({
      configured: true,
      base_url: "https://ai.bileego.com/v1",
      model: "old-seedream",
      has_key: true,
    } as never);
    vi.mocked(getVideoSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "",
      has_key: false,
    } as never);
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(fetchMetaOnticModels).mockResolvedValue({ ok: true, models: ["doubao-seedream-5-5-261028"] });

    render(<NewApiSettings />);

    const select = await screen.findByTestId("newapi-image-model");
    expect(select.tagName).toBe("SELECT");
    fireEvent.click(screen.getByTestId("newapi-image-model-fetch"));

    await waitFor(() => expect(fetchMetaOnticModels).toHaveBeenCalledWith("image", ""));
    expect(await screen.findByText("The current model is not in the available list. Fetch models and choose again.")).toBeTruthy();

    fireEvent.click(screen.getByTestId("newapi-save"));
    await waitFor(() => expect(screen.getByTestId("newapi-error").textContent).toContain("not in the available list"));
    expect(saveImageSettings).not.toHaveBeenCalled();

    fireEvent.change(select, { target: { value: "doubao-seedream-5-5-261028" } });
    fireEvent.click(screen.getByTestId("newapi-save"));

    await waitFor(() => {
      expect(saveImageSettings).toHaveBeenCalledWith({
        base_url: "https://ai.bileego.com/v1",
        model: "doubao-seedream-5-5-261028",
        api_key: "",
      });
    });
  });

  it("saves when only one channel has both a model and a key", async () => {
    vi.mocked(getSettings).mockResolvedValue({
      provider: "openai",
      model: "gpt-5.6-sol",
      models: ["gpt-5.6-sol"],
    } as never);
    vi.mocked(getImageSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "seedream-x",
      has_key: false,
    } as never);
    vi.mocked(getVideoSettings).mockResolvedValue({
      configured: false,
      base_url: "https://ai.bileego.com/v1",
      model: "",
      has_key: false,
    } as never);
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(saveImageSettings).mockResolvedValue({ ok: true });

    render(<NewApiSettings />);

    fireEvent.change(await screen.findByTestId("newapi-image-key"), { target: { value: "sk-image" } });
    fireEvent.click(screen.getByTestId("newapi-save"));

    await waitFor(() => {
      expect(saveImageSettings).toHaveBeenCalledWith({
        base_url: "https://ai.bileego.com/v1",
        model: "seedream-x",
        api_key: "sk-image",
      });
    });
    expect(createCustomProvider).not.toHaveBeenCalled();
    expect(setDefaultModel).not.toHaveBeenCalled();
  });
});
