import * as React from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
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
  InputAdornment,
  LinearProgress,
  MenuItem,
  Paper,
  Select,
  Slider,
  Stack,
  TextField,
  Tooltip as MuiTooltip,
  Typography,
} from '@mui/material';
import DirectionsCarIcon from '@mui/icons-material/DirectionsCar';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import CheckIcon from '@mui/icons-material/Check';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import ClearIcon from '@mui/icons-material/Clear';
import DownloadIcon from '@mui/icons-material/Download';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import InsertDriveFileIcon from '@mui/icons-material/InsertDriveFile';
import LocationOnIcon from '@mui/icons-material/LocationOn';
import NightsStayIcon from '@mui/icons-material/NightsStay';
import TuneIcon from '@mui/icons-material/Tune';
import VideocamIcon from '@mui/icons-material/Videocam';
import WaterDropIcon from '@mui/icons-material/WaterDrop';
import WbSunnyIcon from '@mui/icons-material/WbSunny';
import {
  BarChart,
  Bar,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  API_BASE_URL,
  getSampleVideos,
  getVehicleDetectionCongestion,
  getVehicleDetectionStatus,
  runVehicleDetection,
  uploadVideo,
} from '../api';
import {
  clearDetectionJob,
  loadConfirmedLocation,
  loadDetectionJob,
  loadDetectionSource,
  PERSISTENCE_EVENT,
  saveDetectionJob,
  saveDetectionSource,
  STORAGE_KEYS,
} from '../persistence';
import {
  restoreDetectionJobStatus,
  startDetectionStatusPolling,
} from '../detectionPolling';
import { THEME_COLORS } from '../theme';

