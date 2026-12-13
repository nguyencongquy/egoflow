/* Thin HTTP JSON API client for N1-02B Studio. */

import { appState } from "./state.js";

export interface Scene {
  scene_token: string;
  name: string;
  status: string;
  revision: number;
  description?: string;
  batch_name?: string;
  batch_id: string;
  frame_count: number;
  track_count: number;
  box_count: number;
  prelabel_count: number;
  open_issues: number;
  open_blockers: number;
  assignee?: string;
}

export interface Batch {
  batch_id: string;
  name: string;
  done_count: number;
  scene_count: number;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly payload: Record<string, unknown>;
  readonly current_revision: unknown;
  constructor(status: number, code: string, message: string, payload: Record<string, unknown> = {}) {
    super(message || code || `HTTP ${status}`);
    this.status = status;
    this.code = code || "http_error";
    this.payload = payload;
    this.current_revision = payload.current_revision ?? null;
  }
}

async function request<T = unknown>(
  method: string,
  path: string,
  body?: unknown,
  { signal }: { signal?: AbortSignal } = {},
): Promise<T> {
  const headers: Record<string, string> = {
    "X-Actor": appState.actor || "operator",
    "X-Role": appState.role || "labeler",
  };
  const init: RequestInit = { method, headers, signal };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const resp = await fetch(path, init);
  const text = await resp.text();
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { message: text };
    }
  }
  if (!resp.ok) {
    throw new ApiClientError(
      resp.status,
      typeof parsed.error === "string" ? parsed.error : `http_${resp.status}`,
      typeof parsed.message === "string" ? parsed.message : resp.statusText,
      parsed,
    );
  }
  return parsed as T;
}

export const api = {
  getTaxonomy: () => request("GET", "/api/taxonomy"),
  listScenes: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    }
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ scenes: Scene[]; batches: Batch[] }>("GET", `/api/scenes${suffix}`);
  },
  ingestSample: (force = false) =>
    request<{ ingest: { ingested: unknown[] }; prelabels: { imported: number } }>(
      "POST",
      "/api/ingest/sample",
      { force },
    ),
  ingestNuScenes: (payload: unknown) =>
    request<{ ingested: unknown[]; skipped: unknown[] }>("POST", "/api/ingest/nuscenes", payload),
  importPrelabels: (sceneToken: string | null, payload: unknown): Promise<{ imported: number }> =>
    sceneToken
      ? request("POST", `/api/scenes/${encodeURIComponent(sceneToken)}/prelabels`, payload)
      : request("POST", "/api/prelabels", payload),
  importDetections: (sceneToken: string | null, payload: unknown) =>
    sceneToken
      ? request("POST", `/api/scenes/${encodeURIComponent(sceneToken)}/detections`, payload)
      : request("POST", "/api/detections", payload),
  reimportExport: (sceneToken: string | null, payload: unknown) =>
    sceneToken
      ? request("POST", `/api/scenes/${encodeURIComponent(sceneToken)}/reimport`, payload)
      : request("POST", "/api/reimport", payload),
  getScene: (token: string) => request("GET", `/api/scenes/${encodeURIComponent(token)}`),
  getSegments: (token: string) => request("GET", `/api/scenes/${encodeURIComponent(token)}/segments`),
  batchReviewSegments: (token: string, payload: unknown) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/segments/batch-review`, payload),
  updateSceneSettings: (token: string, payload: unknown) =>
    request("PATCH", `/api/scenes/${encodeURIComponent(token)}`, payload),
  transitionWorkflow: (token: string, payload: unknown) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/workflow`, payload),
  getFrame: (
    token: string,
    frameIndex: number,
    { stride = 1, signal }: { stride?: number; signal?: AbortSignal } = {},
  ) =>
    request(
      "GET",
      `/api/scenes/${encodeURIComponent(token)}/frames/${frameIndex}?stride=${stride}`,
      undefined,
      { signal },
    ),
  upsertBox: (token: string, payload: unknown) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/boxes`, payload),
  deleteBox: (token: string, frameIndex: number, trackId: string, baseRevision: number) =>
    request(
      "DELETE",
      `/api/scenes/${encodeURIComponent(token)}/boxes/${frameIndex}/${encodeURIComponent(trackId)}?base_revision=${baseRevision}`,
    ),
  applyTrackOp: (token: string, payload: unknown) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/tracks/op`, payload),
  undo: (token: string, baseRevision: number) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/undo`, { base_revision: baseRevision }),
  runQc: (token: string, checkPoints = false) =>
    request("GET", `/api/scenes/${encodeURIComponent(token)}/qc?check_points=${checkPoints ? 1 : 0}`),
  listIssues: (token: string) => request("GET", `/api/scenes/${encodeURIComponent(token)}/issues`),
  createIssue: (token: string, payload: unknown) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/issues`, payload),
  updateIssue: (token: string, issueId: string, payload: unknown) =>
    request("PATCH", `/api/scenes/${encodeURIComponent(token)}/issues/${issueId}`, payload),
  listEvents: (token: string, limit = 100) =>
    request("GET", `/api/scenes/${encodeURIComponent(token)}/events?limit=${limit}`),
  exportScene: (token: string, fmt = "standard") =>
    request("GET", `/api/scenes/${encodeURIComponent(token)}/export?format=${encodeURIComponent(fmt)}`),
  releaseScene: (token: string, payload: unknown) =>
    request("POST", `/api/scenes/${encodeURIComponent(token)}/release`, payload),
};
