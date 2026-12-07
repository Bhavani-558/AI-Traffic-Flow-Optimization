import * as React from 'react';
import { useEffect, useRef, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Stack,
  Typography,
} from '@mui/material';
import RefreshIcon from '@mui/icons-material/Refresh';
import { API_BASE_URL, getVideos } from '../api';

const VIDEO_METADATA = {
  'fixed_time_simulation_h264.mp4': {
    title: 'Fixed-time Simulation',
    order: 0,
  },
  'adaptive_simulation_h264.mp4': {
    title: 'Adaptive Simulation',
    order: 1,
  },
  'traffic_optimization_comparison_h264.mp4': {
    title: 'Comparison Overview',
    order: 2,
  },
};

function getFilenameFromUrl(url) {
  if (typeof url !== 'string') return '';
  const cleanPath = url.split('?')[0].split('#')[0];
  const segments = cleanPath.split('/').filter(Boolean);
  return segments.length > 0 ? segments[segments.length - 1] : '';
}

function formatFallbackTitle(filename) {
  if (!filename) return 'Simulation Video';
  return filename
    .replace(/_h264\.mp4$/i, '')
    .replace(/\.mp4$/i, '')
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function resolveVideoUrl(url) {
  if (!url || typeof url !== 'string') return '';
  if (/^https?:\/\//i.test(url)) return url;
  const base = API_BASE_URL.replace(/\/+$/, '');
  const path = url.startsWith('/') ? url : `/${url}`;
  return `${base}${path}`;
}

function mapVideoEntries(rawUrls) {
  return rawUrls
    .filter((u) => typeof u === 'string' && u.trim().length > 0)
    .map((url) => {
      const filename = getFilenameFromUrl(url);
      const meta = VIDEO_METADATA[filename];
      return {
        filename,
        src: resolveVideoUrl(url),
        title: meta?.title || formatFallbackTitle(filename),
        order: meta?.order ?? 99,
      };
    })
    .sort((a, b) => a.order - b.order || a.filename.localeCompare(b.filename));
}

async function fetchComparisonVideos() {
  try {
    const res = await getVideos();
    const rawUrls = Array.isArray(res.data?.videos) ? res.data.videos : [];
    return { videos: mapVideoEntries(rawUrls), error: null };
  } catch (e) {
    if (e?.response?.status === 404) {
      return { videos: [], error: null };
    }
    return {
      videos: [],
      error:
        e?.response?.data?.detail ||
        e?.message ||
        'Failed to load comparison videos.',
    };
  }
}

export default function VideoComparison() {
  const [videos, setVideos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [failedVideos, setFailedVideos] = useState({});
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    let cancelled = false;
    fetchComparisonVideos().then((result) => {
      if (cancelled) return;
      setVideos(result.videos);
      setFailedVideos({});
      setError(result.error);
      setLoading(false);
    });
    return () => {
      cancelled = true;
      mountedRef.current = false;
    };
  }, []);

  const handleRetry = async () => {
    setLoading(true);
    setError(null);
    const result = await fetchComparisonVideos();
    if (!mountedRef.current) return;
    setVideos(result.videos);
    setFailedVideos({});
    setError(result.error);
    setLoading(false);
  };

  const markVideoFailed = (src) => {
    setFailedVideos((prev) => ({ ...prev, [src]: true }));
  };

  return (
    <Box sx={{ flexGrow: 1, p: 2 }}>
      <Stack
        direction="row"
        spacing={2}
        sx={{ mb: 2, justifyContent: 'space-between', alignItems: 'center' }}
      >
        <Typography variant="h4">Video Comparison</Typography>
        <Button
          variant="outlined"
          size="small"
          startIcon={<RefreshIcon />}
          onClick={handleRetry}
          disabled={loading}
        >
          Refresh
        </Button>
      </Stack>

      {loading && (
        <Stack direction="row" spacing={1.5} sx={{ my: 3, alignItems: 'center' }}>
          <CircularProgress size={22} />
          <Typography variant="body1" color="text.secondary">
            Loading comparison videos...
          </Typography>
        </Stack>
      )}

      {!loading && error && (
        <Alert
          severity="error"
          sx={{ mb: 3 }}
          action={
            <Button color="inherit" size="small" onClick={handleRetry}>
              Retry
            </Button>
          }
        >
          {error}
        </Alert>
      )}

      {!loading && !error && videos.length === 0 && (
        <Alert severity="info" sx={{ mb: 3 }}>
          No comparison videos are currently available.
        </Alert>
      )}

      {!loading &&
        !error &&
        videos.map((v) => (
          <Card key={v.src} sx={{ mb: 3 }}>
            <CardContent>
              <Typography variant="h6" gutterBottom>
                {v.title}
              </Typography>
              {failedVideos[v.src] ? (
                <Alert severity="warning" sx={{ mt: 1 }}>
                  Unable to load or play video stream for {v.title} ({v.filename || v.src}).
                </Alert>
              ) : (
                <Box sx={{ width: '100%', height: { xs: '200px', md: '400px' } }}>
                  <video
                    src={v.src}
                    controls
                    preload="metadata"
                    onError={() => markVideoFailed(v.src)}
                    style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                  >
                    Your browser does not support the video tag.
                  </video>
                </Box>
              )}
            </CardContent>
          </Card>
        ))}
    </Box>
  );
}
