import { config } from "@/lib/config";

export type HealthState = "ok" | "degraded" | "unavailable";

export interface DependencyStatus {
  status: HealthState;
  detail?: string | null;
}

export interface HealthResponse {
  status: HealthState;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  checks: Record<string, DependencyStatus>;
}

export type LectureStatus =
  | "uploaded"
  | "queued"
  | "processing"
  | "completed"
  | "failed";

export interface Lecture {
  id: string;
  original_filename: string;
  content_type: string;
  extension: string;
  file_size_bytes: number;
  duration_seconds: number | null;
  status: LectureStatus;
  error_message: string | null;
  stt_provider: string | null;
  transcription_model: string | null;
  language: string | null;
  created_at: string;
  updated_at: string;
  transcription_started_at: string | null;
  transcription_completed_at: string | null;
}

export interface LectureListResponse {
  lectures: Lecture[];
  total: number;
}

export interface TranscriptSegment {
  id: string;
  segment_index: number;
  start_time: number;
  end_time: number;
  text: string;
  speaker: string | null;
}

export interface TranscriptResponse {
  lecture_id: string;
  status: LectureStatus;
  stt_provider: string | null;
  transcription_model: string | null;
  language: string | null;
  duration_seconds: number | null;
  segments: TranscriptSegment[];
  full_text: string;
}

export interface TranscriptionJobResponse {
  lecture: Lecture;
  message: string;
}

export type ClaimKind =
  | "explicit_statement"
  | "allegation"
  | "example"
  | "speculation"
  | "inference";

export interface SourceReference {
  segment_ids: string[];
  start_time: number;
  end_time: number;
}

export interface GroundedClaim {
  text: string;
  kind: ClaimKind;
  sources: SourceReference[];
}

export interface GroundedSubtopic {
  title: string;
  sources: SourceReference[];
}

export interface GroundedTopic {
  title: string;
  sources: SourceReference[];
  subtopics: GroundedSubtopic[];
  claims: GroundedClaim[];
}

export interface GroundedDefinition {
  term: string;
  explanation: string;
  kind: ClaimKind;
  sources: SourceReference[];
}

export interface GroundedConcept {
  title: string;
  explanation: string;
  kind: ClaimKind;
  sources: SourceReference[];
  examples: GroundedClaim[];
}

export interface GroundedRelationship {
  source_concept: string;
  target_concept: string;
  description: string;
  relationship_kind: "dependency" | "comparison" | "causal" | "other";
  kind: ClaimKind;
  sources: SourceReference[];
}

export interface GroundedFormulaVariable {
  symbol: string;
  description: string | null;
  units: string | null;
  sources: SourceReference[];
}

export interface GroundedFormula {
  expression: string;
  transcription_status: "complete" | "uncertain" | "incomplete";
  uncertainty_note: string | null;
  sources: SourceReference[];
  variables: GroundedFormulaVariable[];
  usage: GroundedClaim[];
}

export type GroundedExamRelevanceItem = GroundedClaim;

export interface GroundedExamRelevance {
  explicit_hints: GroundedExamRelevanceItem[];
  emphasized_topics: GroundedExamRelevanceItem[];
  important_material: GroundedExamRelevanceItem[];
  inferred_potential_relevance: GroundedExamRelevanceItem[];
}

export interface LectureAnalysisContent {
  overview: GroundedClaim[];
  summary: GroundedClaim[];
  topics: GroundedTopic[];
  key_explanations: GroundedClaim[];
  definitions: GroundedDefinition[];
  concepts: GroundedConcept[];
  relationships: GroundedRelationship[];
  formulas: GroundedFormula[];
  exam_relevance: GroundedExamRelevance;
}

export interface LectureAnalysisMetadata {
  id: string;
  lecture_id: string;
  schema_version: string;
  prompt_version: string;
  llm_provider: string;
  llm_model: string;
  transcript_sha256: string;
  source_segment_count: number;
  created_at: string;
}

export interface LectureAnalysis extends LectureAnalysisMetadata, LectureAnalysisContent {}

export interface LectureAnalysisListResponse {
  analyses: LectureAnalysisMetadata[];
  total: number;
}

interface ErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as ErrorEnvelope;
    if (body.error?.message) {
      return new ApiError(body.error.message, response.status, body.error.code);
    }
  } catch {
    // Fall back to generic status message when response body is not JSON.
  }
  return new ApiError(`Request failed with HTTP ${response.status}`, response.status);
}

export async function fetchBackendHealth(
  signal?: AbortSignal,
): Promise<HealthResponse> {
  const response = await fetch(`${config.apiBaseUrl}/api/v1/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as HealthResponse;
}

export async function listLectures(
  signal?: AbortSignal,
): Promise<LectureListResponse> {
  const response = await fetch(`${config.apiBaseUrl}/api/v1/lectures`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as LectureListResponse;
}

export async function getTranscript(
  lectureId: string,
  signal?: AbortSignal,
): Promise<TranscriptResponse> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}/transcript`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as TranscriptResponse;
}

export async function startTranscription(
  lectureId: string,
): Promise<TranscriptionJobResponse> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}/transcribe`,
    {
      method: "POST",
      headers: { Accept: "application/json" },
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as TranscriptionJobResponse;
}

export async function getLatestAnalysis(
  lectureId: string,
  signal?: AbortSignal,
): Promise<LectureAnalysis> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}/analysis`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as LectureAnalysis;
}

export async function createAnalysis(lectureId: string): Promise<LectureAnalysis> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}/analysis`,
    {
      method: "POST",
      headers: { Accept: "application/json" },
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as LectureAnalysis;
}

export async function listAnalyses(
  lectureId: string,
  signal?: AbortSignal,
): Promise<LectureAnalysisListResponse> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}/analyses`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as LectureAnalysisListResponse;
}

export async function getAnalysis(
  lectureId: string,
  analysisId: string,
  signal?: AbortSignal,
): Promise<LectureAnalysis> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}/analyses/${encodeURIComponent(analysisId)}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as LectureAnalysis;
}

export async function deleteLecture(lectureId: string): Promise<void> {
  const response = await fetch(
    `${config.apiBaseUrl}/api/v1/lectures/${encodeURIComponent(lectureId)}`,
    {
      method: "DELETE",
      headers: { Accept: "application/json" },
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
}

/**
 * Uploads a lecture audio file using XMLHttpRequest so the UI can show
 * accurate byte-level upload progress.
 */
export function uploadLecture(
  file: File,
  options: {
    autoTranscribe: boolean;
    onProgress?: (percent: number) => void;
  },
): Promise<Lecture> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const query = options.autoTranscribe ? "?auto_transcribe=true" : "";
    xhr.open("POST", `${config.apiBaseUrl}/api/v1/lectures${query}`);
    xhr.setRequestHeader("Accept", "application/json");

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && options.onProgress) {
        const percent = Math.round((event.loaded / event.total) * 100);
        options.onProgress(percent);
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as Lecture);
        } catch {
          reject(new ApiError("Unexpected response from server.", xhr.status));
        }
        return;
      }
      try {
        const body = JSON.parse(xhr.responseText) as ErrorEnvelope;
        reject(
          new ApiError(
            body.error?.message || `Upload failed with HTTP ${xhr.status}`,
            xhr.status,
            body.error?.code,
          ),
        );
      } catch {
        reject(new ApiError(`Upload failed with HTTP ${xhr.status}`, xhr.status));
      }
    };

    xhr.onerror = () => {
      reject(
        new ApiError(
          "Network error during upload. Check that the backend server is running.",
          0,
        ),
      );
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}