const VEHICLE_CLASSES = [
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

const STATUS_BADGE_SX = {
  queued: { backgroundColor: '#e2e8f0', color: '#334155' },
  processing: { backgroundColor: THEME_COLORS.primary, color: '#ffffff' },
  completed: { backgroundColor: THEME_COLORS.success, color: '#ffffff' },
  failed: { backgroundColor: THEME_COLORS.error, color: '#ffffff' },
};

const FRAME_STRIDE_OPTIONS = [
  {
    value: 1,
    label: 'Every frame — Highest detail',
    recommended: false,
  },
  {
    value: 2,
    label: 'Every 2nd frame — Balanced performance',
    recommended: true,
  },
  {
    value: 3,
    label: 'Every 3rd frame — Faster processing',
    recommended: false,
  },
];

function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getSampleConditionIcon(name) {
  const normalized = String(name || '').trim().toLowerCase();
  if (normalized === 'day') return <WbSunnyIcon sx={{ fontSize: 18 }} />;
  if (normalized === 'night') return <NightsStayIcon sx={{ fontSize: 18 }} />;
  if (normalized === 'rain') return <WaterDropIcon sx={{ fontSize: 18 }} />;
  return <DirectionsCarIcon sx={{ fontSize: 18 }} />;
}

const LEVEL_COLOR = {
  LOW: 'success',
  MODERATE: 'warning',
  HIGH: 'error',
  SEVERE: 'error',
};

function buildConciseAssessmentSummary(assessment) {
  if (!assessment) return '';
  if (assessment.status === 'available') {
    const level = assessment.congestion_level
      ? String(assessment.congestion_level).toLowerCase()
      : 'measured';
    const score =
      assessment.congestion_score !== null && assessment.congestion_score !== undefined
        ? ` (score ${assessment.congestion_score}/100)`
        : '';
    return `Live road traffic indicates ${level} congestion${score} for the selected road location.`;
  }
  const rawReason = String(assessment.reason || '')
    .replace(/\btomtom\b/gi, 'live road')
    .replace(/\s+/g, ' ')
    .trim();
  if (!rawReason || (/coordinate|location/i.test(rawReason) && /select|provide|missing|none|no /i.test(rawReason))) {
    return 'Select or enter road coordinates to assess live road congestion.';
  }
  if (/confidence|speed ratio|insufficient|unavailable/i.test(rawReason)) {
    return 'Live road traffic conditions are currently unavailable for the selected location.';
  }
  return rawReason;
}

function parseCoordinatePair(latText, lngText) {
  const latStr = String(latText ?? '').trim();
  const lngStr = String(lngText ?? '').trim();
  if (!latStr && !lngStr) {
    return { coords: null, error: null };
  }
  if (!latStr || !lngStr) {
    return {
      coords: null,
      error: 'Enter both latitude and longitude, or leave both empty.',
    };
  }
  const lat = Number(latStr);
  const lng = Number(lngStr);
  if (!Number.isFinite(lat) || lat < -90 || lat > 90) {
    return {
      coords: null,
      error: 'Latitude must be a valid number between -90 and 90.',
    };
  }
  if (!Number.isFinite(lng) || lng < -180 || lng > 180) {
    return {
      coords: null,
      error: 'Longitude must be a valid number between -180 and 180.',
    };
  }
  return { coords: { latitude: lat, longitude: lng }, error: null };
}

export default function VehicleDetection() {
  const initialSavedLocation = useMemo(() => loadConfirmedLocation(), []);
  const initialSavedSource = useMemo(() => loadDetectionSource(), []);
  const initialSavedJob = useMemo(() => loadDetectionJob(), []);

  // Sample video state
  const [sampleVideos, setSampleVideos] = useState([]);
  const [sampleLoading, setSampleLoading] = useState(true);
  const [sampleError, setSampleError] = useState(null);
  const [selectedVideo, setSelectedVideo] = useState(null);

  // Upload video state
  const [uploadFile, setUploadFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [uploadSuccess, setUploadSuccess] = useState(() => initialSavedSource?.uploadSuccess || null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadedPreviewUrl, setUploadedPreviewUrl] = useState(null);
  const uploadedPreviewUrlRef = useRef(null);
  const runSubmittingRef = useRef(false);

  // Active target for detection: 'sample' or 'upload'
  const [activeSourceType, setActiveSourceType] = useState(
    () => initialSavedSource?.activeSourceType || 'sample'
  );

  // Detection configuration state
  const [confidence, setConfidence] = useState(
    () => initialSavedSource?.confidence ?? 0.25
  );
  const [frameStride, setFrameStride] = useState(
    () => initialSavedSource?.frameStride ?? 2
  );

  // Detection job & polling state
  const [startingJob, setStartingJob] = useState(false);
  const [detectionError, setDetectionError] = useState(null);
  const [statusPollWarning, setStatusPollWarning] = useState(null);
  const [statusPollExhausted, setStatusPollExhausted] = useState(false);
  const [pollRetryToken, setPollRetryToken] = useState(0);
  const [staleJobNotice, setStaleJobNotice] = useState(null);
  const immediatePollJobIdRef = useRef(
    initialSavedJob &&
      (initialSavedJob.status === 'queued' || initialSavedJob.status === 'processing')
      ? initialSavedJob.jobId
      : null
  );
  const wasRestoredActiveRef = useRef(
    Boolean(
      initialSavedJob &&
        (initialSavedJob.status === 'queued' || initialSavedJob.status === 'processing')
    )
  );
  const restorationHandleRef = useRef(null);
  const selectedVideoRef = useRef(selectedVideo);
  const uploadSuccessRef = useRef(uploadSuccess);
  useEffect(() => {
    selectedVideoRef.current = selectedVideo;
    uploadSuccessRef.current = uploadSuccess;
  }, [selectedVideo, uploadSuccess]);
  const [jobStatus, setJobStatus] = useState(() => {
    if (!initialSavedJob) return null;
    return {
      job_id: initialSavedJob.jobId,
      status: initialSavedJob.status,
      progress: initialSavedJob.progress,
      processed_frames: initialSavedJob.processedFrames,
      total_frames: initialSavedJob.totalFrames,
      unique_vehicles_so_far: initialSavedJob.uniqueVehiclesSoFar,
      source_type: initialSavedJob.sourceType,
      filename: initialSavedJob.filename,
      confidence: initialSavedJob.confidence,
      frame_stride: initialSavedJob.frameStride,
      updated_at: initialSavedJob.updatedAt,
      error: initialSavedJob.error,
      annotated_video_url: initialSavedJob.annotatedVideoUrl,
      counts_csv_url: initialSavedJob.countsCsvUrl,
      summary_json_url: initialSavedJob.summaryJsonUrl,
      summary: initialSavedJob.summarySnapshot,
    };
  });

  // Traffic Congestion Assessment state (video activity + optional TomTom road-segment lookup)
  const [latInput, setLatInput] = useState(() =>
    initialSavedLocation ? String(initialSavedLocation.latitude) : ''
  );
  const [lngInput, setLngInput] = useState(() =>
    initialSavedLocation ? String(initialSavedLocation.longitude) : ''
  );
  const [activeLocation, setActiveLocation] = useState(initialSavedLocation);
  const [coordInputError, setCoordInputError] = useState(null);
  const [congestionData, setCongestionData] = useState(null);
  const [congestionLoading, setCongestionLoading] = useState(false);
  const [congestionError, setCongestionError] = useState(null);
  const [assessmentDetailsOpen, setAssessmentDetailsOpen] = useState(false);
  const congestionReqSeqRef = useRef(0);
  const congestionAbortRef = useRef(null);

  // Fetch sample videos on mount and restore previously selected sample clip if any
  useEffect(() => {
    let cancelled = false;
    async function fetchSamples() {
      try {
        const res = await getSampleVideos();
        if (cancelled) return;
        const videos = res.data?.videos ?? [];
        setSampleVideos(videos);
        if (videos.length > 0) {
          const savedSample = initialSavedSource?.selectedSampleFilename
            ? videos.find((v) => v.filename === initialSavedSource.selectedSampleFilename)
            : null;
          setSelectedVideo((prev) => prev || savedSample || videos[0]);
        }
      } catch (e) {
        if (!cancelled) {
          setSampleError(e.message || 'Failed to load sample videos');
        }
      } finally {
        if (!cancelled) {
          setSampleLoading(false);
        }
      }
    }
    fetchSamples();
    return () => {
      cancelled = true;
    };
  }, [initialSavedSource]);

  // Verify persisted terminal detection jobs against backend on mount;
  // active ('queued'/'processing') jobs skip this request and run one immediate sequential poll instead.
  useEffect(() => {
    const savedJobId = initialSavedJob?.jobId;
    if (
      !savedJobId ||
      initialSavedJob.status === 'queued' ||
      initialSavedJob.status === 'processing'
    ) {
      return undefined;
    }

    const handle = restoreDetectionJobStatus({
      jobId: savedJobId,
      fetchStatus: getVehicleDetectionStatus,
      onRestored: (data) => {
        if (!data) return;
        setStatusPollWarning(null);
        setStatusPollExhausted(false);
        setJobStatus(data);
        saveDetectionJob(data, {
          sourceType: data.source_type ?? initialSavedJob.sourceType,
          filename: data.filename || initialSavedJob.filename,
          originalFilename: initialSavedJob.originalFilename,
          selectedSampleName: initialSavedJob.selectedSampleName,
        });
        if (data.status === 'completed') {
          setCongestionLoading(true);
          setCongestionError(null);
        } else if (data.status === 'failed') {
          setDetectionError(data.error || 'Vehicle detection job failed.');
        }
      },
      onNotFound: () => {
        clearDetectionJob();
        setJobStatus(null);
        setCongestionData(null);
        setStaleJobNotice(
          `Previously saved detection job (${savedJobId}) is no longer available on the server.`
        );
      },
    });
    restorationHandleRef.current = handle;

    return () => {
      handle.stop();
      if (restorationHandleRef.current === handle) {
        restorationHandleRef.current = null;
      }
    };
  }, [initialSavedJob]);

  // Keep lightweight video source selection & settings persisted (never storing blobs)
  useEffect(() => {
    saveDetectionSource({
      activeSourceType,
      selectedSampleFilename:
        selectedVideo?.filename || initialSavedSource?.selectedSampleFilename || null,
      uploadSuccess,
      confidence,
      frameStride,
    });
  }, [activeSourceType, selectedVideo, uploadSuccess, confidence, frameStride, initialSavedSource]);

  // Keep Dashboard location reference in sync if cleared/updated in another route or tab
  useEffect(() => {
    const syncLocation = (event) => {
      if (event?.type === 'storage' && event.key !== STORAGE_KEYS.LOCATION) return;
      if (event?.type === PERSISTENCE_EVENT && event.detail?.key !== STORAGE_KEYS.LOCATION) return;
      const latest = loadConfirmedLocation();
      setActiveLocation(latest);
      setLatInput(latest ? String(latest.latitude) : '');
      setLngInput(latest ? String(latest.longitude) : '');
    };
    window.addEventListener('storage', syncLocation);
    window.addEventListener(PERSISTENCE_EVENT, syncLocation);
    return () => {
      window.removeEventListener('storage', syncLocation);
      window.removeEventListener(PERSISTENCE_EVENT, syncLocation);
    };
  }, []);

  // Clean up object URL on unmount
  useEffect(() => {
    return () => {
      if (uploadedPreviewUrlRef.current) {
        URL.revokeObjectURL(uploadedPreviewUrlRef.current);
      }
      if (congestionAbortRef.current) {
        congestionAbortRef.current.abort();
      }
    };
  }, []);

  // Sequentially poll job status while queued or processing (never overlapping requests)
  const activeJobId = jobStatus?.job_id;
  const isActiveJob = jobStatus?.status === 'queued' || jobStatus?.status === 'processing';
  useEffect(() => {
    if (!activeJobId || !isActiveJob || statusPollExhausted) {
      return undefined;
    }

    const shouldPollImmediately = immediatePollJobIdRef.current === activeJobId;
    const clearImmediateMarker = () => {
      if (immediatePollJobIdRef.current === activeJobId) {
        immediatePollJobIdRef.current = null;
      }
    };

    const poller = startDetectionStatusPolling({
      jobId: activeJobId,
      fetchStatus: getVehicleDetectionStatus,
      ...(shouldPollImmediately ? { initialDelayMs: 0 } : {}),
      onStatus: (data) => {
        clearImmediateMarker();
        wasRestoredActiveRef.current = false;
        setStatusPollWarning(null);
        setStatusPollExhausted(false);
        setJobStatus(data);
        const currentUpload = uploadSuccessRef.current;
        const currentSelected = selectedVideoRef.current;
        saveDetectionJob(data, {
          originalFilename:
            data.source_type === 'upload' &&
              currentUpload?.filename === data.filename &&
              currentUpload?.original
              ? currentUpload.original
              : data.filename,
          selectedSampleName:
            data.source_type === 'sample' ? currentSelected?.name : null,
        });
        if (data.status === 'completed') {
          setDetectionError(null);
          setCongestionLoading(true);
          setCongestionError(null);
        } else if (data.status === 'failed') {
          setDetectionError(data.error || 'Vehicle detection job failed.');
        }
      },
      onTransientError: ({ consecutiveFailures, maxConsecutiveFailures, message }) => {
        clearImmediateMarker();
        setStatusPollWarning(
          `Status check temporarily unavailable (${message}). Retrying (${consecutiveFailures}/${maxConsecutiveFailures})...`
        );
      },
      onMaxFailures: ({ maxConsecutiveFailures, message }) => {
        clearImmediateMarker();
        setStatusPollWarning(null);
        setStatusPollExhausted(true);
        setDetectionError(
          `Unable to verify job status after ${maxConsecutiveFailures} consecutive attempts (${message}). The job may still be running on the server — retry status checking or refresh.`
        );
      },
      onTerminalError: ({ status, message }) => {
        clearImmediateMarker();
        const wasRestored = wasRestoredActiveRef.current;
        wasRestoredActiveRef.current = false;
        setStatusPollWarning(null);
        setStatusPollExhausted(false);
        if (status === 404) {
          clearDetectionJob();
          setJobStatus(null);
          setCongestionData(null);
          if (wasRestored) {
            setDetectionError(null);
            setStaleJobNotice(
              `Previously saved detection job (${activeJobId}) is no longer available on the server.`
            );
          } else {
            setDetectionError(message);
          }
          return;
        }
        setDetectionError(message);
        setJobStatus((prev) => {
          if (!prev) return prev;
          const next = { ...prev, status: 'failed', error: message };
          saveDetectionJob(next);
          return next;
        });
      },
    });

    return () => {
      poller.stop();
    };
  }, [activeJobId, isActiveJob, statusPollExhausted, pollRetryToken]);

  // Fetch Traffic Congestion Assessment once detection job completes or location changes
  useEffect(() => {
    const jobId = jobStatus?.job_id;
    const status = jobStatus?.status;
    if (!jobId || status !== 'completed') {
      return undefined;
    }

    if (congestionAbortRef.current) {
      congestionAbortRef.current.abort();
    }
    const controller = new AbortController();
    congestionAbortRef.current = controller;
    congestionReqSeqRef.current += 1;
    const seq = congestionReqSeqRef.current;

    const queryParams = activeLocation
      ? {
        latitude: activeLocation.latitude,
        longitude: activeLocation.longitude,
        address: activeLocation.address || undefined,
      }
      : {};

    getVehicleDetectionCongestion(jobId, queryParams, controller.signal)
      .then((res) => {
        if (seq !== congestionReqSeqRef.current) return;
        setCongestionData(res.data);
        setCongestionError(null);
      })
      .catch((e) => {
        if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') return;
        if (seq !== congestionReqSeqRef.current) return;
        setCongestionData(null);
        setCongestionError(
          e?.response?.data?.detail ||
          e?.message ||
          'Failed to load traffic congestion assessment.'
        );
      })
      .finally(() => {
        if (seq === congestionReqSeqRef.current && !controller.signal.aborted) {
          setCongestionLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [jobStatus?.job_id, jobStatus?.status, activeLocation]);

  const isProcessing =
    startingJob ||
    ((jobStatus?.status === 'queued' || jobStatus?.status === 'processing') && !statusPollExhausted);

  const selectInputFile = (file) => {
    if (!file) return;
    setUploadFile(file);
    setUploadError(null);
    setUploadSuccess(null);
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      selectInputFile(e.target.files[0]);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (uploadLoading || isProcessing) return;
    const dropped = e.dataTransfer?.files?.[0];
    if (dropped) {
      selectInputFile(dropped);
    }
  };

  const handleUpload = async () => {
    if (!uploadFile) return;
    setUploadLoading(true);
    setUploadError(null);
    setUploadSuccess(null);
    try {
      const res = await uploadVideo(uploadFile, (progressEvent) => {
        if (progressEvent.total) {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          setUploadProgress(percent);
        }
      });

      if (uploadedPreviewUrlRef.current) {
        URL.revokeObjectURL(uploadedPreviewUrlRef.current);
      }
      const previewUrl = URL.createObjectURL(uploadFile);
      uploadedPreviewUrlRef.current = previewUrl;
      setUploadedPreviewUrl(previewUrl);

      setUploadSuccess({
        filename: res.data.filename,
        original: res.data.original_filename,
        size: res.data.file_size,
      });
      setActiveSourceType('upload');
    } catch (e) {
      const msg = e.response?.data?.detail || e.message;
      setUploadError(msg);
    } finally {
      setUploadLoading(false);
      setUploadProgress(0);
    }
  };

  const handleSelectSample = (video) => {
    setSelectedVideo(video);
    setActiveSourceType('sample');
  };

  const activeTarget = useMemo(() => {
    if (activeSourceType === 'upload' && uploadSuccess?.filename) {
      return {
        source_type: 'upload',
        filename: uploadSuccess.filename,
        displayName: `${uploadSuccess.original} (Uploaded)`,
        previewSrc: uploadedPreviewUrl,
      };
    }
    if (selectedVideo) {
      return {
        source_type: 'sample',
        filename: selectedVideo.filename,
        displayName: `${selectedVideo.name} (${selectedVideo.filename})`,
        previewSrc: `${API_BASE_URL}${selectedVideo.url}`,
      };
    }
    return null;
  }, [activeSourceType, uploadSuccess, uploadedPreviewUrl, selectedVideo]);

  const handleRunDetection = async () => {
    if (!activeTarget || isProcessing || runSubmittingRef.current) return;
    if (restorationHandleRef.current) {
      restorationHandleRef.current.stop();
      restorationHandleRef.current = null;
    }
    immediatePollJobIdRef.current = null;
    wasRestoredActiveRef.current = false;
    runSubmittingRef.current = true;
    setStartingJob(true);
    setDetectionError(null);
    setStatusPollWarning(null);
    setStatusPollExhausted(false);
    setStaleJobNotice(null);
    setCongestionData(null);
    setCongestionError(null);
    setCongestionLoading(false);
    try {
      const res = await runVehicleDetection({
        source_type: activeTarget.source_type,
        filename: activeTarget.filename,
        confidence,
        frame_stride: frameStride,
      });
      setJobStatus(res.data);
      saveDetectionJob(res.data, {
        sourceType: activeTarget.source_type,
        filename: activeTarget.filename,
        originalFilename:
          activeTarget.source_type === 'upload' && uploadSuccess?.original
            ? uploadSuccess.original
            : activeTarget.filename,
        selectedSampleName: activeTarget.source_type === 'sample' ? selectedVideo?.name : null,
      });
      if (res.data?.status === 'completed') {
        setCongestionLoading(true);
      }
    } catch (e) {
      const msg = e.response?.data?.detail || e.message || 'Failed to start vehicle detection.';
      setDetectionError(msg);
      setJobStatus(null);
    } finally {
      runSubmittingRef.current = false;
      setStartingJob(false);
    }
  };

  const handleClearResults = () => {
    if (restorationHandleRef.current) {
      restorationHandleRef.current.stop();
      restorationHandleRef.current = null;
    }
    if (congestionAbortRef.current) {
      congestionAbortRef.current.abort();
      congestionAbortRef.current = null;
    }
    congestionReqSeqRef.current += 1;
    immediatePollJobIdRef.current = null;
    wasRestoredActiveRef.current = false;
    clearDetectionJob();
    setJobStatus(null);
    setDetectionError(null);
    setStatusPollWarning(null);
    setStatusPollExhausted(false);
    setStaleJobNotice(null);
    setCongestionData(null);
    setCongestionError(null);
    setCongestionLoading(false);
    setAssessmentDetailsOpen(false);
  };

  const handleRetryStatusCheck = () => {
    immediatePollJobIdRef.current = jobStatus?.job_id || null;
    setDetectionError(null);
    setStatusPollWarning(null);
    setStatusPollExhausted(false);
    setPollRetryToken((prev) => prev + 1);
  };

  const handleApplyLocation = () => {
    const { coords, error } = parseCoordinatePair(latInput, lngInput);
    if (error) {
      setCoordInputError(error);
      return;
    }
    setCoordInputError(null);
    if (!coords) {
      setCongestionLoading(jobStatus?.status === 'completed');
      setActiveLocation(null);
      return;
    }
    setCongestionLoading(jobStatus?.status === 'completed');
    setActiveLocation({
      latitude: coords.latitude,
      longitude: coords.longitude,
      address: '',
    });
  };

  const handleUseDashboardLocation = () => {
    const saved = loadConfirmedLocation();
    if (!saved) {
      setCoordInputError(
        'No confirmed location found in browser storage. Confirm a location on the Dashboard map or enter road coordinates manually.'
      );
      return;
    }
    setCoordInputError(null);
    setLatInput(String(saved.latitude));
    setLngInput(String(saved.longitude));
    setCongestionLoading(jobStatus?.status === 'completed');
    setActiveLocation(saved);
  };

  const handleClearLocation = () => {
    setCoordInputError(null);
    setLatInput('');
    setLngInput('');
    setCongestionLoading(jobStatus?.status === 'completed');
    setActiveLocation(null);
  };

  const summary = jobStatus?.status === 'completed' ? jobStatus.summary : null;
  const congestionAssessment = congestionData?.assessment;
  const videoActivity = congestionData?.video_activity;
  const tomtomSegment = congestionData?.tomtom_road_segment;

  const classBreakdown = useMemo(() => {
    if (!summary?.counts) return [];
    const allCounts = summary.counts.all_classes_counts || {};
    const classNames = summary.model_classes
      ? Object.entries(summary.model_classes)
        .sort((a, b) => Number(a[0]) - Number(b[0]))
        .map(([, name]) => name)
      : VEHICLE_CLASSES;

    return classNames.map((name) => ({
      vehicleClass: name,
      count: Number(allCounts[name] ?? summary.counts.unique_by_class?.[name] ?? 0),
    }));
  }, [summary]);

  const detectedClasses = useMemo(
    () =>
      classBreakdown
        .filter((item) => Number(item.count) > 0)
        .sort((a, b) => Number(b.count) - Number(a.count)),
    [classBreakdown]
  );

  const chartHeight = Math.max(180, detectedClasses.length * 42 + 44);

  const resolvedJobFilename = useMemo(() => {
    if (!jobStatus) return '';
    const jobFilename = jobStatus.filename || jobStatus.summary?.source_video || '';
    if (
      (jobStatus.source_type === 'upload' || !jobStatus.source_type) &&
      uploadSuccess?.filename &&
      uploadSuccess.filename === jobFilename &&
      uploadSuccess.original
    ) {
      return uploadSuccess.original;
    }
    if (
      initialSavedJob?.jobId === jobStatus.job_id &&
      initialSavedJob.originalFilename &&
      initialSavedJob.filename === jobFilename
    ) {
      return initialSavedJob.originalFilename;
    }
    if (jobFilename) return jobFilename;
    if (
      uploadSuccess?.original &&
      activeTarget?.source_type === 'upload' &&
      jobStatus.source_type === 'upload'
    ) {
      return uploadSuccess.original;
    }
    return '';
  }, [jobStatus, uploadSuccess, activeTarget, initialSavedJob]);

  const jobHeadingText = resolvedJobFilename || 'Video processing';

  const cardSx = {
    borderRadius: 2.5,
    borderColor: THEME_COLORS.border,
    backgroundColor: THEME_COLORS.cardBg,
    boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
  };

  return (
    <Box
      sx={{
        flexGrow: 1,
        p: { xs: 1.5, sm: 2.5, md: 3 },
        backgroundColor: THEME_COLORS.pageBg,
        minHeight: '100%',
        overflowX: 'hidden',
      }}
    >
      {/* Page Header */}
      <Box sx={{ mb: 2.5 }}>
        <Typography variant="h5" fontWeight={700} color={THEME_COLORS.heading} sx={{ mb: 0.5 }}>
          Vehicle Detection & Counting
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Upload a traffic clip or select a sample scenario, configure YOLO11s parameters, and inspect tracked vehicle counts.
        </Typography>
      </Box>

      {/* Top Row: Two Equally Sized Aligned Source Cards */}
      <Box
        sx={{
          display: 'grid',
          gridTemplateColumns: { xs: '1fr', md: 'repeat(2, 1fr)' },
          gap: 2.5,
          mb: 2.5,
          alignItems: 'stretch',
        }}
      >
        {/* Upload Video Card */}
        <Card variant="outlined" sx={{ ...cardSx, display: 'flex', flexDirection: 'column', height: '100%' }}>
          <CardContent sx={{ p: 2.5, flexGrow: 1, display: 'flex', flexDirection: 'column' }}>
            <Stack direction="row" spacing={1} sx={{ mb: 0.5, alignItems: 'center' }}>
              <CloudUploadIcon sx={{ color: THEME_COLORS.accent, fontSize: 20, flexShrink: 0 }} />
              <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading} noWrap>
                Upload Video
              </Typography>
            </Stack>
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 1.75 }}>
              MP4, AVI, MOV, MKV · Max 200 MB
            </Typography>

            {/* Compact centered upload / drop-zone preserving native file input */}
            <Paper
              component="label"
              variant="outlined"
              onDragOver={(e) => {
                e.preventDefault();
                if (!uploadLoading && !isProcessing) setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              sx={{
                py: 1.5,
                px: 2,
                mb: 1.75,
                borderRadius: 2,
                borderStyle: 'dashed',
                borderWidth: 1.5,
                borderColor: dragActive ? THEME_COLORS.selectedBorder : uploadFile ? THEME_COLORS.selectedBorder : THEME_COLORS.border,
                backgroundColor: dragActive ? THEME_COLORS.subtleHoverBg : THEME_COLORS.pageBg,
                cursor: uploadLoading || isProcessing ? 'not-allowed' : 'pointer',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                textAlign: 'center',
                gap: 0.5,
                transition: 'border-color 0.15s ease, background-color 0.15s ease',
                '&:hover': {
                  borderColor: uploadLoading || isProcessing ? THEME_COLORS.border : THEME_COLORS.selectedBorder,
                  backgroundColor: uploadLoading || isProcessing ? THEME_COLORS.pageBg : THEME_COLORS.subtleHoverBg,
                },
              }}
            >
              <input
                type="file"
                accept=".mp4,.avi,.mov,.mkv"
                onChange={handleFileChange}
                disabled={uploadLoading || isProcessing}
                style={{ display: 'none' }}
              />
              <Box
                sx={{
                  width: 34,
                  height: 34,
                  borderRadius: 1.5,
                  backgroundColor: THEME_COLORS.subtleHoverBg,
                  color: THEME_COLORS.primary,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                {uploadFile ? (
                  <InsertDriveFileIcon sx={{ fontSize: 18 }} />
                ) : (
                  <CloudUploadIcon sx={{ fontSize: 18 }} />
                )}
              </Box>
              <Typography
                variant="body2"
                fontWeight={600}
                color={THEME_COLORS.heading}
                noWrap
                sx={{ maxWidth: '100%' }}
              >
                {uploadFile ? uploadFile.name : 'Choose or drop a video'}
              </Typography>
              {uploadFile && (
                <Typography variant="caption" color="text.secondary">
                  {formatFileSize(uploadFile.size)}
                </Typography>
              )}
            </Paper>

            {uploadLoading && (
              <LinearProgress variant="determinate" value={uploadProgress} sx={{ mb: 1.5, borderRadius: 1 }} />
            )}

            {uploadError && (
              <Alert severity="error" sx={{ mb: 1.5 }}>
                {uploadError}
              </Alert>
            )}

            <Stack
              direction="row"
              spacing={1.5}
              sx={{ mt: 'auto', justifyContent: 'space-between', alignItems: 'center' }}
            >
              <Box sx={{ minWidth: 0 }}>
                {uploadSuccess ? (
                  <Stack direction="row" spacing={0.75} useFlexGap sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
                    <CheckCircleIcon sx={{ color: '#16a34a', fontSize: 16, flexShrink: 0 }} />
                    <Typography variant="caption" fontWeight={600} color="#15803d">
                      Upload complete
                    </Typography>
                    <Chip
                      size="small"
                      label={activeSourceType === 'upload' ? 'Ready' : 'Use Uploaded'}
                      color={activeSourceType === 'upload' ? 'success' : 'primary'}
                      variant={activeSourceType === 'upload' ? 'outlined' : 'filled'}
                      onClick={
                        activeSourceType === 'upload' || isProcessing
                          ? undefined
                          : () => setActiveSourceType('upload')
                      }
                      sx={{ height: 22, fontSize: '0.7rem', fontWeight: 600 }}
                    />
                  </Stack>
                ) : (
                  <Typography variant="caption" color="text.secondary">
                    {uploadFile ? 'Ready to upload' : 'No file selected'}
                  </Typography>
                )}
              </Box>
              <Button
                variant="contained"
                size="small"
                startIcon={<CloudUploadIcon sx={{ fontSize: 18 }} />}
                onClick={handleUpload}
                disabled={!uploadFile || uploadLoading || isProcessing}
                sx={{
                  height: 36,
                  px: 2,
                  borderRadius: 1.5,
                  textTransform: 'none',
                  fontWeight: 600,
                  flexShrink: 0,
                  backgroundColor: THEME_COLORS.primary,
                  '&:hover': { backgroundColor: THEME_COLORS.primaryHover },
                }}
              >
                {uploadLoading ? 'Uploading...' : 'Upload Video'}
              </Button>
            </Stack>
          </CardContent>
        </Card>

        {/* Sample Videos Card */}
        <Card variant="outlined" sx={{ ...cardSx, display: 'flex', flexDirection: 'column', height: '100%' }}>
          <CardContent
            sx={{
              p: 2.5,
              '&:last-child': { pb: 2.5 },
              flexGrow: 1,
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            <Stack direction="row" spacing={1} sx={{ mb: 1.75, alignItems: 'center' }}>
              <DirectionsCarIcon sx={{ color: THEME_COLORS.accent, fontSize: 20 }} />
              <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                Sample Videos
              </Typography>
            </Stack>

            {sampleLoading && (
              <Stack direction="row" spacing={1.5} sx={{ py: 1.5, alignItems: 'center', flexGrow: 1 }}>
                <CircularProgress size={20} />
                <Typography variant="body2" color="text.secondary">
                  Loading sample clips...
                </Typography>
              </Stack>
            )}
            {sampleError && <Alert severity="error">{sampleError}</Alert>}
            {!sampleLoading && !sampleError && (
              <Stack
                role="group"
                aria-label="Sample video conditions"
                direction="column"
                spacing={1.25}
                sx={{ flexGrow: 1 }}
              >
                {sampleVideos.map((v) => {
                  const isSelected =
                    activeSourceType === 'sample' && selectedVideo?.filename === v.filename;
                  return (
                    <Button
                      key={v.filename}
                      fullWidth
                      startIcon={getSampleConditionIcon(v.name)}
                      onClick={() => handleSelectSample(v)}
                      disabled={isProcessing}
                      sx={{
                        flex: 1,
                        minHeight: 44,
                        px: 2,
                        justifyContent: 'flex-start',
                        borderRadius: 1.75,
                        border: '1px solid',
                        borderColor: isSelected ? THEME_COLORS.primary : THEME_COLORS.border,
                        textTransform: 'none',
                        fontWeight: isSelected ? 700 : 600,
                        backgroundColor: isSelected ? THEME_COLORS.primary : THEME_COLORS.pageBg,
                        color: isSelected ? '#FFFFFF' : THEME_COLORS.heading,
                        '& .MuiButton-startIcon': {
                          color: isSelected ? '#FFFFFF' : THEME_COLORS.accent,
                          transition: 'color 0.15s ease',
                        },
                        boxShadow: isSelected ? '0 1px 3px rgba(18, 59, 112, 0.25)' : 'none',
                        transition: 'background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease',
                        '&:hover': {
                          backgroundColor: isSelected ? THEME_COLORS.primaryHover : THEME_COLORS.subtleHoverBg,
                          borderColor: isSelected ? THEME_COLORS.primaryHover : THEME_COLORS.primary,
                        },
                      }}
                    >
                      {v.name}
                    </Button>
                  );
                })}
              </Stack>
            )}
          </CardContent>
        </Card>
      </Box>

      {/* Detection Workspace: Video Preview & Detection Settings */}
      <Card variant="outlined" sx={{ ...cardSx, mb: 3 }}>
        <CardContent sx={{ p: 2.5 }}>
          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: { xs: '1fr', lg: '1.35fr 1fr' },
              gap: 3,
              alignItems: 'stretch',
            }}
          >
            {/* Left: Video Preview */}
            <Box sx={{ minWidth: 0, display: 'flex', flexDirection: 'column' }}>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                spacing={1}
                sx={{ mb: 1.5, justifyContent: 'space-between', alignItems: { sm: 'center' } }}
              >
                <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                  <VideocamIcon sx={{ color: THEME_COLORS.accent, fontSize: 20 }} />
                  <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                    Video Preview
                  </Typography>
                </Stack>
                {activeTarget && (
                  <Chip
                    size="small"
                    label={activeTarget.displayName}
                    color="primary"
                    variant="outlined"
                    sx={{ maxWidth: '100%', fontWeight: 600 }}
                  />
                )}
              </Stack>

              {activeTarget?.previewSrc ? (
                <Box
                  sx={{
                    width: '100%',
                    borderRadius: 2,
                    overflow: 'hidden',
                    backgroundColor: '#0f172a',
                    border: '1px solid #cbd5e1',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexGrow: 1,
                    minHeight: { xs: 220, sm: 300 },
                  }}
                >
                  <video
                    key={activeTarget.previewSrc}
                    src={activeTarget.previewSrc}
                    controls
                    style={{
                      width: '100%',
                      maxHeight: 360,
                      display: 'block',
                      objectFit: 'contain',
                    }}
                  />
                </Box>
              ) : activeTarget?.source_type === 'upload' ? (
                <Alert severity="info">
                  Uploaded video preview is cleared after refresh. Detection settings remain selected and completed results remain available below.
                </Alert>
              ) : (
                <Alert severity="info">Select a sample video or upload a video to preview.</Alert>
              )}
            </Box>

            {/* Right: Detection Settings & Run Control */}
            <Paper
              variant="outlined"
              sx={{
                p: 2.25,
                borderRadius: 2,
                borderColor: THEME_COLORS.border,
                backgroundColor: THEME_COLORS.pageBg,
                display: 'flex',
                flexDirection: 'column',
                minWidth: 0,
              }}
            >
              <Stack direction="row" spacing={1} sx={{ mb: 2, alignItems: 'center' }}>
                <TuneIcon sx={{ color: THEME_COLORS.accent, fontSize: 20, flexShrink: 0 }} />
                <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading} noWrap>
                  Detection Settings
                </Typography>
              </Stack>

              {/* Confidence Threshold */}
              <Box sx={{ mb: 2.25 }}>
                <Stack
                  direction="row"
                  spacing={1}
                  sx={{ mb: 0.75, justifyContent: 'space-between', alignItems: 'center' }}
                >
                  <Typography variant="body2" fontWeight={600} color={THEME_COLORS.heading}>
                    Confidence Threshold
                  </Typography>
                  <Chip
                    size="small"
                    label={confidence.toFixed(2)}
                    sx={{
                      height: 24,
                      fontWeight: 700,
                      fontFamily: 'monospace',
                      backgroundColor: THEME_COLORS.primary,
                      color: '#FFFFFF',
                    }}
                  />
                </Stack>
                <Slider
                  size="small"
                  value={confidence}
                  min={0.1}
                  max={0.9}
                  step={0.05}
                  onChange={(_, val) => setConfidence(Number(val))}
                  disabled={isProcessing}
                  sx={{ color: THEME_COLORS.primary, py: 0.75 }}
                />
                <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
                  <Typography variant="caption" color="text.secondary" sx={{ fontFamily: 'monospace' }}>
                    0.10
                  </Typography>
                  <Typography variant="caption" color="text.secondary" sx={{ fontFamily: 'monospace' }}>
                    0.90
                  </Typography>
                </Stack>
              </Box>

              {/* Frame Stride */}
              <Box sx={{ mb: 2.25 }}>
                <Typography
                  component="label"
                  htmlFor="frame-stride-select"
                  variant="body2"
                  fontWeight={600}
                  color={THEME_COLORS.heading}
                  sx={{ display: 'block', mb: 1 }}
                >
                  Frame Stride
                </Typography>
                <FormControl fullWidth size="small" disabled={isProcessing}>
                  <Select
                    id="frame-stride-select"
                    value={frameStride}
                    onChange={(e) => setFrameStride(Number(e.target.value))}
                    displayEmpty
                    renderValue={(selected) => {
                      const match = FRAME_STRIDE_OPTIONS.find((opt) => opt.value === selected);
                      return match ? match.label : String(selected);
                    }}
                    sx={{
                      backgroundColor: THEME_COLORS.cardBg,
                      borderRadius: 1.5,
                      fontSize: '0.875rem',
                      fontWeight: 500,
                      color: THEME_COLORS.heading,
                      '& .MuiSelect-select': {
                        whiteSpace: 'normal',
                        lineHeight: 1.4,
                        py: 1,
                        pr: 4,
                      },
                      '& .MuiOutlinedInput-notchedOutline': {
                        borderColor: THEME_COLORS.border,
                      },
                      '&:hover .MuiOutlinedInput-notchedOutline': {
                        borderColor: THEME_COLORS.selectedBorder,
                      },
                      '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                        borderColor: THEME_COLORS.primary,
                        borderWidth: 1.5,
                      },
                    }}
                    MenuProps={{
                      PaperProps: {
                        sx: {
                          mt: 0.75,
                          borderRadius: 2,
                          backgroundColor: THEME_COLORS.cardBg,
                          border: `1px solid ${THEME_COLORS.border}`,
                          boxShadow: '0 8px 24px rgba(15, 23, 42, 0.10)',
                          px: 0.75,
                          py: 0.5,
                        },
                      },
                      MenuListProps: {
                        sx: { py: 0.25 },
                      },
                    }}
                  >
                    {FRAME_STRIDE_OPTIONS.map((option) => {
                      const isSelected = frameStride === option.value;
                      return (
                        <MenuItem
                          key={option.value}
                          value={option.value}
                          sx={{
                            borderRadius: 1.25,
                            px: 1.25,
                            py: 1,
                            my: 0.25,
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: 1.5,
                            backgroundColor: isSelected ? `${THEME_COLORS.primary} !important` : 'transparent',
                            color: isSelected ? '#FFFFFF' : THEME_COLORS.heading,
                            '&:hover': {
                              backgroundColor: isSelected
                                ? `${THEME_COLORS.primaryHover} !important`
                                : THEME_COLORS.subtleHoverBg,
                            },
                          }}
                        >
                          <Stack
                            direction="row"
                            spacing={1}
                            useFlexGap
                            sx={{ alignItems: 'center', flexWrap: 'wrap', minWidth: 0 }}
                          >
                            <Typography
                              variant="body2"
                              fontWeight={isSelected ? 600 : 500}
                              color={isSelected ? '#FFFFFF' : THEME_COLORS.heading}
                            >
                              {option.label}
                            </Typography>
                            {option.recommended && (
                              <Chip
                                size="small"
                                label="Recommended"
                                sx={{
                                  height: 20,
                                  fontSize: '0.68rem',
                                  fontWeight: 600,
                                  backgroundColor: isSelected
                                    ? 'rgba(255, 255, 255, 0.16)'
                                    : THEME_COLORS.subtleHoverBg,
                                  color: isSelected ? '#FFFFFF' : THEME_COLORS.primary,
                                  border: isSelected
                                    ? '1px solid rgba(255, 255, 255, 0.45)'
                                    : `1px solid ${THEME_COLORS.border}`,
                                }}
                              />
                            )}
                          </Stack>
                          {isSelected && (
                            <CheckIcon sx={{ fontSize: 17, color: '#FFFFFF', flexShrink: 0 }} />
                          )}
                        </MenuItem>
                      );
                    })}
                  </Select>
                </FormControl>
              </Box>

              {/* Prominent Run Button */}
              <Button
                fullWidth
                variant="contained"
                startIcon={
                  isProcessing ? (
                    <CircularProgress size={18} color="inherit" />
                  ) : (
                    <PlayArrowIcon sx={{ fontSize: 20 }} />
                  )
                }
                onClick={handleRunDetection}
                disabled={!activeTarget || isProcessing || uploadLoading}
                sx={{
                  height: 44,
                  borderRadius: 1.75,
                  textTransform: 'none',
                  fontSize: '0.95rem',
                  fontWeight: 700,
                  backgroundColor: THEME_COLORS.primary,
                  boxShadow: '0 2px 6px rgba(18, 59, 112, 0.22)',
                  '&:hover': { backgroundColor: THEME_COLORS.primaryHover },
                }}
              >
                {isProcessing ? 'Processing Video...' : 'Run Vehicle Detection'}
              </Button>

              {/* 1. Job Processing Status */}
              {jobStatus && (
                <Paper
                  variant="outlined"
                  data-job-id={jobStatus.job_id}
                  sx={{
                    p: 1.5,
                    mt: 1.75,
                    borderRadius: 1.75,
                    borderColor: THEME_COLORS.border,
                    backgroundColor: THEME_COLORS.cardBg,
                  }}
                >
                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{ mb: 1, justifyContent: 'space-between', alignItems: 'center' }}
                  >
                    <MuiTooltip title={`Job ID: ${jobStatus.job_id}`} arrow placement="top">
                      <Stack
                        direction="row"
                        spacing={0.75}
                        sx={{ alignItems: 'center', minWidth: 0, flex: 1 }}
                      >
                        <VideocamIcon sx={{ color: THEME_COLORS.accent, fontSize: 16, flexShrink: 0 }} />
                        <Typography
                          variant="caption"
                          fontWeight={700}
                          color={THEME_COLORS.heading}
                          noWrap
                          sx={{ display: 'block', minWidth: 0 }}
                        >
                          {jobHeadingText}
                        </Typography>
                      </Stack>
                    </MuiTooltip>
                    <Chip
                      size="small"
                      label={
                        jobStatus.status
                          ? `${jobStatus.status.charAt(0).toUpperCase()}${jobStatus.status.slice(1)}`
                          : ''
                      }
                      sx={{
                        height: 22,
                        fontSize: '0.7rem',
                        fontWeight: 700,
                        flexShrink: 0,
                        ...(STATUS_BADGE_SX[jobStatus.status] || STATUS_BADGE_SX.queued),
                      }}
                    />
                  </Stack>

                  <LinearProgress
                    variant={
                      jobStatus.status === 'queued' && !jobStatus.progress
                        ? 'indeterminate'
                        : 'determinate'
                    }
                    value={Number(jobStatus.progress || 0)}
                    color={jobStatus.status === 'failed' ? 'error' : 'primary'}
                    sx={{ height: 5, borderRadius: 3, mb: 0.75 }}
                  />

                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{ justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap' }}
                  >
                    <Typography
                      variant="caption"
                      fontWeight={600}
                      color="#64748b"
                      sx={{ fontVariantNumeric: 'tabular-nums' }}
                    >
                      {Number(jobStatus.progress || 0).toFixed(1)}%
                      {jobStatus.total_frames > 0
                        ? ` · ${jobStatus.processed_frames}/${jobStatus.total_frames} frames`
                        : ''}
                    </Typography>
                    <Typography
                      variant="caption"
                      color="#64748b"
                      sx={{ fontVariantNumeric: 'tabular-nums' }}
                    >
                      Unique Vehicles: <strong>{jobStatus.unique_vehicles_so_far ?? 0}</strong>
                    </Typography>
                  </Stack>
                </Paper>
              )}

              {statusPollWarning && (
                <Alert severity="warning" sx={{ mt: 2 }}>
                  {statusPollWarning}
                </Alert>
              )}

              {detectionError && (
                <Alert
                  severity="error"
                  sx={{ mt: 2 }}
                  action={
                    statusPollExhausted && jobStatus?.job_id ? (
                      <Button color="inherit" size="small" onClick={handleRetryStatusCheck}>
                        Retry Status Check
                      </Button>
                    ) : undefined
                  }
                >
                  {detectionError}
                </Alert>
              )}

              {staleJobNotice && (
                <Alert
                  severity="warning"
                  sx={{ mt: 2 }}
                  onClose={() => setStaleJobNotice(null)}
                >
                  {staleJobNotice}
                </Alert>
              )}
            </Paper>
          </Box>
        </CardContent>
      </Card>

      {/* Completed Results Section */}
      {summary && (
        <Box>
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1.5}
            sx={{ mb: 1.75, justifyContent: 'space-between', alignItems: { sm: 'center' } }}
          >
            <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading}>
              Detection & Counting Results
            </Typography>
            <Button
              size="small"
              variant="outlined"
              color="error"
              startIcon={<ClearIcon />}
              onClick={handleClearResults}
              disabled={isProcessing}
              sx={{ height: 34, textTransform: 'none', fontWeight: 600, flexShrink: 0 }}
            >
              Clear Results
            </Button>
          </Stack>

          {/* 2. Summary KPI Cards */}
          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: {
                xs: '1fr',
                sm: 'repeat(2, 1fr)',
                lg: 'repeat(4, 1fr)',
              },
              gap: 2,
              mb: 2.5,
            }}
          >
            <Card variant="outlined" sx={{ ...cardSx, height: '100%' }}>
              <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
                <Typography
                  variant="caption"
                  fontWeight={600}
                  color="#64748b"
                  noWrap
                  sx={{ display: 'block', mb: 0.75 }}
                >
                  Total Unique Vehicles
                </Typography>
                <Typography
                  variant="h5"
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}
                >
                  {summary.counts.total_unique_vehicles}
                </Typography>
                <Typography variant="caption" color="#64748b" sx={{ display: 'block', mt: 0.5 }}>
                  {summary.video_info.processed_frames} processed frames
                </Typography>
              </CardContent>
            </Card>

            <Card variant="outlined" sx={{ ...cardSx, height: '100%' }}>
              <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
                <Typography
                  variant="caption"
                  fontWeight={600}
                  color="#64748b"
                  noWrap
                  sx={{ display: 'block', mb: 0.75 }}
                >
                  Peak Vehicles / Frame
                </Typography>
                <Typography
                  variant="h5"
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}
                >
                  {summary.counts.peak_vehicles_per_frame}
                </Typography>
                <Typography variant="caption" color="#64748b" sx={{ display: 'block', mt: 0.5 }}>
                  Frame #{summary.counts.peak_frame_index}
                </Typography>
              </CardContent>
            </Card>

            <Card variant="outlined" sx={{ ...cardSx, height: '100%' }}>
              <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
                <Typography
                  variant="caption"
                  fontWeight={600}
                  color="#64748b"
                  noWrap
                  sx={{ display: 'block', mb: 0.75 }}
                >
                  Average Vehicles / Frame
                </Typography>
                <Typography
                  variant="h5"
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}
                >
                  {summary.counts.avg_vehicles_per_frame}
                </Typography>
              </CardContent>
            </Card>

            <Card variant="outlined" sx={{ ...cardSx, height: '100%' }}>
              <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
                <Typography
                  variant="caption"
                  fontWeight={600}
                  color="#64748b"
                  noWrap
                  sx={{ display: 'block', mb: 0.75 }}
                >
                  Processing Time
                </Typography>
                <Typography
                  variant="h5"
                  fontWeight={700}
                  color={THEME_COLORS.heading}
                  sx={{ lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}
                >
                  {summary.processing_time_s}s
                </Typography>
                <Typography variant="caption" color="#64748b" sx={{ display: 'block', mt: 0.5 }}>
                  {summary.video_info.fps} FPS · {summary.video_info.output_resolution}
                </Typography>
              </CardContent>
            </Card>
          </Box>

          {/* 3. Traffic Congestion Assessment */}
          <Card variant="outlined" sx={{ ...cardSx, mb: 2.5 }}>
            <CardContent sx={{ p: 2.5 }}>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                spacing={1.5}
                sx={{ mb: 2, justifyContent: 'space-between', alignItems: { sm: 'center' } }}
              >
                <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                  Traffic Congestion Assessment
                </Typography>
                {congestionLoading ? (
                  <Chip size="small" label="Assessing..." color="info" variant="outlined" sx={{ fontWeight: 600 }} />
                ) : congestionAssessment?.status === 'available' && congestionAssessment?.congestion_level ? (
                  <Chip
                    size="small"
                    label={`${congestionAssessment.congestion_level} · ${congestionAssessment.congestion_score} / 100`}
                    color={LEVEL_COLOR[congestionAssessment.congestion_level] || 'default'}
                    sx={{ fontWeight: 700 }}
                  />
                ) : (
                  <Chip
                    size="small"
                    label="Insufficient data"
                    color="warning"
                    variant="outlined"
                    sx={{ fontWeight: 600 }}
                  />
                )}
              </Stack>

              {/* Road location coordinates & actions */}
              <Paper
                variant="outlined"
                sx={{
                  p: 1.5,
                  mb: 2,
                  borderRadius: 2,
                  borderColor: THEME_COLORS.border,
                  backgroundColor: THEME_COLORS.pageBg,
                }}
              >
                <Box
                  sx={{
                    display: 'grid',
                    gridTemplateColumns: { xs: '1fr', lg: 'minmax(0, 1fr) auto' },
                    gap: 1.25,
                    alignItems: 'center',
                  }}
                >
                  <Box
                    sx={{
                      display: 'grid',
                      gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, minmax(0, 1fr))' },
                      gap: 1.25,
                    }}
                  >
                    <TextField
                      size="small"
                      fullWidth
                      label="Latitude"
                      value={latInput}
                      onChange={(e) => setLatInput(e.target.value)}
                      placeholder="e.g. 16.5062"
                      slotProps={{
                        input: {
                          startAdornment: (
                            <InputAdornment position="start">
                              <LocationOnIcon sx={{ fontSize: 16, color: '#64748b' }} />
                            </InputAdornment>
                          ),
                        },
                      }}
                      sx={{
                        '& .MuiOutlinedInput-root': {
                          height: 40,
                          borderRadius: 1.5,
                          backgroundColor: '#ffffff',
                          fontSize: '0.875rem',
                        },
                      }}
                    />
                    <TextField
                      size="small"
                      fullWidth
                      label="Longitude"
                      value={lngInput}
                      onChange={(e) => setLngInput(e.target.value)}
                      placeholder="e.g. 80.6480"
                      slotProps={{
                        input: {
                          startAdornment: (
                            <InputAdornment position="start">
                              <LocationOnIcon sx={{ fontSize: 16, color: '#64748b' }} />
                            </InputAdornment>
                          ),
                        },
                      }}
                      sx={{
                        '& .MuiOutlinedInput-root': {
                          height: 40,
                          borderRadius: 1.5,
                          backgroundColor: '#ffffff',
                          fontSize: '0.875rem',
                        },
                      }}
                    />
                  </Box>

                  <Stack
                    direction="row"
                    spacing={1}
                    useFlexGap
                    sx={{ alignItems: 'center', flexWrap: 'wrap' }}
                  >
                    <MuiTooltip
                      title="Fetches live road traffic conditions using the entered latitude and longitude."
                      arrow
                      placement="top"
                    >
                      <span>
                        <Button
                          variant="contained"
                          size="small"
                          onClick={handleApplyLocation}
                          disabled={congestionLoading}
                          sx={{
                            height: 40,
                            px: 2,
                            borderRadius: 1.5,
                            textTransform: 'none',
                            fontWeight: 600,
                            whiteSpace: 'nowrap',
                            backgroundColor: THEME_COLORS.primary,
                            '&:hover': { backgroundColor: THEME_COLORS.primaryHover },
                          }}
                        >
                          Check Road Location
                        </Button>
                      </span>
                    </MuiTooltip>

                    <MuiTooltip
                      title="Automatically fills coordinates from the confirmed location selected on the Dashboard map."
                      arrow
                      placement="top"
                    >
                      <span>
                        <Button
                          variant="outlined"
                          size="small"
                          onClick={handleUseDashboardLocation}
                          disabled={congestionLoading}
                          sx={{
                            height: 40,
                            px: 1.75,
                            borderRadius: 1.5,
                            textTransform: 'none',
                            fontWeight: 600,
                            whiteSpace: 'nowrap',
                            backgroundColor: '#ffffff',
                          }}
                        >
                          Use Dashboard Location
                        </Button>
                      </span>
                    </MuiTooltip>

                    <MuiTooltip
                      title="Clears the entered coordinates and corresponding road assessment."
                      arrow
                      placement="top"
                    >
                      <span>
                        <Button
                          variant="text"
                          size="small"
                          onClick={handleClearLocation}
                          disabled={congestionLoading}
                          sx={{
                            height: 40,
                            px: 1.5,
                            borderRadius: 1.5,
                            textTransform: 'none',
                            fontWeight: 600,
                            color: '#475569',
                            '&:hover': { backgroundColor: '#e2e8f0' },
                          }}
                        >
                          Clear
                        </Button>
                      </span>
                    </MuiTooltip>
                  </Stack>
                </Box>
              </Paper>

              {coordInputError && (
                <Alert severity="warning" sx={{ mb: 2 }}>
                  {coordInputError}
                </Alert>
              )}

              {congestionLoading && <LinearProgress sx={{ mb: 2, borderRadius: 1 }} />}

              {congestionError && (
                <Alert severity="error" sx={{ mb: 2 }}>
                  {congestionError}
                </Alert>
              )}

              {congestionData && (
                <>
                  <Box
                    sx={{
                      display: 'grid',
                      gridTemplateColumns: { xs: '1fr', md: 'repeat(2, 1fr)' },
                      gap: 2,
                      alignItems: 'stretch',
                    }}
                  >
                    {/* Card 1: Video-Based Activity */}
                    <Paper
                      variant="outlined"
                      sx={{
                        p: 2,
                        borderRadius: 2,
                        borderColor: THEME_COLORS.border,
                        backgroundColor: THEME_COLORS.cardBg,
                        display: 'flex',
                        flexDirection: 'column',
                        height: '100%',
                      }}
                    >
                      <Box sx={{ mb: 1.5, minHeight: 24, display: 'flex', alignItems: 'center' }}>
                        <Typography variant="subtitle2" fontWeight={700} color={THEME_COLORS.heading}>
                          Video-Based Activity
                        </Typography>
                      </Box>

                      <Box
                        sx={{
                          display: 'grid',
                          gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)' },
                          gap: 1.25,
                        }}
                      >
                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Vehicle Presence
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {videoActivity?.vehicle_presence_pct !== null &&
                              videoActivity?.vehicle_presence_pct !== undefined
                              ? `${videoActivity.vehicle_presence_pct}%`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>

                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Activity Rate
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {videoActivity?.unique_vehicles_per_minute !== null &&
                              videoActivity?.unique_vehicles_per_minute !== undefined
                              ? `${videoActivity.unique_vehicles_per_minute} veh/min`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>

                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Mean Track Dwell
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {videoActivity?.mean_track_dwell_s !== null &&
                              videoActivity?.mean_track_dwell_s !== undefined
                              ? `${videoActivity.mean_track_dwell_s}s`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>

                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Raw Detections
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {videoActivity?.total_raw_detections !== null &&
                              videoActivity?.total_raw_detections !== undefined
                              ? videoActivity.total_raw_detections
                              : 'Unavailable'}
                          </Typography>
                        </Paper>
                      </Box>
                    </Paper>

                    {/* Card 2: Live Road Traffic */}
                    <Paper
                      variant="outlined"
                      sx={{
                        p: 2,
                        borderRadius: 2,
                        borderColor: THEME_COLORS.border,
                        backgroundColor: THEME_COLORS.cardBg,
                        display: 'flex',
                        flexDirection: 'column',
                        height: '100%',
                      }}
                    >
                      <Stack
                        direction="row"
                        spacing={1}
                        sx={{ mb: 1.5, minHeight: 24, justifyContent: 'space-between', alignItems: 'center' }}
                      >
                        <Typography variant="subtitle2" fontWeight={700} color={THEME_COLORS.heading}>
                          Live Road Traffic
                        </Typography>
                        <Chip
                          size="small"
                          label={tomtomSegment?.available ? 'Available' : 'Unavailable'}
                          color={tomtomSegment?.available ? 'success' : 'warning'}
                          variant="outlined"
                          sx={{ height: 22, fontSize: '0.7rem', fontWeight: 600 }}
                        />
                      </Stack>

                      <Box
                        sx={{
                          display: 'grid',
                          gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)' },
                          gap: 1.25,
                        }}
                      >
                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Current Speed
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {tomtomSegment?.available && tomtomSegment.current_speed_kmh !== null
                              ? `${tomtomSegment.current_speed_kmh} km/h`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>

                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Free-Flow Speed
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {tomtomSegment?.available && tomtomSegment.free_flow_speed_kmh !== null
                              ? `${tomtomSegment.free_flow_speed_kmh} km/h`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>

                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Speed Ratio
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {tomtomSegment?.available && tomtomSegment.speed_ratio !== null
                              ? `${Number(tomtomSegment.speed_ratio).toFixed(2)} (${(Number(tomtomSegment.speed_ratio) * 100).toFixed(0)}%)`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>

                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="#64748b" sx={{ display: 'block' }}>
                            Confidence
                          </Typography>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            color={THEME_COLORS.heading}
                            sx={{ mt: 0.25, fontVariantNumeric: 'tabular-nums' }}
                          >
                            {tomtomSegment?.available &&
                              tomtomSegment.confidence !== null &&
                              tomtomSegment.confidence !== undefined
                              ? `${(Number(tomtomSegment.confidence) * 100).toFixed(0)}%`
                              : 'Unavailable'}
                          </Typography>
                        </Paper>
                      </Box>
                    </Paper>
                  </Box>

                  {/* Collapsible Assessment Details */}
                  {(congestionAssessment || videoActivity?.counts_csv_warning) && (
                    <Box sx={{ mt: 1.5 }}>
                      <Button
                        size="small"
                        variant="text"
                        endIcon={
                          assessmentDetailsOpen ? (
                            <ExpandLessIcon sx={{ fontSize: 16 }} />
                          ) : (
                            <ExpandMoreIcon sx={{ fontSize: 16 }} />
                          )
                        }
                        onClick={() => setAssessmentDetailsOpen((prev) => !prev)}
                        sx={{
                          px: 0.5,
                          textTransform: 'none',
                          fontSize: '0.8rem',
                          fontWeight: 600,
                          color: THEME_COLORS.primary,
                        }}
                      >
                        Assessment Details
                      </Button>
                      <Collapse in={assessmentDetailsOpen}>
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
                          {congestionAssessment && (
                            <Typography variant="body2" color="#334155" sx={{ fontSize: '0.82rem' }}>
                              {buildConciseAssessmentSummary(congestionAssessment)}
                            </Typography>
                          )}
                          {videoActivity?.counts_csv_warning && (
                            <Typography
                              variant="caption"
                              color="warning.main"
                              sx={{ display: 'block', mt: congestionAssessment ? 0.5 : 0 }}
                            >
                              {videoActivity.counts_csv_warning}
                            </Typography>
                          )}
                        </Paper>
                      </Collapse>
                    </Box>
                  )}
                </>
              )}
            </CardContent>
          </Card>

          {/* Annotated Video & Exports */}
          <Card variant="outlined" sx={{ ...cardSx, mb: 3 }}>
            <CardContent sx={{ p: 2.5 }}>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                spacing={1.5}
                sx={{ mb: 2, justifyContent: 'space-between', alignItems: { sm: 'center' } }}
              >
                <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading}>
                  Annotated Output Video
                </Typography>
                <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap' }}>
                  {jobStatus.summary_json_url && (
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<DownloadIcon sx={{ fontSize: 18 }} />}
                      component="a"
                      href={`${API_BASE_URL}${jobStatus.summary_json_url}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      sx={{ height: 34, textTransform: 'none', fontWeight: 600 }}
                    >
                      summary.json
                    </Button>
                  )}
                  {jobStatus.counts_csv_url && (
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<DownloadIcon sx={{ fontSize: 18 }} />}
                      component="a"
                      href={`${API_BASE_URL}${jobStatus.counts_csv_url}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      sx={{ height: 34, textTransform: 'none', fontWeight: 600 }}
                    >
                      counts.csv
                    </Button>
                  )}
                </Stack>
              </Stack>

              {jobStatus.annotated_video_url && (
                <video
                  key={jobStatus.annotated_video_url}
                  src={`${API_BASE_URL}${jobStatus.annotated_video_url}`}
                  controls
                  style={{
                    width: '100%',
                    maxHeight: 460,
                    borderRadius: 8,
                    backgroundColor: '#0f172a',
                  }}
                >
                  Your browser does not support HTML5 video playback.
                </video>
              )}
            </CardContent>
          </Card>

          {/* Detected Vehicle Classes (non-zero classes horizontal bar chart) */}
          <Card variant="outlined" sx={cardSx}>
            <CardContent sx={{ p: 2.5 }}>
              <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading} sx={{ mb: 1.5 }}>
                Detected Vehicle Classes
              </Typography>
              {detectedClasses.length === 0 ? (
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ py: 4, textAlign: 'center' }}
                >
                  No vehicles detected yet.
                </Typography>
              ) : (
                <ResponsiveContainer width="100%" height={chartHeight}>
                  <BarChart
                    layout="vertical"
                    data={detectedClasses}
                    margin={{ top: 8, right: 44, left: 12, bottom: 8 }}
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
                      width={130}
                      interval={0}
                      tick={{ fontSize: 13, fontWeight: 500, fill: THEME_COLORS.heading }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      cursor={{ fill: THEME_COLORS.subtleHoverBg }}
                      formatter={(value) => [value, 'Unique Vehicles']}
                    />
                    <Bar
                      dataKey="count"
                      name="Unique Vehicles"
                      fill={THEME_COLORS.primary}
                      radius={[0, 6, 6, 0]}
                      barSize={24}
                    >
                      <LabelList
                        dataKey="count"
                        position="right"
                        offset={8}
                        style={{ fill: THEME_COLORS.heading, fontSize: 12, fontWeight: 700 }}
                      />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </Box>
      )}
    </Box>
  );
}
