/**
 * Lightweight metadata persistence helpers using localStorage.
 * Stores only compact metadata and backend job/location references — never large video blobs
 * or large frame-by-frame arrays.
 */

export const STORAGE_KEYS = {
  LOCATION: 'selectedLocation',
  DETECTION_JOB: 'selectedDetectionJob',
  DETECTION_SOURCE: 'selectedDetectionSource',
};

export const PERSISTENCE_EVENT = 'app:persistence-changed';

function safeReadJson(key) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : null;
  } catch {
    return null;
  }
}

function safeWriteJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    window.dispatchEvent(new CustomEvent(PERSISTENCE_EVENT, { detail: { key } }));
  } catch (err) {
    console.error(`Failed to persist ${key}:`, err);
  }
}

function safeRemove(key) {
  try {
    localStorage.removeItem(key);
    window.dispatchEvent(new CustomEvent(PERSISTENCE_EVENT, { detail: { key } }));
  } catch (err) {
    console.error(`Failed to clear ${key}:`, err);
  }
}

/**
 * Compact location assessment snapshot suitable for localStorage persistence.
 */
export function compactLocationAssessment(assessment) {
  if (!assessment || typeof assessment !== 'object') return null;

  const lt = assessment.live_traffic;
  const est = assessment.estimated_assessment;
  const infra = assessment.infrastructure_context;

  return {
    assessed_at: assessment.assessed_at || new Date().toISOString(),
    temporal_context: assessment.temporal_context || null,
    live_traffic: lt
      ? {
          available: Boolean(lt.available),
          status: lt.status ?? null,
          provider: lt.provider ?? null,
          current_speed_kmh: lt.current_speed_kmh ?? null,
          free_flow_speed_kmh: lt.free_flow_speed_kmh ?? null,
          current_travel_time_s: lt.current_travel_time_s ?? null,
          free_flow_travel_time_s: lt.free_flow_travel_time_s ?? null,
          speed_ratio: lt.speed_ratio ?? null,
          confidence: lt.confidence ?? null,
          observed_at: lt.observed_at ?? null,
          error: lt.error ?? null,
          note: lt.note ?? null,
        }
      : null,
    estimated_assessment: est
      ? {
          available: Boolean(est.available),
          status: est.status ?? null,
          congestion_level: est.congestion_level ?? null,
          congestion_score: est.congestion_score ?? null,
          speed_ratio: est.speed_ratio ?? null,
          confidence: est.confidence ?? null,
          observed_at: est.observed_at ?? null,
          reason: est.reason ?? null,
        }
      : null,
    infrastructure_context: infra
      ? {
          available: Boolean(infra.available),
          status: infra.status ?? null,
          vehicular_road_count: infra.vehicular_road_count ?? 0,
          dominant_highway: infra.dominant_highway ?? null,
          road_classifications: infra.road_classifications ?? {},
        }
      : null,
  };
}

