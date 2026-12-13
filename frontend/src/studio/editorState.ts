import { useSyncExternalStore } from "react";

// Publish immutable view snapshots from the canvas controller. Each panel subscribes independently.
function createPanel<T>() {
  const listeners = new Set<() => void>();
  let current: T | null = null;
  const getSnapshot = () => current;
  const subscribe = (listener: () => void) => {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  };
  return {
    useSnapshot: () => useSyncExternalStore(subscribe, getSnapshot),
    // Keep the longer review lists stable while the frame changes on the same track.
    useValue: <V,>(select: (snapshot: T | null) => V) =>
      useSyncExternalStore(subscribe, () => select(current)),
    useAvailable: () => useSyncExternalStore(subscribe, () => current !== null),
    publish(value: T | null) {
      current = value;
      listeners.forEach((listener) => listener());
    },
  };
}

export interface Track {
  track_id: string;
  class_name: string;
  nuscenes_category?: string;
  first_frame: number;
  last_frame: number;
  keyframe_count: number;
  needs_categorization: boolean;
  granularity: string;
  review_state: string;
  absence_intervals?: unknown[];
  open_issues: number;
}

export const trackRows = createPanel<{
  tracks: Track[];
  anchors: number[];
  selected: string | null;
  emptyMessage: string;
  filtered: boolean;
  clearFilters: () => void;
  select: (track: Track, clicks: number) => void;
}>();

export const workflow = createPanel<{
  status: string;
  reviewer: boolean;
  execute: (action: "submit_qa" | "claim" | "unclaim" | "approve") => void;
  askReason: (action: "request_rework" | "reopen", title: string, reason: string) => void;
}>();

interface Point {
  source: string;
  review_state: string;
  research_seed?: boolean;
}

export const playback = createPanel<boolean>();

export const timeline = createPanel<{
  frame: number;
  max: number;
  elapsed: number;
  duration: number;
  sensorMissing: boolean;
  selected: boolean;
  preview: boolean;
  trackLabel?: string;
  points: Map<number, Point>;
  absent: Set<number>;
  suggested: Set<number>;
  frames: { frame_index: number; elapsed_s: number; sensor_available: boolean; open_issues: number }[];
  jump: (frame: number) => void;
}>();

export interface LabelStatus {
  source?: string;
  review_state?: string;
  needs_categorization?: boolean;
  granularity?: string;
  has_sensor_coverage?: boolean;
  interval_recommendation?: string;
  suggested_review_frame?: number | null;
}

export const inspection = createPanel<
  LabelStatus & {
    method_used?: string;
    provenance?: { fallback_reason?: string };
    detector_track_id?: string;
    source_anchors?: number[];
  }
>();

export const sceneMetrics = createPanel<string[]>();

export interface Segment extends LabelStatus {
  track_id: string;
  start_frame: number;
  end_frame: number;
  span_s: number;
  risk_score?: number;
  est_pass_prob_095?: number;
  calibration_support?: string;
  native_category: string;
  risk_reasons?: string[];
  needs_review: boolean;
}

interface Candidate {
  track_id: string;
  target_track_id: string;
  kind: string;
  frame_index: number;
  reason: string;
}

interface ReviewContext {
  scene: string;
  names: Map<string, string>;
  jump: (id: string | undefined, frame: number) => void;
}

export const segments = createPanel<ReviewContext & {
  revision: number;
  categories: { value: string; label: string }[];
  review: (category: string, risk: number, preview?: BatchPreview) => Promise<BatchPreview | null>;
  list: Segment[];
  candidates: Candidate[];
  intermediate: (Track & { elapsed_s: number; box_count: number })[];
  editable: boolean;
  unreviewed: number;
  resolve: (candidate: Candidate, action: "merge" | "keep_separate") => void;
  accept: (segment: Segment) => void;
}>();

export interface BatchPreview {
  revision: number;
  blocked_untrusted_segments: string[];
  affected_box_count: number;
  affected_track_ids: string[];
  matched_segment_ids: string[];
  preserved_keyframe_count: number;
  skipped_needs_categorization_count: number;
}

interface Finding {
  track_id?: string;
  frame_index: number;
  severity: string;
}

export const quality = createPanel<ReviewContext & {
  checkPoints: () => Promise<void>;
  report: () => void;
  issues: (Finding & { issue_id: string; issue_type: string; comment: string; status: string })[];
  warnings: (Finding & { code: string; message: string })[];
  groups: {
    start_frame_index: number;
    end_frame_index: number;
    warning_count: number;
    severity: string;
    codes: string[];
    track_id?: string;
    representative_frame_index: number;
  }[];
  update: (id: string, status: "open" | "resolved" | "wontfix") => void;
}>();

export const classChoices = createPanel<{
  scene: string;
  options: { value: string; label: string; count: number }[];
  selected: string;
  choose: (value: string) => void;
}>();

export const guidance = createPanel<{
  text: string;
  action?: { label: string; run: () => void };
}>();

export const auditRows = createPanel<
  {
    action: string;
    summary: string;
    revision: number;
    actor: string;
    role: string;
  }[]
>();

export const lidarOnlyFrame = createPanel<{
  selected: {
    name: string;
    center: number[];
    size: number[];
    yaw: number;
    editable: boolean;
  } | null;
}>();
