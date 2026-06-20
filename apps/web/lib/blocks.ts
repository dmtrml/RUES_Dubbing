import type { MediaBlock, MediaBlockWrite } from "@/lib/api";

export const blockModeLabels: Record<string, string> = {
  RU_ORIGINAL: "RU Original",
  ES_DUB: "ES Dub",
  REVIEW: "Review",
};

export function toBlockWrite(block: MediaBlock): MediaBlockWrite {
  return {
    id: block.id.startsWith("local-") ? null : block.id,
    index: block.index,
    start_ms: block.start_ms,
    end_ms: block.end_ms,
    mode: block.mode,
    detected_language: block.detected_language,
    confidence: block.confidence,
    manually_locked: block.manually_locked,
    review_required: block.review_required,
  };
}

export function createReviewBlock(index: number, startMs: number, endMs: number): MediaBlock {
  const now = new Date().toISOString();
  return {
    id: `local-${index}-${startMs}`,
    project_id: "",
    index,
    start_ms: startMs,
    end_ms: Math.max(startMs + 1000, endMs),
    mode: "REVIEW",
    detected_language: "unknown",
    confidence: null,
    manually_locked: false,
    review_required: true,
    created_at: now,
    updated_at: now,
  };
}
