import { describe, expect, it } from "vitest";
import { imageGenerationPrompt, imageSizeLabel } from "./ImageStudioPage";

describe("image studio", () => {
  it("trims the user's image prompt", () => {
    expect(imageGenerationPrompt("  一张极简风景摄影  \n")).toBe("一张极简风景摄影");
  });

  it("labels the two billed quality tiers", () => {
    expect(imageSizeLabel("preview")).toContain("1K");
    expect(imageSizeLabel("high")).toContain("2K");
  });
});
