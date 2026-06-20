import { describe, expect, it } from "vitest";

import type { MediaBlock } from "../lib/api";
import { blockModeLabels, createReviewBlock, toBlockWrite } from "../lib/blocks";

describe("block helpers", () => {
  it("strips read-only fields before saving", () => {
    const block: MediaBlock = {
      id: "block-1",
      project_id: "project-1",
      index: 0,
      start_ms: 0,
      end_ms: 1000,
      mode: "RU_ORIGINAL",
      detected_language: "ru",
      confidence: 0.9,
      manually_locked: true,
      review_required: false,
      created_at: "2026-06-20T00:00:00Z",
      updated_at: "2026-06-20T00:00:00Z",
    };

    expect(toBlockWrite(block)).toEqual({
      id: "block-1",
      index: 0,
      start_ms: 0,
      end_ms: 1000,
      mode: "RU_ORIGINAL",
      detected_language: "ru",
      confidence: 0.9,
      manually_locked: true,
      review_required: false,
    });
  });

  it("creates local review blocks", () => {
    const block = createReviewBlock(1, 5000, 5000);

    expect(block.mode).toBe("REVIEW");
    expect(block.review_required).toBe(true);
    expect(block.end_ms).toBe(6000);
  });

  it("has visible labels for supported modes", () => {
    expect(blockModeLabels.RU_ORIGINAL).toBe("RU Original");
    expect(blockModeLabels.ES_DUB).toBe("ES Dub");
    expect(blockModeLabels.REVIEW).toBe("Review");
  });
});
