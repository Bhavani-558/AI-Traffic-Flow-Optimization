import * as React from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Collapse,
  FormControl,
  InputLabel,
  LinearProgress,
  MenuItem,
  Paper,
  Select,
  Stack,
  Typography,
} from '@mui/material';
import AccessTimeIcon from '@mui/icons-material/AccessTime';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ClearIcon from '@mui/icons-material/Clear';
import DirectionsCarIcon from '@mui/icons-material/DirectionsCar';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import LocationOnIcon from '@mui/icons-material/LocationOn';
import LooksOneIcon from '@mui/icons-material/LooksOne';
import MapIcon from '@mui/icons-material/Map';
import MovieIcon from '@mui/icons-material/Movie';
import RefreshIcon from '@mui/icons-material/Refresh';
import SpeedIcon from '@mui/icons-material/Speed';
import TimelineIcon from '@mui/icons-material/Timeline';
import TrafficIcon from '@mui/icons-material/Traffic';
import VideocamIcon from '@mui/icons-material/Videocam';
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  assessLocationCongestion,
  getTrafficAnalyticsJob,
  getTrafficAnalyticsJobs,
} from '../api';
import {
  clearConfirmedLocation,
  clearDetectionJob,
  loadConfirmedLocation,
  loadDetectionJob,
  loadDetectionSource,
  PERSISTENCE_EVENT,
  saveDetectionJob,
  STORAGE_KEYS,
  updateConfirmedLocationAssessment,
} from '../persistence';
import { THEME_COLORS } from '../theme';

const CANONICAL_VEHICLE_CLASSES = [
  'Hatchback',
  'Sedan',
  'SUV',
  'MUV',
  'Bus',
  'Truck',
  'Three-wheeler',
  'Two-wheeler',
  'LCV',
  'Mini-bus',
  'Tempo-traveller',
  'Bicycle',
  'Van',
];

const LEVEL_COLOR = {
  LOW: 'success',
  MODERATE: 'warning',
  MEDIUM: 'warning',
  HIGH: 'error',
  SEVERE: 'error',
};

const CONGESTION_BAR_COLOR = {
  LOW: THEME_COLORS.success,
  MODERATE: THEME_COLORS.warning,
  MEDIUM: THEME_COLORS.warning,
  HIGH: THEME_COLORS.error,
  SEVERE: '#991B1B',
};

function formatMetricOrUnavailable(value, suffix = '') {
  if (value === null || value === undefined || value === '') {
    return 'Unavailable';
  }
  return suffix ? `${value}${suffix}` : String(value);
}

