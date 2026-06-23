import { describe, expect, it } from "vitest";

import type { Segment } from "../lib/api";
import { canApproveSegment, estimatedFitState } from "../lib/translation";

describe("translation review helpers", () => {
  it("maps estimated fit ratio to informational states", () => {
    expect(estimatedFitState(null)).toBe("unknown");
    expect(estimatedFitState(1)).toBe("ok");
    expect(estimatedFitState(1.2)).toBe("warning");
    expect(estimatedFitState(1.4)).toBe("review");
  });

  it("requires translation or skip_tts before approving Spanish", () => {
    const segment = {
      detected_language: "es",
      translated_text: null,
      skip_tts: false,
    } as Segment;

    expect(canApproveSegment(segment)).toBe(false);
    expect(canApproveSegment({ ...segment, translated_text: "Перевод" })).toBe(true);
    expect(canApproveSegment({ ...segment, skip_tts: true })).toBe(true);
  });
});
