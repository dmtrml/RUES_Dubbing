import type { Segment } from "@/lib/api";

export type EstimatedFitState = "unknown" | "ok" | "warning" | "review";

export function estimatedFitState(ratio: number | null): EstimatedFitState {
  if (ratio === null) {
    return "unknown";
  }
  if (ratio > 1.35) {
    return "review";
  }
  if (ratio > 1.1) {
    return "warning";
  }
  return "ok";
}

export function canApproveSegment(segment: Segment): boolean {
  return !(
    segment.detected_language === "es" &&
    !segment.skip_tts &&
    !segment.translated_text
  );
}