function formatTimestamp(isoValue) {
  if (!isoValue || typeof isoValue !== 'string') return null;
  const dt = new Date(isoValue);
  if (Number.isNaN(dt.getTime())) return isoValue;
  return dt.toLocaleString([], {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function formatShortJobId(jobId) {
  if (!jobId) return '';
  const trimmed = String(jobId).trim();
  return trimmed.length > 12 ? trimmed.slice(0, 12) : trimmed;
}

function formatResolution(rawResolution) {
  if (!rawResolution || typeof rawResolution !== 'string') return null;
  return rawResolution.replace(/\s*[xX×]\s*/g, ' × ').trim();
}

function looksLikeGeneratedFilename(name) {
  if (!name || typeof name !== 'string') return false;
  return /^[a-f0-9]{32}(?:\.[a-z0-9]+)?$/i.test(name.trim());
}

function resolveOriginalVideoFilename({
  jobId,
  sourceVideo,
  jobOriginalFilename,
  savedJobMeta,
  detectionSource,
  knownFilenames,
}) {
  if (jobOriginalFilename && !looksLikeGeneratedFilename(jobOriginalFilename)) {
    return jobOriginalFilename;
  }

  if (
    jobId &&
    savedJobMeta?.jobId === jobId &&
    savedJobMeta?.originalFilename &&
    (savedJobMeta.originalFilename !== savedJobMeta.filename ||
      !looksLikeGeneratedFilename(savedJobMeta.originalFilename))
  ) {
    return savedJobMeta.originalFilename;
  }

  if (
    sourceVideo &&
    detectionSource?.uploadSuccess?.filename === sourceVideo &&
    detectionSource?.uploadSuccess?.original
  ) {
    return detectionSource.uploadSuccess.original;
  }

  if (
    sourceVideo &&
    savedJobMeta?.filename === sourceVideo &&
    savedJobMeta?.originalFilename &&
    savedJobMeta.originalFilename !== savedJobMeta.filename
  ) {
    return savedJobMeta.originalFilename;
  }

  if (jobId && knownFilenames?.byJobId?.[jobId]) {
    return knownFilenames.byJobId[jobId];
  }

  if (sourceVideo && knownFilenames?.bySource?.[sourceVideo]) {
    return knownFilenames.bySource[sourceVideo];
  }

  return (
    jobOriginalFilename ||
    (jobId && savedJobMeta?.jobId === jobId ? savedJobMeta.originalFilename : null) ||
    sourceVideo ||
    null
  );
}

function buildLocationExplanation(estimated, live) {
  if (!estimated) return '';
  if (estimated.available || estimated.status === 'available') {
    const level = estimated.congestion_level
      ? String(estimated.congestion_level).toLowerCase()
      : 'measured';
    const score =
      estimated.congestion_score !== null && estimated.congestion_score !== undefined
        ? `${estimated.congestion_score}/100`
        : 'N/A';
    const speedNote =
      live?.current_speed_kmh !== null &&
        live?.current_speed_kmh !== undefined &&
        live?.free_flow_speed_kmh !== null &&
        live?.free_flow_speed_kmh !== undefined
        ? ` Observed road speed (${live.current_speed_kmh} km/h) compared with free-flow speed (${live.free_flow_speed_kmh} km/h) produces a speed-reduction congestion score of ${score}.`
        : '';
    return `Road-segment telemetry indicates ${level} congestion (${score}) at the confirmed coordinates.${speedNote}`;
  }

  const rawReason = String(estimated.reason || '')
    .replace(/\btomtom\b/gi, 'live road')
    .replace(/\s+/g, ' ')
    .trim();
  if (!rawReason || (/coordinate|location/i.test(rawReason) && /select|provide|missing|none|no /i.test(rawReason))) {
    return 'Confirm road coordinates on the Dashboard map to retrieve road-segment traffic conditions.';
  }
  if (/confidence|speed ratio|insufficient|unavailable/i.test(rawReason)) {
    return 'Live road-segment speed measurements are currently unavailable or below the required quality threshold for this location.';
  }
  return rawReason;
}

function buildVideoInsights(videoSummary, videoMeta, detectedClasses, timeSeries) {
  if (!videoSummary) return [];
  const items = [];

  if (Array.isArray(detectedClasses) && detectedClasses.length > 0) {
    const top = detectedClasses[0];
    const second = detectedClasses.length > 1 ? detectedClasses[1] : null;
    if (detectedClasses.length === 1) {
      items.push(
        `Dominant traffic composition: ${top.vehicleClass} accounts for ${top.pct}% of all tracked vehicles.`
      );
    } else {
      items.push(
        `Dominant vehicle class is ${top.vehicleClass} (${top.pct}% share)${
          second ? `, followed by ${second.vehicleClass} (${second.pct}%)` : ''
        } across ${detectedClasses.length} observed vehicle classes.`
      );
    }
  }

  const validSeries = Array.isArray(timeSeries)
    ? timeSeries.filter(
        (pt) =>
          pt &&
          pt.frame_vehicle_count !== null &&
          pt.frame_vehicle_count !== undefined &&
          Number.isFinite(Number(pt.frame_vehicle_count))
      )
    : [];

  if (validSeries.length >= 4) {
    const mid = Math.floor(validSeries.length / 2);
    const firstAvg =
      validSeries.slice(0, mid).reduce((acc, pt) => acc + Number(pt.frame_vehicle_count), 0) / mid;
    const secondAvg =
      validSeries.slice(mid).reduce((acc, pt) => acc + Number(pt.frame_vehicle_count), 0) /
      (validSeries.length - mid);
    if (firstAvg > 0) {
      const pctDelta = ((secondAvg - firstAvg) / firstAvg) * 100;
      if (pctDelta >= 15) {
        items.push(
          `Traffic volume builds over the clip, rising from ${firstAvg.toFixed(1)} vehicles/frame in the first half to ${secondAvg.toFixed(1)} in the second half.`
        );
      } else if (pctDelta <= -15) {
        items.push(
          `Traffic volume eases over the clip, declining from ${firstAvg.toFixed(1)} vehicles/frame in the first half to ${secondAvg.toFixed(1)} in the second half.`
        );
      } else {
        items.push(
          `Frame occupancy stays steady across the clip (${firstAvg.toFixed(1)} to ${secondAvg.toFixed(1)} vehicles/frame between halves).`
        );
      }
    }
  } else if (
    videoSummary.total_unique_vehicles !== null &&
    videoSummary.total_unique_vehicles !== undefined &&
    videoMeta?.processed_frames
  ) {
    items.push(
      `Tracked ${videoSummary.total_unique_vehicles} distinct vehicles across ${videoMeta.processed_frames} sampled frames.`
    );
  }

  const peak = videoSummary.peak_vehicles_per_frame;
  const peakFrame = videoSummary.peak_frame_index;
  const avg = videoSummary.avg_vehicles_per_frame;
  if (peak !== null && peak !== undefined) {
    let peakTimeText = '';
    if (validSeries.length > 0) {
      const peakPt = validSeries.reduce(
        (best, cur) =>
          Number(cur.frame_vehicle_count) > Number(best.frame_vehicle_count) ? cur : best,
        validSeries[0]
      );
      if (peakPt?.timestamp_s !== null && peakPt?.timestamp_s !== undefined) {
        peakTimeText = ` around ${peakPt.timestamp_s}s`;
      }
    }
    const framePart =
      peakFrame !== null && peakFrame !== undefined ? ` (frame #${peakFrame})` : '';
    const ratioPart =
      avg !== null && avg !== undefined && Number(avg) > 0
        ? `, ${(Number(peak) / Number(avg)).toFixed(1)}x the clip mean`
        : '';
    items.push(
      `Observed peak congestion reached ${peak} simultaneous vehicle${
        peak === 1 ? '' : 's'
      }${peakTimeText}${framePart}${ratioPart}.`
    );
  }

  return items.slice(0, 3);
}

const cardSx = {
  backgroundColor: THEME_COLORS.cardBg,
  borderColor: THEME_COLORS.border,
  borderRadius: 2.5,
  boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
};

const overviewCardSx = {
  ...cardSx,
  width: '100%',
  maxWidth: '100%',
  height: 'auto',
  minHeight: 120,
  minWidth: 0,
  overflow: 'visible',
  display: 'flex',
  flexDirection: 'column',
  boxSizing: 'border-box',
};

const overviewCardContentSx = {
  p: 2,
  '&:last-child': { pb: 2 },
  width: '100%',
  maxWidth: '100%',
  height: 'auto',
  flexGrow: 1,
  display: 'flex',
  flexDirection: 'column',
  justifyContent: 'space-between',
  gap: 1.5,
  minWidth: 0,
  overflow: 'visible',
  boxSizing: 'border-box',
};

const overviewIconBadgeSx = {
  width: 28,
  height: 28,
  borderRadius: 1.25,
  backgroundColor: '#E8EFF8',
  color: THEME_COLORS.primary,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  flexShrink: 0,
};

const chartTooltipStyle = {
  backgroundColor: THEME_COLORS.cardBg,
  borderColor: THEME_COLORS.border,
  borderRadius: 8,
  fontSize: 12,
  boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
};

const locationMetricCardSx = {
  p: 1.75,
  borderRadius: 1.75,
  borderColor: THEME_COLORS.border,
  backgroundColor: THEME_COLORS.cardBg,
  display: 'flex',
  flexDirection: 'column',
  justifyContent: 'space-between',
  gap: 1,
  width: '100%',
  maxWidth: '100%',
  height: 'auto',
  minHeight: 96,
  minWidth: 0,
  overflow: 'visible',
  boxSizing: 'border-box',
};

const videoKpiCardSx = {
  p: 1.75,
  borderRadius: 1.75,
  borderColor: THEME_COLORS.border,
  backgroundColor: THEME_COLORS.pageBg,
  display: 'flex',
  flexDirection: 'column',
  justifyContent: 'space-between',
  gap: 0.75,
  width: '100%',
  maxWidth: '100%',
  height: 'auto',
  minHeight: 112,
  minWidth: 0,
  overflow: 'visible',
  boxSizing: 'border-box',
};

const overviewLabelSx = {
  lineHeight: 1.35,
  whiteSpace: 'normal',
  overflow: 'visible',
};

const overviewValueSx = {
  fontSize: '1rem',
  lineHeight: 1.4,
  whiteSpace: 'normal',
  overflow: 'visible',
  overflowWrap: 'anywhere',
  wordBreak: 'normal',
  fontVariantNumeric: 'tabular-nums',
};

export default function TrafficAnalytics() {
  const navigate = useNavigate();
  const initialLocation = useMemo(() => loadConfirmedLocation(), []);
  const initialJob = useMemo(() => loadDetectionJob(), []);
  const initialSource = useMemo(() => loadDetectionSource(), []);
  const [detectionSource, setDetectionSource] = useState(() => initialSource);
  const [knownFilenames, setKnownFilenames] = useState(() => {
    const byJobId = {};
    const bySource = {};
    if (
      initialJob?.jobId &&
      initialJob?.originalFilename &&
      (initialJob.originalFilename !== initialJob.filename ||
        !looksLikeGeneratedFilename(initialJob.originalFilename))
    ) {
      byJobId[initialJob.jobId] = initialJob.originalFilename;
      if (initialJob.filename) {
        bySource[initialJob.filename] = initialJob.originalFilename;
      }
    }
    if (
      initialSource?.uploadSuccess?.filename &&
      initialSource?.uploadSuccess?.original
    ) {
      bySource[initialSource.uploadSuccess.filename] = initialSource.uploadSuccess.original;
    }
    return { byJobId, bySource };
  });

  // --- Source 1: Dashboard Location Analytics state ---
  const [confirmedLocation, setConfirmedLocation] = useState(() => initialLocation);
  const [locationAssessment, setLocationAssessment] = useState(
    () => initialLocation?.latestAssessment || null
  );
  const [locationIsSaved, setLocationIsSaved] = useState(
    () => Boolean(initialLocation?.latestAssessment)
  );
  const [locationLoading, setLocationLoading] = useState(() =>
    Boolean(initialLocation && !initialLocation.latestAssessment)
  );
  const [locationError, setLocationError] = useState(null);
  const [locationExplainOpen, setLocationExplainOpen] = useState(false);

  const locationAbortRef = useRef(null);
  const locationReqSeqRef = useRef(0);

  // --- Source 2: Video Detection Analytics state ---
  const [jobs, setJobs] = useState([]);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [jobsError, setJobsError] = useState(null);
  const [selectedJobId, setSelectedJobId] = useState(() => initialJob?.jobId || '');
  const [savedJobMeta, setSavedJobMeta] = useState(() => initialJob);

  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(() => Boolean(initialJob?.jobId));
  const [detailError, setDetailError] = useState(null);
  const [unavailableJobNotice, setUnavailableJobNotice] = useState(null);

  const detailAbortRef = useRef(null);
  const detailReqSeqRef = useRef(0);

  // Fetch fresh live location congestion for confirmed Dashboard location
  const fetchLiveLocationAssessment = useCallback(async (loc) => {
    if (!loc) return;
    if (locationAbortRef.current) {
      locationAbortRef.current.abort();
    }
    const controller = new AbortController();
    locationAbortRef.current = controller;
    locationReqSeqRef.current += 1;
    const seq = locationReqSeqRef.current;

    setLocationLoading(true);
    setLocationError(null);
    try {
      const res = await assessLocationCongestion(
        {
          latitude: loc.latitude,
          longitude: loc.longitude,
          address: loc.address || loc.fullAddress || undefined,
        },
        controller.signal
      );
      if (seq !== locationReqSeqRef.current) return;
      setLocationAssessment(res.data);
      setLocationIsSaved(false);
      const updated = updateConfirmedLocationAssessment(loc, res.data);
      if (updated) {
        setConfirmedLocation(updated);
      }
    } catch (e) {
      if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') return;
      if (seq !== locationReqSeqRef.current) return;
      setLocationError(
        e?.response?.data?.detail || e?.message || 'Failed to refresh live location congestion.'
      );
    } finally {
      if (seq === locationReqSeqRef.current && !controller.signal.aborted) {
        setLocationLoading(false);
      }
    }
  }, []);

  // On mount: if confirmed location exists without a saved assessment snapshot, fetch it once
  useEffect(() => {
    if (!initialLocation || initialLocation.latestAssessment) {
      return () => {
        if (locationAbortRef.current) {
          locationAbortRef.current.abort();
        }
      };
    }

    const controller = new AbortController();
    locationAbortRef.current = controller;
    locationReqSeqRef.current += 1;
    const seq = locationReqSeqRef.current;

    assessLocationCongestion(
      {
        latitude: initialLocation.latitude,
        longitude: initialLocation.longitude,
        address: initialLocation.address || initialLocation.fullAddress || undefined,
      },
      controller.signal
    )
      .then((res) => {
        if (seq !== locationReqSeqRef.current) return;
        setLocationAssessment(res.data);
        setLocationIsSaved(false);
        const updated = updateConfirmedLocationAssessment(initialLocation, res.data);
        if (updated) {
          setConfirmedLocation(updated);
        }
      })
      .catch((e) => {
        if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') return;
        if (seq !== locationReqSeqRef.current) return;
        setLocationError(
          e?.response?.data?.detail || e?.message || 'Failed to load live location congestion.'
        );
      })
      .finally(() => {
        if (seq === locationReqSeqRef.current && !controller.signal.aborted) {
          setLocationLoading(false);
        }
      });

    return () => {
      controller.abort();
      if (locationAbortRef.current) {
        locationAbortRef.current.abort();
      }
    };
  }, [initialLocation]);

  // Keep Location & Video persistence synced independently across routes/tabs
  useEffect(() => {
    const handlePersistenceSync = (event) => {
      const changedKey =
        event?.type === 'storage' ? event.key : event?.detail?.key;

      if (!changedKey || changedKey === STORAGE_KEYS.LOCATION) {
        const nextLoc = loadConfirmedLocation();
        setConfirmedLocation(nextLoc);
        if (!nextLoc) {
          if (locationAbortRef.current) {
            locationAbortRef.current.abort();
          }
          setLocationAssessment(null);
          setLocationError(null);
          setLocationLoading(false);
          setLocationIsSaved(false);
          setLocationExplainOpen(false);
        } else if (nextLoc.latestAssessment) {
          setLocationAssessment(nextLoc.latestAssessment);
          setLocationIsSaved(true);
        }
      }

      if (!changedKey || changedKey === STORAGE_KEYS.DETECTION_SOURCE) {
        const nextSource = loadDetectionSource();
        setDetectionSource(nextSource);
        if (nextSource?.uploadSuccess?.filename && nextSource?.uploadSuccess?.original) {
          setKnownFilenames((prev) => ({
            ...prev,
            bySource: {
              ...prev.bySource,
              [nextSource.uploadSuccess.filename]: nextSource.uploadSuccess.original,
            },
          }));
        }
      }

      if (!changedKey || changedKey === STORAGE_KEYS.DETECTION_JOB) {
        const nextJob = loadDetectionJob();
        setSavedJobMeta(nextJob);
        if (
          nextJob?.jobId &&
          nextJob?.originalFilename &&
          (nextJob.originalFilename !== nextJob.filename ||
            !looksLikeGeneratedFilename(nextJob.originalFilename))
        ) {
          setKnownFilenames((prev) => ({
            byJobId: { ...prev.byJobId, [nextJob.jobId]: nextJob.originalFilename },
            bySource: nextJob.filename
              ? { ...prev.bySource, [nextJob.filename]: nextJob.originalFilename }
              : prev.bySource,
          }));
        }
        if (!nextJob) {
          if (detailAbortRef.current) {
            detailAbortRef.current.abort();
          }
          setSelectedJobId('');
          setDetail(null);
          setDetailError(null);
          setDetailLoading(false);
        } else if (nextJob.jobId !== selectedJobId) {
          setSelectedJobId(nextJob.jobId);
          setDetailLoading(true);
        }
      }
    };

    window.addEventListener('storage', handlePersistenceSync);
    window.addEventListener(PERSISTENCE_EVENT, handlePersistenceSync);
    return () => {
      window.removeEventListener('storage', handlePersistenceSync);
      window.removeEventListener(PERSISTENCE_EVENT, handlePersistenceSync);
    };
  }, [selectedJobId]);

  // Load completed detection jobs list for job switcher
  useEffect(() => {
    const controller = new AbortController();
    getTrafficAnalyticsJobs(controller.signal)
      .then((res) => {
        const list = Array.isArray(res.data?.jobs) ? res.data.jobs : [];
        setJobs(list);
        setJobsError(null);
      })
      .catch((e) => {
        if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') return;
        setJobs([]);
        setJobsError(
          e?.response?.data?.detail || e?.message || 'Failed to load detection jobs.'
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setJobsLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, []);

  // Fetch Video Detection Analytics independently for selectedJobId
  useEffect(() => {
    if (!selectedJobId) return undefined;

    if (detailAbortRef.current) {
      detailAbortRef.current.abort();
    }
    const controller = new AbortController();
    detailAbortRef.current = controller;
    detailReqSeqRef.current += 1;
    const seq = detailReqSeqRef.current;

    getTrafficAnalyticsJob(selectedJobId, {}, controller.signal)
      .then((res) => {
        if (seq !== detailReqSeqRef.current) return;
        setDetail(res.data);
        setDetailError(null);
        setUnavailableJobNotice(null);
      })
      .catch((e) => {
        if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') return;
        if (seq !== detailReqSeqRef.current) return;
        if (e?.response?.status === 404) {
          clearDetectionJob();
          setSavedJobMeta(null);
          setSelectedJobId('');
          setDetail(null);
          setDetailError(null);
          setUnavailableJobNotice(
            `Previously selected detection job (${selectedJobId}) is no longer available on the server.`
          );
          return;
        }
        setDetail(null);
        setDetailError(
          e?.response?.data?.detail ||
          e?.message ||
          'Failed to load traffic analytics for selected job.'
        );
      })
      .finally(() => {
        if (seq === detailReqSeqRef.current && !controller.signal.aborted) {
          setDetailLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [selectedJobId]);

  const triggerJobsRefresh = () => {
    setJobsLoading(true);
    setJobsError(null);
    getTrafficAnalyticsJobs()
      .then((res) => {
        const list = Array.isArray(res.data?.jobs) ? res.data.jobs : [];
        setJobs(list);
      })
      .catch((e) => {
        setJobsError(
          e?.response?.data?.detail || e?.message || 'Failed to refresh detection jobs.'
        );
      })
      .finally(() => {
        setJobsLoading(false);
      });
  };

  const handleSelectJob = (nextJobId) => {
    setUnavailableJobNotice(null);
    setDetailError(null);
    if (!nextJobId) {
      clearDetectionJob();
      setSavedJobMeta(null);
      setSelectedJobId('');
      setDetail(null);
      setDetailLoading(false);
      return;
    }
    const matched = jobs.find((item) => item.job_id === nextJobId);
    setDetailLoading(true);
    setSelectedJobId(nextJobId);
    if (matched) {
      const persisted = saveDetectionJob({
        job_id: matched.job_id,
        status: 'completed',
        progress: 100,
        processed_frames: matched.processed_frames ?? 0,
        total_frames: matched.processed_frames ?? 0,
        unique_vehicles_so_far: matched.total_unique_vehicles ?? 0,
        filename: matched.source_video || '',
        updated_at: matched.updated_at || new Date().toISOString(),
        annotated_video_url: `/detection_output/${matched.job_id}/annotated.mp4`,
        counts_csv_url: `/detection_output/${matched.job_id}/counts.csv`,
        summary_json_url: `/detection_output/${matched.job_id}/summary.json`,
      });
      setSavedJobMeta(persisted);
    }
  };

  const handleClearLocation = () => {
    if (locationAbortRef.current) {
      locationAbortRef.current.abort();
      locationAbortRef.current = null;
    }
    locationReqSeqRef.current += 1;
    clearConfirmedLocation();
    setConfirmedLocation(null);
    setLocationAssessment(null);
    setLocationError(null);
    setLocationLoading(false);
    setLocationIsSaved(false);
    setLocationExplainOpen(false);
  };

  const handleClearVideoResults = () => {
    if (detailAbortRef.current) {
      detailAbortRef.current.abort();
      detailAbortRef.current = null;
    }
    detailReqSeqRef.current += 1;
    clearDetectionJob();
    setSavedJobMeta(null);
    setSelectedJobId('');
    setDetail(null);
    setDetailError(null);
    setDetailLoading(false);
    setUnavailableJobNotice(null);
  };

  // Preserve all 13 vehicle classes in underlying classBreakdown
  const classBreakdown = useMemo(() => {
    const serverRows = detail?.video_metrics?.class_breakdown;
    if (Array.isArray(serverRows) && serverRows.length > 0) {
      return serverRows.map((row) => ({
        vehicleClass: row.vehicle_class,
        count: Number(row.count ?? 0),
      }));
    }
    return CANONICAL_VEHICLE_CLASSES.map((cls) => ({
      vehicleClass: cls,
      count: 0,
    }));
  }, [detail]);

  // Visualize only non-zero classes sorted descending with count & percentage
  const detectedClasses = useMemo(() => {
    const nonZero = classBreakdown
      .filter((item) => Number(item.count) > 0)
      .sort((a, b) => Number(b.count) - Number(a.count));
    const total = nonZero.reduce((sum, item) => sum + Number(item.count), 0);
    return nonZero.map((item) => {
      const pct = total > 0 ? ((Number(item.count) / total) * 100).toFixed(1) : '0.0';
      return {
        ...item,
        pct,
        countLabel: `${item.count} (${pct}%)`,
      };
    });
  }, [classBreakdown]);

  const chartHeight = Math.max(190, detectedClasses.length * 40 + 44);

  const timeSeries = useMemo(() => {
    const raw = detail?.video_metrics?.time_series;
    return Array.isArray(raw) ? raw : [];
  }, [detail]);

  const hasCumulativeSeries = useMemo(
    () =>
      timeSeries.some(
        (pt) =>
          pt.cumulative_unique_vehicles !== null &&
          pt.cumulative_unique_vehicles !== undefined
      ),
    [timeSeries]
  );

  const jobInfo = detail?.job;
  const videoSummary = detail?.video_metrics?.summary;
  const videoMeta = jobInfo?.video_info;

  const liveTraffic = locationAssessment?.live_traffic;
  const estimatedAssessment = locationAssessment?.estimated_assessment;
  const infraContext = locationAssessment?.infrastructure_context;
  const temporalContext = locationAssessment?.temporal_context;

  const selectedJobSummary = useMemo(
    () => jobs.find((item) => item.job_id === selectedJobId) || null,
    [jobs, selectedJobId]
  );

  const getJobDisplayFilename = useCallback(
    (job) =>
      resolveOriginalVideoFilename({
        jobId: job?.job_id,
        sourceVideo: job?.source_video,
        jobOriginalFilename: job?.original_filename,
        savedJobMeta,
        detectionSource,
        knownFilenames,
      }) || 'unknown video',
    [savedJobMeta, detectionSource, knownFilenames]
  );

  const displayVideoFilename = useMemo(
    () =>
      resolveOriginalVideoFilename({
        jobId: selectedJobId,
        sourceVideo:
          jobInfo?.source_video || selectedJobSummary?.source_video || savedJobMeta?.filename || null,
        jobOriginalFilename:
          jobInfo?.original_filename || selectedJobSummary?.original_filename || null,
        savedJobMeta,
        detectionSource,
        knownFilenames,
      }),
    [selectedJobId, jobInfo, selectedJobSummary, savedJobMeta, detectionSource, knownFilenames]
  );

  const videoHeaderMetaItems = useMemo(() => {
    if (!jobInfo) return [];
    return [
      formatResolution(videoMeta?.output_resolution),
      jobInfo.settings?.frame_stride !== null && jobInfo.settings?.frame_stride !== undefined
        ? `Stride ${jobInfo.settings.frame_stride}`
        : null,
      jobInfo.settings?.conf !== null && jobInfo.settings?.conf !== undefined
        ? `Conf ${jobInfo.settings.conf}`
        : null,
      jobInfo.processing_time_s !== null && jobInfo.processing_time_s !== undefined
        ? `${jobInfo.processing_time_s}s processing`
        : null,
    ].filter(Boolean);
  }, [jobInfo, videoMeta]);

  const hasLocationSource = Boolean(confirmedLocation);
  const hasVideoSource = Boolean(selectedJobId);
  const hasAnySource = hasLocationSource || hasVideoSource;

  const locationTimestampIso =
    confirmedLocation?.assessmentSavedAt ||
    locationAssessment?.assessed_at ||
    liveTraffic?.observed_at ||
    confirmedLocation?.confirmedAt ||
    null;

  const videoTimestampIso =
    jobInfo?.updated_at || savedJobMeta?.updatedAt || null;

  const latestOverallTimestamp = useMemo(() => {
    const candidates = [locationTimestampIso, videoTimestampIso]
      .filter(Boolean)
      .map((iso) => ({ iso, ms: new Date(iso).getTime() }))
      .filter((entry) => Number.isFinite(entry.ms))
      .sort((a, b) => b.ms - a.ms);
    if (candidates.length > 0) {
      return formatTimestamp(candidates[0].iso);
    }
    return formatTimestamp(locationTimestampIso || videoTimestampIso);
  }, [locationTimestampIso, videoTimestampIso]);

  const roadClassEntries = useMemo(() => {
    const raw = infraContext?.road_classifications;
    if (!raw || typeof raw !== 'object') return [];
    return Object.entries(raw)
      .filter(([, count]) => Number(count) > 0)
      .sort((a, b) => Number(b[1]) - Number(a[1]))
      .slice(0, 4);
  }, [infraContext]);

  const videoInsights = useMemo(
    () => buildVideoInsights(videoSummary, videoMeta, detectedClasses, timeSeries),
    [videoSummary, videoMeta, detectedClasses, timeSeries]
  );

  return (
    <Box
      sx={{
        flexGrow: 1,
        width: '100%',
        maxWidth: '100%',
        minWidth: 0,
        boxSizing: 'border-box',
        textAlign: 'left',
        p: { xs: 1.5, sm: 2, md: 3 },
        bgcolor: THEME_COLORS.pageBg,
        minHeight: '100%',
      }}
    >
      {/* ===================================================================== */}
      {/* A. PAGE HEADER                                                        */}
      {/* ===================================================================== */}
      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        spacing={1.5}
        sx={{
          width: '100%',
          maxWidth: '100%',
          minWidth: 0,
          mb: 2.5,
          justifyContent: 'space-between',
          alignItems: { xs: 'flex-start', sm: 'flex-start' },
        }}
      >
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography
            variant="h5"
            fontWeight={700}
            color={THEME_COLORS.heading}
            sx={{ fontSize: { xs: '1.35rem', md: '1.5rem' }, lineHeight: 1.25, mb: 0.5 }}
          >
            Traffic Analytics
          </Typography>
          <Typography variant="body2" color={THEME_COLORS.textMuted} sx={{ mb: 1.25 }}>
            Intelligent insights from road traffic observations and AI-powered vehicle detection.
          </Typography>

          {/* Compact Source Availability Indicators */}
          <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap', alignItems: 'center' }}>
            <Chip
              size="small"
              icon={hasLocationSource ? <CheckCircleIcon /> : <LocationOnIcon />}
              color={hasLocationSource ? 'success' : 'default'}
              variant="outlined"
              label={`Road Location: ${hasLocationSource ? 'Connected' : 'Not Selected'}`}
              sx={{ fontWeight: 600, fontSize: '0.72rem' }}
            />
            <Chip
              size="small"
              icon={hasVideoSource ? <CheckCircleIcon /> : <VideocamIcon />}
              color={hasVideoSource ? 'success' : 'default'}
              variant="outlined"
              label={`Vehicle Detection: ${hasVideoSource ? 'Loaded' : 'Not Selected'}`}
              sx={{ fontWeight: 600, fontSize: '0.72rem' }}
            />
          </Stack>
        </Box>

        <Button
          variant="outlined"
          size="small"
          startIcon={<RefreshIcon />}
          onClick={triggerJobsRefresh}
          disabled={jobsLoading}
          sx={{ flexShrink: 0, height: 36, whiteSpace: 'nowrap' }}
        >
          Refresh Saved Jobs
        </Button>
      </Stack>

      {unavailableJobNotice && (
        <Alert
          severity="warning"
          sx={{ mb: 2.5 }}
          onClose={() => setUnavailableJobNotice(null)}
        >
          {unavailableJobNotice}
        </Alert>
      )}

      {/* ===================================================================== */}
      {/* B. TRAFFIC INTELLIGENCE OVERVIEW (Compact KPI Cards)                  */}
      {/* ===================================================================== */}
      <Box sx={{ width: '100%', maxWidth: '100%', minWidth: 0, mb: 2.5 }}>
        <Typography variant="subtitle2" fontWeight={700} color={THEME_COLORS.heading} sx={{ mb: 1.25 }}>
          Traffic Intelligence Overview
        </Typography>
        <Box
          sx={{
            display: 'grid',
            gridTemplateColumns: {
              xs: 'minmax(0, 1fr)',
              sm: 'repeat(2, minmax(0, 1fr))',
              md: 'repeat(3, minmax(0, 1fr))',
            },
            gap: 1.75,
            width: '100%',
            maxWidth: '100%',
            alignItems: 'stretch',
          }}
        >
          <Card variant="outlined" sx={overviewCardSx}>
            <CardContent sx={overviewCardContentSx}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={overviewIconBadgeSx}>
                  <LocationOnIcon sx={{ fontSize: 16 }} />
                </Box>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Confirmed Location
                </Typography>
              </Stack>
              <Typography
                variant="body1"
                fontWeight={700}
                color={hasLocationSource ? THEME_COLORS.heading : 'text.secondary'}
                sx={overviewValueSx}
              >
                {hasLocationSource
                  ? confirmedLocation.name || 'Selected Coordinate'
                  : 'Unavailable'}
              </Typography>
            </CardContent>
          </Card>

          <Card variant="outlined" sx={overviewCardSx}>
            <CardContent sx={overviewCardContentSx}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={overviewIconBadgeSx}>
                  <TrafficIcon sx={{ fontSize: 16 }} />
                </Box>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Road Congestion
                </Typography>
              </Stack>
              <Typography
                variant="body1"
                fontWeight={700}
                color={
                  hasLocationSource && estimatedAssessment?.available
                    ? THEME_COLORS.heading
                    : 'text.secondary'
                }
                sx={overviewValueSx}
              >
                {hasLocationSource &&
                  estimatedAssessment?.available &&
                  estimatedAssessment?.congestion_score !== null &&
                  estimatedAssessment?.congestion_score !== undefined
                  ? `${estimatedAssessment.congestion_score}/100 · ${estimatedAssessment.congestion_level}`
                  : 'Unavailable'}
              </Typography>
            </CardContent>
          </Card>

          <Card variant="outlined" sx={overviewCardSx}>
            <CardContent sx={overviewCardContentSx}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={overviewIconBadgeSx}>
                  <SpeedIcon sx={{ fontSize: 16 }} />
                </Box>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Current Road Speed
                </Typography>
              </Stack>
              <Typography
                variant="body1"
                fontWeight={700}
                color={
                  hasLocationSource && liveTraffic?.available
                    ? THEME_COLORS.heading
                    : 'text.secondary'
                }
                sx={overviewValueSx}
              >
                {hasLocationSource &&
                  liveTraffic?.available &&
                  liveTraffic?.current_speed_kmh !== null &&
                  liveTraffic?.current_speed_kmh !== undefined
                  ? `${liveTraffic.current_speed_kmh} km/h`
                  : 'Unavailable'}
              </Typography>
            </CardContent>
          </Card>

          <Card variant="outlined" sx={overviewCardSx}>
            <CardContent sx={overviewCardContentSx}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={overviewIconBadgeSx}>
                  <LooksOneIcon sx={{ fontSize: 16 }} />
                </Box>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Unique Vehicles
                </Typography>
              </Stack>
              <Typography
                variant="body1"
                fontWeight={700}
                color={
                  hasVideoSource &&
                    videoSummary?.total_unique_vehicles !== null &&
                    videoSummary?.total_unique_vehicles !== undefined
                    ? THEME_COLORS.heading
                    : 'text.secondary'
                }
                sx={overviewValueSx}
              >
                {hasVideoSource &&
                  videoSummary?.total_unique_vehicles !== null &&
                  videoSummary?.total_unique_vehicles !== undefined
                  ? videoSummary.total_unique_vehicles
                  : 'Unavailable'}
              </Typography>
            </CardContent>
          </Card>

          <Card variant="outlined" sx={overviewCardSx}>
            <CardContent sx={overviewCardContentSx}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={overviewIconBadgeSx}>
                  <MovieIcon sx={{ fontSize: 16 }} />
                </Box>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Selected Video
                </Typography>
              </Stack>
              <Typography
                variant="body1"
                fontWeight={700}
                color={hasVideoSource && displayVideoFilename ? THEME_COLORS.heading : 'text.secondary'}
                sx={overviewValueSx}
              >
                {hasVideoSource && displayVideoFilename ? displayVideoFilename : 'Unavailable'}
              </Typography>
            </CardContent>
          </Card>

          <Card variant="outlined" sx={overviewCardSx}>
            <CardContent sx={overviewCardContentSx}>
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={overviewIconBadgeSx}>
                  <AccessTimeIcon sx={{ fontSize: 16 }} />
                </Box>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Last Updated
                </Typography>
              </Stack>
              <Typography
                variant="body1"
                fontWeight={700}
                color={latestOverallTimestamp ? THEME_COLORS.heading : 'text.secondary'}
                sx={overviewValueSx}
              >
                {latestOverallTimestamp || 'Unavailable'}
              </Typography>
            </CardContent>
          </Card>
        </Box>
      </Box>

      {/* Combined Empty State when neither source is present */}
      {!hasAnySource && (
        <Card variant="outlined" sx={{ ...cardSx, mb: 2.5 }}>
          <CardContent sx={{ p: { xs: 2.5, md: 3.5 }, textAlign: 'center' }}>
            <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading} sx={{ mb: 1 }}>
              No Active Analytics Sources
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 560, mx: 'auto', mb: 2 }}>
              Confirm a road location on the Dashboard map or process a video in Vehicle Detection to display independent location congestion and vehicle detection analytics.
            </Typography>
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              spacing={1.5}
              sx={{ justifyContent: 'center', alignItems: 'center' }}
            >
              <Button
                variant="contained"
                startIcon={<MapIcon />}
                onClick={() => navigate('/')}
              >
                Select Location on Dashboard
              </Button>
              <Button
                variant="outlined"
                startIcon={<VideocamIcon />}
                onClick={() => navigate('/vehicle-detection')}
              >
                Run Vehicle Detection
              </Button>
            </Stack>
          </CardContent>
        </Card>
      )}

      {/* ===================================================================== */}
      {/* C. LOCATION-BASED ANALYTICS CARD (Independent Road-Segment Source)    */}
      {/* ===================================================================== */}
      {hasLocationSource ? (
        <Card variant="outlined" sx={{ ...cardSx, mb: 2.5, width: '100%', maxWidth: '100%', minWidth: 0, boxSizing: 'border-box' }}>
          <CardContent sx={{ p: { xs: 2, md: 2.5 }, '&:last-child': { pb: { xs: 2, md: 2.5 } }, width: '100%', maxWidth: '100%', minWidth: 0, boxSizing: 'border-box' }}>
            {/* Card Header & Controls */}
            <Stack
              direction={{ xs: 'column', md: 'row' }}
              spacing={1.25}
              sx={{
                width: '100%',
                maxWidth: '100%',
                minWidth: 0,
                pb: 1.5,
                mb: 1.75,
                borderBottom: `1px solid ${THEME_COLORS.border}`,
                justifyContent: 'space-between',
                alignItems: { xs: 'flex-start', md: 'center' },
              }}
            >
              <Box sx={{ flex: 1, minWidth: 0, maxWidth: '100%' }}>
                <Stack direction="row" spacing={1} useFlexGap sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                  <Typography
                    variant="h6"
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{ fontSize: '1.05rem', lineHeight: 1.3 }}
                  >
                    Location-Based Analytics
                  </Typography>
                  {locationAssessment && !locationLoading && (
                    <Chip
                      size="small"
                      variant="outlined"
                      color={locationIsSaved ? 'default' : 'success'}
                      label={locationIsSaved ? 'Saved Snapshot' : 'Live'}
                      sx={{ height: 22, fontSize: '0.7rem', fontWeight: 600 }}
                    />
                  )}
                </Stack>
                <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center', mt: 0.35 }}>
                  <AccessTimeIcon sx={{ fontSize: 13, color: THEME_COLORS.textMuted, flexShrink: 0 }} />
                  <Typography variant="caption" sx={{ color: THEME_COLORS.textMuted }}>
                    {formatTimestamp(locationTimestampIso) || 'Unavailable'}
                  </Typography>
                </Stack>
              </Box>

              <Stack
                direction="row"
                spacing={1}
                useFlexGap
                sx={{ flexWrap: 'wrap', alignItems: 'center', maxWidth: '100%', minWidth: 0 }}
              >
                {estimatedAssessment?.available && estimatedAssessment?.congestion_level ? (
                  <Chip
                    size="small"
                    label={`${estimatedAssessment.congestion_level} · ${estimatedAssessment.congestion_score} / 100`}
                    color={LEVEL_COLOR[estimatedAssessment.congestion_level] || 'default'}
                    sx={{ fontWeight: 700, height: 26 }}
                  />
                ) : (
                  <Chip size="small" label="INSUFFICIENT DATA" color="warning" variant="outlined" />
                )}
                <Button
                  size="small"
                  variant="outlined"
                  startIcon={<RefreshIcon />}
                  onClick={() => fetchLiveLocationAssessment(confirmedLocation)}
                  disabled={locationLoading}
                  sx={{ height: 34, whiteSpace: 'nowrap' }}
                >
                  Refresh Live Traffic
                </Button>
                <Button
                  size="small"
                  variant="outlined"
                  color="error"
                  startIcon={<ClearIcon />}
                  onClick={handleClearLocation}
                  disabled={locationLoading}
                  sx={{ height: 34, whiteSpace: 'nowrap' }}
                >
                  Clear Location
                </Button>
              </Stack>
            </Stack>

            {/* Confirmed Location Details */}
            <Paper
              variant="outlined"
              sx={{
                p: 1.75,
                mb: 1.75,
                borderRadius: 1.75,
                backgroundColor: THEME_COLORS.pageBg,
                borderColor: THEME_COLORS.border,
              }}
            >
              <Box
                sx={{
                  display: 'grid',
                  gridTemplateColumns: {
                    xs: 'minmax(0, 1fr)',
                    md: 'minmax(0, 1fr) minmax(0, 1.6fr) minmax(0, 1fr)',
                  },
                  gap: 1.5,
                  width: '100%',
                  maxWidth: '100%',
                  alignItems: 'start',
                }}
              >
                <Box sx={{ minWidth: 0 }}>
                  <Typography variant="caption" color={THEME_COLORS.textMuted} sx={{ fontWeight: 600, display: 'block', mb: 0.25 }}>
                    Confirmed Location
                  </Typography>
                  <Typography variant="body2" fontWeight={700} color={THEME_COLORS.heading} sx={{ overflowWrap: 'break-word' }}>
                    {confirmedLocation.name || 'Selected Coordinate'}
                  </Typography>
                </Box>
                <Box sx={{ minWidth: 0 }}>
                  <Typography variant="caption" color={THEME_COLORS.textMuted} sx={{ fontWeight: 600, display: 'block', mb: 0.25 }}>
                    Address
                  </Typography>
                  <Typography variant="body2" color={THEME_COLORS.textBody} sx={{ overflowWrap: 'break-word', lineHeight: 1.45 }}>
                    {confirmedLocation.fullAddress || confirmedLocation.address || 'Unavailable'}
                  </Typography>
                </Box>
                <Box sx={{ minWidth: 0 }}>
                  <Typography variant="caption" color={THEME_COLORS.textMuted} sx={{ fontWeight: 600, display: 'block', mb: 0.25 }}>
                    Coordinates (Lat, Lng)
                  </Typography>
                  <Typography
                    variant="body2"
                    fontWeight={700}
                    sx={{ fontFamily: 'monospace', color: THEME_COLORS.heading, overflowWrap: 'break-word' }}
                  >
                    {confirmedLocation.latitude.toFixed(6)}, {confirmedLocation.longitude.toFixed(6)}
                  </Typography>
                </Box>
              </Box>
            </Paper>

            {locationLoading && <LinearProgress sx={{ mb: 1.75, borderRadius: 1 }} />}

            {locationError && (
              <Alert severity="error" sx={{ mb: 1.75 }}>
                {locationError}
              </Alert>
            )}

            {/* Location Road Metrics & Score Progress */}
            <Box
              sx={{
                display: 'grid',
                gridTemplateColumns: {
                  xs: 'minmax(0, 1fr)',
                  sm: 'repeat(2, minmax(0, 1fr))',
                  md: 'repeat(4, minmax(0, 1fr))',
                },
                gap: 1.5,
                mb: 1.25,
                width: '100%',
                maxWidth: '100%',
                alignItems: 'stretch',
              }}
            >
              <Paper variant="outlined" sx={locationMetricCardSx}>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Current Speed
                </Typography>
                <Typography
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ fontSize: { xs: '1.15rem', md: '1.25rem' }, lineHeight: 1.25, fontVariantNumeric: 'tabular-nums' }}
                >
                  {liveTraffic?.available
                    ? formatMetricOrUnavailable(liveTraffic.current_speed_kmh, ' km/h')
                    : 'Unavailable'}
                </Typography>
              </Paper>

              <Paper variant="outlined" sx={locationMetricCardSx}>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Free-Flow Speed
                </Typography>
                <Typography
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ fontSize: { xs: '1.15rem', md: '1.25rem' }, lineHeight: 1.25, fontVariantNumeric: 'tabular-nums' }}
                >
                  {liveTraffic?.available
                    ? formatMetricOrUnavailable(liveTraffic.free_flow_speed_kmh, ' km/h')
                    : 'Unavailable'}
                </Typography>
              </Paper>

              <Paper variant="outlined" sx={locationMetricCardSx}>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Speed Ratio
                </Typography>
                <Typography
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ fontSize: { xs: '1.15rem', md: '1.25rem' }, lineHeight: 1.25, fontVariantNumeric: 'tabular-nums' }}
                >
                  {liveTraffic?.available &&
                    liveTraffic.speed_ratio !== null &&
                    liveTraffic.speed_ratio !== undefined
                    ? `${Number(liveTraffic.speed_ratio).toFixed(2)} (${(Number(liveTraffic.speed_ratio) * 100).toFixed(0)}%)`
                    : 'Unavailable'}
                </Typography>
              </Paper>

              <Paper variant="outlined" sx={locationMetricCardSx}>
                <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                  Congestion Score
                </Typography>
                <Box>
                  <Typography
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{ fontSize: { xs: '1.15rem', md: '1.25rem' }, lineHeight: 1.25, fontVariantNumeric: 'tabular-nums', mb: 0.6 }}
                  >
                    {estimatedAssessment?.available &&
                      estimatedAssessment.congestion_score !== null &&
                      estimatedAssessment.congestion_score !== undefined
                      ? `${estimatedAssessment.congestion_score} / 100`
                      : 'Unavailable'}
                  </Typography>
                  {estimatedAssessment?.available &&
                    estimatedAssessment.congestion_score !== null &&
                    estimatedAssessment.congestion_score !== undefined && (
                      <LinearProgress
                        variant="determinate"
                        value={Math.min(100, Math.max(0, Number(estimatedAssessment.congestion_score)))}
                        sx={{
                          height: 5,
                          borderRadius: 3,
                          backgroundColor: THEME_COLORS.border,
                          '& .MuiLinearProgress-bar': {
                            borderRadius: 3,
                            backgroundColor:
                              CONGESTION_BAR_COLOR[estimatedAssessment.congestion_level] ||
                              THEME_COLORS.primary,
                          },
                        }}
                      />
                    )}
                </Box>
              </Paper>
            </Box>

            {/* Collapsible Location & Road Breakdown + Explanation */}
            {(estimatedAssessment || infraContext?.available || temporalContext?.period) && (
              <>
                <Box sx={{ display: 'flex', justifyContent: 'flex-end' }}>
                  <Button
                    size="small"
                    variant="text"
                    endIcon={
                      locationExplainOpen ? (
                        <ExpandLessIcon sx={{ fontSize: 16 }} />
                      ) : (
                        <ExpandMoreIcon sx={{ fontSize: 16 }} />
                      )
                    }
                    onClick={() => setLocationExplainOpen((prev) => !prev)}
                    sx={{ px: 0.75, fontSize: '0.8rem', color: THEME_COLORS.primary }}
                  >
                    Explain This Result
                  </Button>
                </Box>
                <Collapse in={locationExplainOpen}>
                  <Paper
                    variant="outlined"
                    sx={{
                      p: 1.5,
                      mt: 0.75,
                      borderRadius: 1.5,
                      borderColor: THEME_COLORS.border,
                      backgroundColor: THEME_COLORS.pageBg,
                    }}
                  >
                    {estimatedAssessment && (
                      <Typography variant="body2" color={THEME_COLORS.textBody} sx={{ fontSize: '0.84rem' }}>
                        {buildLocationExplanation(estimatedAssessment, liveTraffic)}
                      </Typography>
                    )}
                    {(infraContext?.available || temporalContext?.period) && (
                      <Stack
                        direction="row"
                        spacing={0.75}
                        useFlexGap
                        sx={{ flexWrap: 'wrap', alignItems: 'center', mt: estimatedAssessment ? 1 : 0 }}
                      >
                        {infraContext?.available && (
                          <Chip
                            size="small"
                            variant="outlined"
                            label={`Nearby Roads: ${infraContext.vehicular_road_count ?? 0}${infraContext.dominant_highway ? ` (${infraContext.dominant_highway})` : ''
                              }`}
                          />
                        )}
                        {roadClassEntries.map(([roadType, roadCount]) => (
                          <Chip
                            key={roadType}
                            size="small"
                            variant="outlined"
                            label={`${roadType}: ${roadCount}`}
                            sx={{ fontSize: '0.72rem' }}
                          />
                        ))}
                        {temporalContext?.period && (
                          <Chip
                            size="small"
                            variant="outlined"
                            label={`Time Window: ${temporalContext.period}`}
                          />
                        )}
                      </Stack>
                    )}
                  </Paper>
                </Collapse>
              </>
            )}
          </CardContent>
        </Card>
      ) : hasVideoSource ? (
        <Alert
          severity="info"
          sx={{ mb: 2.5 }}
          action={
            <Button size="small" color="inherit" onClick={() => navigate('/')}>
              Go to Dashboard
            </Button>
          }
        >
          No confirmed Dashboard location is active. Confirm a location on the Dashboard map to display road-segment analytics independently of video detection.
        </Alert>
      ) : null}

      {/* ===================================================================== */}
      {/* D & E. VIDEO-BASED ANALYTICS CARD (Independent Detection Source)      */}
      {/* ===================================================================== */}
      <Card variant="outlined" sx={{ ...cardSx, width: '100%', maxWidth: '100%', minWidth: 0, boxSizing: 'border-box' }}>
        <CardContent sx={{ p: { xs: 2, md: 2.5 }, '&:last-child': { pb: { xs: 2, md: 2.5 } }, width: '100%', maxWidth: '100%', minWidth: 0, boxSizing: 'border-box' }}>
          {/* 1. Clean Vertical Header */}
          <Box
            sx={{
              width: '100%',
              maxWidth: '100%',
              minWidth: 0,
              pb: 1.5,
              mb: 1.75,
              borderBottom: `1px solid ${THEME_COLORS.border}`,
            }}
          >
            {/* Top Row: Heading (left) + Single Completed Badge (right) */}
            <Stack
              direction="row"
              spacing={1.5}
              useFlexGap
              sx={{
                width: '100%',
                maxWidth: '100%',
                minWidth: 0,
                flexWrap: 'wrap',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
            >
              <Typography
                variant="h6"
                fontWeight={700}
                color={THEME_COLORS.heading}
                sx={{ fontSize: '1.05rem', lineHeight: 1.3, minWidth: 0, flex: '1 1 auto' }}
              >
                Video-Based Analytics
              </Typography>
              {hasVideoSource && detail && !detailLoading && (
                <Chip
                  size="small"
                  color="success"
                  label="Completed"
                  sx={{ height: 22, fontSize: '0.7rem', fontWeight: 700, flexShrink: 0 }}
                />
              )}
            </Stack>

            {/* Second & Third Rows: Filename, Job ID, Metadata tokens */}
            {hasVideoSource && (
              <Box sx={{ width: '100%', maxWidth: '100%', minWidth: 0, mt: 1 }}>
                <Typography
                  variant="subtitle1"
                  title={displayVideoFilename || 'Unavailable'}
                  sx={{
                    width: '100%',
                    maxWidth: '100%',
                    minWidth: 0,
                    fontWeight: 700,
                    fontSize: '1rem',
                    lineHeight: 1.35,
                    color: THEME_COLORS.heading,
                    whiteSpace: 'normal',
                    wordBreak: 'normal',
                    overflowWrap: 'anywhere',
                  }}
                >
                  {displayVideoFilename || 'Unavailable'}
                </Typography>

                <Typography
                  variant="caption"
                  sx={{
                    display: 'block',
                    width: '100%',
                    maxWidth: '100%',
                    minWidth: 0,
                    fontFamily: 'monospace',
                    fontSize: '0.76rem',
                    color: THEME_COLORS.textMuted,
                    mt: 0.25,
                    lineHeight: 1.4,
                    whiteSpace: 'normal',
                    wordBreak: 'normal',
                    overflowWrap: 'anywhere',
                  }}
                >
                  Job ID: {selectedJobId}
                </Typography>

                {videoHeaderMetaItems.length > 0 && (
                  <Box
                    sx={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      alignItems: 'center',
                      columnGap: 1,
                      rowGap: 0.25,
                      width: '100%',
                      maxWidth: '100%',
                      minWidth: 0,
                      mt: 0.5,
                    }}
                  >
                    {videoHeaderMetaItems.map((item, idx) => (
                      <React.Fragment key={item}>
                        {idx > 0 && (
                          <Typography
                            component="span"
                            variant="caption"
                            aria-hidden="true"
                            sx={{ color: THEME_COLORS.border, userSelect: 'none' }}
                          >
                            |
                          </Typography>
                        )}
                        <Typography
                          component="span"
                          variant="caption"
                          sx={{
                            color: THEME_COLORS.textMuted,
                            maxWidth: '100%',
                            whiteSpace: 'normal',
                            overflowWrap: 'break-word',
                            lineHeight: 1.4,
                          }}
                        >
                          {item}
                        </Typography>
                      </React.Fragment>
                    ))}
                  </Box>
                )}
              </Box>
            )}
          </Box>

          {/* 2. Separate Compact Control Row: Saved Detection Job Selector + Clear Results */}
          {(jobs.length > 0 || hasVideoSource) && (
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              spacing={1.25}
              sx={{
                width: '100%',
                maxWidth: '100%',
                minWidth: 0,
                mb: 2,
                alignItems: { xs: 'stretch', sm: 'center' },
              }}
            >
              {jobs.length > 0 && (
                <FormControl
                  size="small"
                  sx={{
                    flex: { sm: '1 1 0%' },
                    width: { xs: '100%', sm: 'auto' },
                    maxWidth: '100%',
                    minWidth: 0,
                  }}
                >
                  <InputLabel id="analytics-job-select-label">Saved Detection Job</InputLabel>
                  <Select
                    labelId="analytics-job-select-label"
                    value={selectedJobId}
                    label="Saved Detection Job"
                    onChange={(e) => handleSelectJob(e.target.value)}
                    MenuProps={{
                      PaperProps: {
                        sx: {
                          maxWidth: 'calc(100vw - 32px)',
                        },
                      },
                    }}
                    sx={{
                      width: '100%',
                      maxWidth: '100%',
                      minWidth: 0,
                      '& .MuiSelect-select': {
                        display: 'block',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                        minWidth: 0,
                      },
                    }}
                  >
                    <MenuItem value="">
                      <em>None selected</em>
                    </MenuItem>
                    {jobs.map((job) => (
                      <MenuItem
                        key={job.job_id}
                        value={job.job_id}
                        sx={{ whiteSpace: 'normal', wordBreak: 'break-word' }}
                      >
                        {getJobDisplayFilename(job)} · {formatShortJobId(job.job_id)}
                        {job.total_unique_vehicles !== null && job.total_unique_vehicles !== undefined
                          ? ` (${job.total_unique_vehicles} vehicles)`
                          : ''}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              )}

              {hasVideoSource && (
                <Button
                  size="small"
                  variant="outlined"
                  color="error"
                  startIcon={<ClearIcon />}
                  onClick={handleClearVideoResults}
                  disabled={detailLoading}
                  sx={{
                    height: 40,
                    px: 2,
                    flexShrink: 0,
                    whiteSpace: 'nowrap',
                    width: { xs: '100%', sm: 'auto' },
                    ml: { sm: jobs.length === 0 ? 'auto' : 0 },
                  }}
                >
                  Clear Results
                </Button>
              )}
            </Stack>
          )}

          {jobsLoading && (
            <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', py: 1, mb: 1.5 }}>
              <CircularProgress size={18} />
              <Typography variant="body2" color="text.secondary">
                Loading saved YOLO detection jobs...
              </Typography>
            </Stack>
          )}

          {jobsError && (
            <Alert severity="warning" sx={{ mb: 1.75 }}>
              {jobsError}
            </Alert>
          )}

          {detailLoading && <LinearProgress sx={{ mb: 1.75, borderRadius: 1 }} />}

          {detailError && (
            <Alert severity="error" sx={{ mb: 1.75 }}>
              {detailError}
            </Alert>
          )}

          {!hasVideoSource && !detailLoading && (
            <Alert
              severity="info"
              action={
                <Button size="small" color="inherit" onClick={() => navigate('/vehicle-detection')}>
                  Go to Vehicle Detection
                </Button>
              }
            >
              {jobs.length > 0
                ? 'No active video detection job selected. Select a saved job above or process a video in Vehicle Detection.'
                : 'No completed video detection results available yet. Process a video in Vehicle Detection first.'}
            </Alert>
          )}

          {hasVideoSource && detail && !detailError && (
            <>
              {/* 3. Four Compact Consistent Video Summary KPI Cards */}
              <Box
                sx={{
                  display: 'grid',
                  gridTemplateColumns: {
                    xs: 'minmax(0, 1fr)',
                    sm: 'repeat(2, minmax(0, 1fr))',
                    lg: 'repeat(4, minmax(0, 1fr))',
                  },
                  gap: 1.5,
                  mb: 2.25,
                  width: '100%',
                  maxWidth: '100%',
                  alignItems: 'stretch',
                }}
              >
                <Paper variant="outlined" sx={videoKpiCardSx}>
                  <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', minWidth: 0 }}>
                    <LooksOneIcon sx={{ color: THEME_COLORS.accent, fontSize: 16, flexShrink: 0 }} />
                    <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                      Unique Vehicles
                    </Typography>
                  </Stack>
                  <Typography
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{
                      fontSize: { xs: '1.25rem', sm: '1.3rem', md: '1.35rem' },
                      lineHeight: 1.2,
                      whiteSpace: 'nowrap',
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {videoSummary?.total_unique_vehicles ?? 'Unavailable'}
                  </Typography>
                  <Box sx={{ minHeight: 18 }} />
                </Paper>

                <Paper variant="outlined" sx={videoKpiCardSx}>
                  <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', minWidth: 0 }}>
                    <TimelineIcon sx={{ color: THEME_COLORS.accent, fontSize: 16, flexShrink: 0 }} />
                    <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                      Peak Vehicles / Frame
                    </Typography>
                  </Stack>
                  <Typography
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{
                      fontSize: { xs: '1.25rem', sm: '1.3rem', md: '1.35rem' },
                      lineHeight: 1.2,
                      whiteSpace: 'nowrap',
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {videoSummary?.peak_vehicles_per_frame ?? 'Unavailable'}
                  </Typography>
                  <Typography variant="caption" color={THEME_COLORS.textMuted} sx={{ minHeight: 18, lineHeight: '18px' }}>
                    {videoSummary?.peak_frame_index !== null && videoSummary?.peak_frame_index !== undefined
                      ? `Frame #${videoSummary.peak_frame_index}`
                      : ''}
                  </Typography>
                </Paper>

                <Paper variant="outlined" sx={videoKpiCardSx}>
                  <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', minWidth: 0 }}>
                    <DirectionsCarIcon sx={{ color: THEME_COLORS.success, fontSize: 16, flexShrink: 0 }} />
                    <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                      Average Vehicles / Frame
                    </Typography>
                  </Stack>
                  <Typography
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{
                      fontSize: { xs: '1.25rem', sm: '1.3rem', md: '1.35rem' },
                      lineHeight: 1.2,
                      whiteSpace: 'nowrap',
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {videoSummary?.avg_vehicles_per_frame ?? 'Unavailable'}
                  </Typography>
                  <Box sx={{ minHeight: 18 }} />
                </Paper>

                <Paper variant="outlined" sx={videoKpiCardSx}>
                  <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center', minWidth: 0 }}>
                    <MovieIcon sx={{ color: THEME_COLORS.accent, fontSize: 16, flexShrink: 0 }} />
                    <Typography variant="caption" fontWeight={600} color={THEME_COLORS.textMuted} sx={overviewLabelSx}>
                      Processed Frames
                    </Typography>
                  </Stack>
                  <Typography
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{
                      fontSize: { xs: '1.25rem', sm: '1.3rem', md: '1.35rem' },
                      lineHeight: 1.2,
                      whiteSpace: 'nowrap',
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {videoMeta?.processed_frames ?? 'N/A'} / {videoMeta?.total_frames ?? 'N/A'}
                  </Typography>
                  <Typography variant="caption" color={THEME_COLORS.textMuted} sx={{ minHeight: 18, lineHeight: '18px' }}>
                    {videoMeta?.duration_s !== null && videoMeta?.duration_s !== undefined
                      ? `${videoMeta.duration_s}s @ ${videoMeta.fps ?? 'N/A'} FPS`
                      : ''}
                  </Typography>
                </Paper>
              </Box>

              {/* E. Detected Vehicle Classes (Horizontal Bars, Descending, Count & %) */}
              <Paper
                variant="outlined"
                sx={{
                  p: { xs: 1.75, md: 2 },
                  mb: 2,
                  borderRadius: 2,
                  borderColor: THEME_COLORS.border,
                  backgroundColor: THEME_COLORS.cardBg,
                  width: '100%',
                  maxWidth: '100%',
                  minWidth: 0,
                  boxSizing: 'border-box',
                }}
              >
                <Box sx={{ mb: 1.25 }}>
                  <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                    Detected Vehicle Classes
                  </Typography>
                  <Typography variant="caption" color={THEME_COLORS.textMuted}>
                    Unique tracked vehicle counts and class share across observed categories
                  </Typography>
                </Box>
                {detectedClasses.length === 0 ? (
                  <Typography
                    variant="body2"
                    color="text.secondary"
                    sx={{ py: 2.5, textAlign: 'center' }}
                  >
                    No vehicles detected yet.
                  </Typography>
                ) : (
                  <ResponsiveContainer width="100%" height={chartHeight}>
                    <BarChart
                      layout="vertical"
                      data={detectedClasses}
                      margin={{ top: 6, right: 98, left: 6, bottom: 6 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke={THEME_COLORS.border} />
                      <XAxis
                        type="number"
                        allowDecimals={false}
                        tick={{ fontSize: 12, fill: THEME_COLORS.textMuted }}
                        axisLine={{ stroke: THEME_COLORS.border }}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="vehicleClass"
                        width={124}
                        interval={0}
                        tick={{ fontSize: 12, fontWeight: 500, fill: THEME_COLORS.heading }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip
                        cursor={{ fill: THEME_COLORS.subtleHoverBg }}
                        contentStyle={chartTooltipStyle}
                        formatter={(value, _name, item) => [
                          `${value} (${item?.payload?.pct ?? '0.0'}%)`,
                          'Unique Vehicles',
                        ]}
                      />
                      <Bar
                        dataKey="count"
                        name="Unique Vehicles"
                        fill={THEME_COLORS.primary}
                        radius={[0, 6, 6, 0]}
                        barSize={24}
                      >
                        <LabelList
                          dataKey="countLabel"
                          position="right"
                          offset={8}
                          style={{ fill: THEME_COLORS.heading, fontSize: 12, fontWeight: 700 }}
                        />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </Paper>

              {/* Separate Time-Series Charts: Traffic Volume Over Time + Cumulative Unique Vehicles */}
              <Box
                sx={{
                  display: 'grid',
                  gridTemplateColumns: {
                    xs: 'minmax(0, 1fr)',
                    lg: 'repeat(2, minmax(0, 1fr))',
                  },
                  gap: 2,
                  mb: 2,
                  width: '100%',
                  maxWidth: '100%',
                  alignItems: 'stretch',
                }}
              >
                <Paper
                  variant="outlined"
                  sx={{
                    p: { xs: 1.75, md: 2 },
                    borderRadius: 2,
                    borderColor: THEME_COLORS.border,
                    backgroundColor: THEME_COLORS.cardBg,
                    minWidth: 0,
                    height: 'auto',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                  }}
                >
                  <Box sx={{ mb: 1 }}>
                    <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                      Traffic Volume Over Time
                    </Typography>
                    <Typography variant="caption" color={THEME_COLORS.textMuted}>
                      Per-frame vehicle detections over video timeline
                    </Typography>
                  </Box>
                  {timeSeries.length === 0 ? (
                    <Alert severity="warning">
                      Insufficient data: frame-by-frame vehicle counts are unavailable.
                    </Alert>
                  ) : (
                    <ResponsiveContainer width="100%" height={250}>
                      <LineChart
                        data={timeSeries}
                        margin={{ top: 4, right: 16, left: 0, bottom: 20 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke={THEME_COLORS.border} />
                        <XAxis
                          dataKey="timestamp_s"
                          tick={{ fontSize: 11, fill: THEME_COLORS.textMuted }}
                          tickFormatter={(val) => `${val}s`}
                          label={{
                            value: 'Video Time (s)',
                            position: 'insideBottom',
                            offset: -12,
                            fontSize: 12,
                            fill: THEME_COLORS.textMuted,
                          }}
                        />
                        <YAxis
                          width={38}
                          allowDecimals={false}
                          tick={{ fontSize: 11, fill: THEME_COLORS.textMuted }}
                        />
                        <Tooltip
                          contentStyle={chartTooltipStyle}
                          formatter={(val) => [val, 'Vehicles in Frame']}
                          labelFormatter={(label) => `Time: ${label}s`}
                        />
                        <Legend
                          verticalAlign="top"
                          height={28}
                          iconType="plainline"
                          wrapperStyle={{ fontSize: 12 }}
                        />
                        <Line
                          type="monotone"
                          dataKey="frame_vehicle_count"
                          name="Vehicles in Frame"
                          stroke={THEME_COLORS.primary}
                          strokeWidth={2}
                          dot={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  )}
                </Paper>

                <Paper
                  variant="outlined"
                  sx={{
                    p: { xs: 1.75, md: 2 },
                    borderRadius: 2,
                    borderColor: THEME_COLORS.border,
                    backgroundColor: THEME_COLORS.cardBg,
                    minWidth: 0,
                    height: 'auto',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                  }}
                >
                  <Box sx={{ mb: 1 }}>
                    <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                      Cumulative Unique Vehicles
                    </Typography>
                    <Typography variant="caption" color={THEME_COLORS.textMuted}>
                      Running count of distinct tracked vehicles over time
                    </Typography>
                  </Box>
                  {timeSeries.length === 0 || !hasCumulativeSeries ? (
                    <Alert severity="warning">
                      Insufficient data: cumulative unique vehicle timeline is unavailable.
                    </Alert>
                  ) : (
                    <ResponsiveContainer width="100%" height={250}>
                      <LineChart
                        data={timeSeries}
                        margin={{ top: 4, right: 16, left: 0, bottom: 20 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke={THEME_COLORS.border} />
                        <XAxis
                          dataKey="timestamp_s"
                          tick={{ fontSize: 11, fill: THEME_COLORS.textMuted }}
                          tickFormatter={(val) => `${val}s`}
                          label={{
                            value: 'Video Time (s)',
                            position: 'insideBottom',
                            offset: -12,
                            fontSize: 12,
                            fill: THEME_COLORS.textMuted,
                          }}
                        />
                        <YAxis
                          width={38}
                          allowDecimals={false}
                          tick={{ fontSize: 11, fill: THEME_COLORS.textMuted }}
                        />
                        <Tooltip
                          contentStyle={chartTooltipStyle}
                          formatter={(val) => [val, 'Cumulative Unique Vehicles']}
                          labelFormatter={(label) => `Time: ${label}s`}
                        />
                        <Legend
                          verticalAlign="top"
                          height={28}
                          iconType="plainline"
                          wrapperStyle={{ fontSize: 12 }}
                        />
                        <Line
                          type="monotone"
                          dataKey="cumulative_unique_vehicles"
                          name="Cumulative Unique Vehicles"
                          stroke={THEME_COLORS.success}
                          strokeWidth={2}
                          dot={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  )}
                </Paper>
              </Box>

              {/* 4. Compact Left-Aligned Traffic Insights Card */}
              {videoInsights.length > 0 && (
                <Paper
                  variant="outlined"
                  sx={{
                    p: { xs: 1.75, sm: 2 },
                    borderRadius: 1.75,
                    borderColor: THEME_COLORS.border,
                    backgroundColor: THEME_COLORS.pageBg,
                    textAlign: 'left',
                    minWidth: 0,
                    overflow: 'visible',
                  }}
                >
                  <Typography
                    variant="subtitle2"
                    fontWeight={700}
                    color={THEME_COLORS.heading}
                    sx={{ mb: 1, textAlign: 'left' }}
                  >
                    Traffic Insights
                  </Typography>
                  <Box
                    component="ul"
                    sx={{
                      m: 0,
                      pl: 2.5,
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 0.75,
                      textAlign: 'left',
                      listStylePosition: 'outside',
                    }}
                  >
                    {videoInsights.map((insight, idx) => (
                      <Box
                        component="li"
                        key={idx}
                        sx={{
                          fontSize: '0.875rem',
                          lineHeight: 1.55,
                          color: THEME_COLORS.textBody,
                          textAlign: 'left',
                          overflowWrap: 'break-word',
                          wordBreak: 'normal',
                          '&::marker': {
                            color: THEME_COLORS.primary,
                          },
                        }}
                      >
                        {insight}
                      </Box>
                    ))}
                  </Box>
                </Paper>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </Box>
  );
}
