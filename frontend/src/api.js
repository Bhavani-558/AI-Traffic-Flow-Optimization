import axios from 'axios';

export const API_BASE_URL = import.meta.env?.VITE_API_BASE_URL || 'http://127.0.0.1:8001';

export const RUN_DETECTION_TIMEOUT_MS = 60000;
export const STATUS_POLL_TIMEOUT_MS = 30000;

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
});

export default api;

export const getHealth = () => api.get('/api/health');
export const getDetections = () => api.get('/api/detections');
export const getTraffic = () => api.get('/api/traffic');
export const getMetrics = () => api.get('/api/metrics');
export const getVideos = () => api.get('/api/videos');
export const getSampleVideos = () => api.get('/api/sample-videos');

// Upload a video file (multipart/form-data)
export const uploadVideo = (file, onUploadProgress) => {
  const form = new FormData();
  form.append('file', file);
  return api.post('/api/upload-video', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000,
    onUploadProgress,
  });
};

// Start background vehicle detection & unique counting job
export const runVehicleDetection = ({
  source_type,
  filename,
  confidence = 0.25,
  frame_stride = 2,
}) =>
  api.post(
    '/api/vehicle-detection/run',
    {
      source_type,
      filename,
      confidence,
      frame_stride,
    },
    { timeout: RUN_DETECTION_TIMEOUT_MS }
  );

// Poll background vehicle detection job status
export const getVehicleDetectionStatus = (jobId, signal) =>
  api.get(`/api/vehicle-detection/status/${encodeURIComponent(jobId)}`, {
    timeout: STATUS_POLL_TIMEOUT_MS,
    ...(signal ? { signal } : {}),
  });

// Assess video traffic activity & optional TomTom road-segment congestion for a detection job
export const getVehicleDetectionCongestion = (
  jobId,
  { latitude, longitude, address } = {},
  signal
) => {
  const params = {};
  if (
    latitude !== undefined &&
    latitude !== null &&
    longitude !== undefined &&
    longitude !== null
  ) {
    params.latitude = latitude;
    params.longitude = longitude;
    if (address) {
      params.address = address;
    }
  }
  return api.get(`/api/vehicle-detection/congestion/${encodeURIComponent(jobId)}`, {
    params,
    timeout: 30000,
    signal,
  });
};

// Assess location-based traffic congestion from map coordinates
export const assessLocationCongestion = (
  { latitude, longitude, address },
  signal
) =>
  api.post(
    '/api/location/congestion',
    { latitude, longitude, address },
    { timeout: 30000, signal }
  );

// List completed YOLO detection jobs available for traffic analytics
export const getTrafficAnalyticsJobs = (signal) =>
  api.get('/api/traffic-analytics/jobs', { signal });

// Fetch detailed detection job analytics + optional TomTom congestion assessment
export const getTrafficAnalyticsJob = (
  jobId,
  { latitude, longitude, address } = {},
  signal
) => {
  const params = {};
  if (
    latitude !== undefined &&
    latitude !== null &&
    longitude !== undefined &&
    longitude !== null
  ) {
    params.latitude = latitude;
    params.longitude = longitude;
    if (address) {
      params.address = address;
    }
  }
  return api.get(`/api/traffic-analytics/jobs/${encodeURIComponent(jobId)}`, {
    params,
    timeout: 30000,
    signal,
  });
};