export function loadConfirmedLocation() {
  const parsed = safeReadJson(STORAGE_KEYS.LOCATION);
  if (!parsed) return null;
  const lat = Number(parsed.latitude);
  const lng = Number(parsed.longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;

  const address =
    typeof parsed.address === 'string'
      ? parsed.address
      : typeof parsed.fullAddress === 'string'
        ? parsed.fullAddress
        : '';

  return {
    latitude: lat,
    longitude: lng,
    name: typeof parsed.name === 'string' ? parsed.name : '',
    address,
    fullAddress: typeof parsed.fullAddress === 'string' ? parsed.fullAddress : address,
    area: typeof parsed.area === 'string' ? parsed.area : '',
    city: typeof parsed.city === 'string' ? parsed.city : '',
    state: typeof parsed.state === 'string' ? parsed.state : '',
    country: typeof parsed.country === 'string' ? parsed.country : '',
    confirmedAt: typeof parsed.confirmedAt === 'string' ? parsed.confirmedAt : null,
    latestAssessment:
      parsed.latestAssessment && typeof parsed.latestAssessment === 'object'
        ? parsed.latestAssessment
        : null,
    assessmentSavedAt:
      typeof parsed.assessmentSavedAt === 'string' ? parsed.assessmentSavedAt : null,
  };
}

export function saveConfirmedLocation(payload) {
  if (!payload) return null;
  const lat = Number(payload.latitude);
  const lng = Number(payload.longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;

  const existing = loadConfirmedLocation();
  const sameCoords =
    existing &&
    Math.abs(existing.latitude - lat) < 1e-6 &&
    Math.abs(existing.longitude - lng) < 1e-6;

  const record = {
    latitude: lat,
    longitude: lng,
    name: typeof payload.name === 'string' ? payload.name : '',
    address: typeof payload.address === 'string' ? payload.address : '',
    fullAddress:
      typeof payload.fullAddress === 'string'
        ? payload.fullAddress
        : typeof payload.address === 'string'
          ? payload.address
          : '',
    area: typeof payload.area === 'string' ? payload.area : '',
    city: typeof payload.city === 'string' ? payload.city : '',
    state: typeof payload.state === 'string' ? payload.state : '',
    country: typeof payload.country === 'string' ? payload.country : '',
    confirmedAt: payload.confirmedAt || new Date().toISOString(),
    latestAssessment:
      payload.latestAssessment !== undefined
        ? compactLocationAssessment(payload.latestAssessment)
        : sameCoords
          ? existing.latestAssessment
          : null,
    assessmentSavedAt:
      payload.assessmentSavedAt !== undefined
        ? payload.assessmentSavedAt
        : sameCoords
          ? existing.assessmentSavedAt
          : null,
  };

  safeWriteJson(STORAGE_KEYS.LOCATION, record);
  return record;
}

export function updateConfirmedLocationAssessment(expectedCoords, assessment) {
  const existing = loadConfirmedLocation();
  if (!existing || !expectedCoords) return null;
  if (
    Math.abs(existing.latitude - Number(expectedCoords.latitude)) > 1e-5 ||
    Math.abs(existing.longitude - Number(expectedCoords.longitude)) > 1e-5
  ) {
    return null;
  }
  const compacted = compactLocationAssessment(assessment);
  const nowIso = new Date().toISOString();
  const updated = {
    ...existing,
    latestAssessment: compacted,
    assessmentSavedAt: compacted?.assessed_at || nowIso,
  };
  safeWriteJson(STORAGE_KEYS.LOCATION, updated);
  return updated;
}

export function clearConfirmedLocation() {
  safeRemove(STORAGE_KEYS.LOCATION);
}

/**
 * Compact detection job snapshot (no blobs, no frame arrays).
 */
export function loadDetectionJob() {
  const parsed = safeReadJson(STORAGE_KEYS.DETECTION_JOB);
  if (!parsed || typeof parsed.jobId !== 'string' || !parsed.jobId.trim()) {
    return null;
  }
  return parsed;
}

export function saveDetectionJob(jobStatus, extraMeta = {}) {
  if (!jobStatus || !jobStatus.job_id) return null;
  const existing = loadDetectionJob();
  const sameJob = existing && existing.jobId === jobStatus.job_id;

  const summary = jobStatus.summary || (sameJob ? existing.summarySnapshot : null);
  const filename =
    jobStatus.filename ||
    summary?.source_video ||
    extraMeta.filename ||
    (sameJob ? existing.filename : '');
  const originalFilename =
    extraMeta.originalFilename ||
    (sameJob ? existing.originalFilename : '') ||
    filename;

  const record = {
    jobId: String(jobStatus.job_id),
    sourceType: jobStatus.source_type ?? extraMeta.sourceType ?? (sameJob ? existing.sourceType : null),
    filename: filename || '',
    originalFilename: originalFilename || filename || '',
    selectedSampleName:
      extraMeta.selectedSampleName ?? (sameJob ? existing.selectedSampleName : null),
    confidence: jobStatus.confidence ?? extraMeta.confidence ?? (sameJob ? existing.confidence : 0.25),
    frameStride:
      jobStatus.frame_stride ?? extraMeta.frameStride ?? (sameJob ? existing.frameStride : 2),
    status: jobStatus.status || 'queued',
    progress: Number(jobStatus.progress ?? (jobStatus.status === 'completed' ? 100 : 0)),
    processedFrames: Number(jobStatus.processed_frames ?? summary?.video_info?.processed_frames ?? 0),
    totalFrames: Number(jobStatus.total_frames ?? summary?.video_info?.total_frames ?? 0),
    uniqueVehiclesSoFar: Number(
      jobStatus.unique_vehicles_so_far ?? summary?.counts?.total_unique_vehicles ?? 0
    ),
    error: jobStatus.error ?? null,
    annotatedVideoUrl:
      jobStatus.annotated_video_url ?? (sameJob ? existing.annotatedVideoUrl : null),
    countsCsvUrl: jobStatus.counts_csv_url ?? (sameJob ? existing.countsCsvUrl : null),
    summaryJsonUrl: jobStatus.summary_json_url ?? (sameJob ? existing.summaryJsonUrl : null),
    updatedAt: jobStatus.updated_at || new Date().toISOString(),
    summarySnapshot: summary
      ? {
          job_id: summary.job_id ?? jobStatus.job_id,
          source_video: summary.source_video ?? filename ?? null,
          processing_time_s: summary.processing_time_s ?? null,
          settings: summary.settings ?? null,
          video_info: summary.video_info ?? null,
          counts: summary.counts ?? null,
          model_classes: summary.model_classes ?? null,
        }
      : null,
  };

  safeWriteJson(STORAGE_KEYS.DETECTION_JOB, record);
  return record;
}

export function clearDetectionJob() {
  safeRemove(STORAGE_KEYS.DETECTION_JOB);
}

export function loadDetectionSource() {
  return safeReadJson(STORAGE_KEYS.DETECTION_SOURCE);
}

export function saveDetectionSource(sourceMeta) {
  if (!sourceMeta || typeof sourceMeta !== 'object') return null;
  const record = {
    activeSourceType: sourceMeta.activeSourceType === 'upload' ? 'upload' : 'sample',
    selectedSampleFilename: sourceMeta.selectedSampleFilename || null,
    uploadSuccess: sourceMeta.uploadSuccess
      ? {
          filename: sourceMeta.uploadSuccess.filename || '',
          original: sourceMeta.uploadSuccess.original || '',
          size: Number(sourceMeta.uploadSuccess.size || 0),
        }
      : null,
    confidence: Number.isFinite(Number(sourceMeta.confidence)) ? Number(sourceMeta.confidence) : 0.25,
    frameStride: Number.isFinite(Number(sourceMeta.frameStride))
      ? Number(sourceMeta.frameStride)
      : 2,
  };
  safeWriteJson(STORAGE_KEYS.DETECTION_SOURCE, record);
  return record;
}

export function clearDetectionSource() {
  safeRemove(STORAGE_KEYS.DETECTION_SOURCE);
}
