import * as React from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  IconButton,
  InputAdornment,
  LinearProgress,
  Paper,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import AccessTimeIcon from '@mui/icons-material/AccessTime';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import CheckIcon from '@mui/icons-material/Check';
import ClearIcon from '@mui/icons-material/Clear';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import EditLocationAltIcon from '@mui/icons-material/EditLocationAlt';
import LocationOnIcon from '@mui/icons-material/LocationOn';
import MapIcon from '@mui/icons-material/Map';
import PendingOutlinedIcon from '@mui/icons-material/PendingOutlined';
import PinDropIcon from '@mui/icons-material/PinDrop';
import PublicIcon from '@mui/icons-material/Public';
import RefreshIcon from '@mui/icons-material/Refresh';
import SearchIcon from '@mui/icons-material/Search';
import SensorsIcon from '@mui/icons-material/Sensors';
import SensorsOffIcon from '@mui/icons-material/SensorsOff';
import TrafficIcon from '@mui/icons-material/Traffic';
import 'leaflet/dist/leaflet.css';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import L from 'leaflet';
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet';
import { assessLocationCongestion, getHealth } from '../api';
import {
  clearConfirmedLocation,
  loadConfirmedLocation,
  saveConfirmedLocation,
  updateConfirmedLocationAssessment,
} from '../persistence';
import { THEME_COLORS } from '../theme';

// Default blue marker icon with bundled Leaflet assets
const blueIcon = new L.Icon({
  iconUrl: markerIcon,
  iconRetinaUrl: markerIcon2x,
  shadowUrl: markerShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

// Red marker icon URL
const redMarkerIcon =
  'https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-red.png';
// Red Leaflet icon
const redIcon = new L.Icon({
  iconUrl: redMarkerIcon,
  shadowUrl: markerShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

const NOMINATIM_SEARCH_URL = 'https://nominatim.openstreetmap.org/search';
const NOMINATIM_REVERSE_URL = 'https://nominatim.openstreetmap.org/reverse';
// Regional bias box for faster local road/junction matching (bounded=0 keeps global search enabled)
const DEFAULT_VIEWBOX = '80.40,16.70,80.90,16.30';

function getZoomForNominatimResult(item) {
  const category = item?.category || item?.class || '';
  const type = item?.type || '';
  if (category === 'boundary' || type === 'administrative' || type === 'city' || type === 'state') {
    return 12;
  }
  if (type === 'suburb' || type === 'neighbourhood' || type === 'town') {
    return 14;
  }
  return 16;
}

function extractNominatimDetails(data, fallbackAddress = '') {
  const addr = data?.address && typeof data.address === 'object' ? data.address : {};
  const displayName =
    (typeof data?.display_name === 'string' && data.display_name.trim()) ||
    fallbackAddress ||
    '';
  const firstSegment = displayName ? displayName.split(',')[0].trim() : '';

  const area =
    addr.suburb ||
    addr.neighbourhood ||
    addr.quarter ||
    addr.city_district ||
    addr.residential ||
    addr.hamlet ||
    '';

  const city =
    addr.city ||
    addr.town ||
    addr.village ||
    addr.municipality ||
    addr.state_district ||
    addr.county ||
    '';

  const state = addr.state || addr.region || '';
  const country = addr.country || '';

  const name =
    (typeof data?.name === 'string' && data.name.trim()) ||
    addr.road ||
    addr.junction ||
    addr.amenity ||
    area ||
    firstSegment ||
    'Selected Coordinate';

  return {
    name,
    fullAddress: displayName,
    area,
    city,
    state,
    country,
  };
}

function MapClickHandler({ onSelect }) {
  useMapEvents({
    click(e) {
      const { lat, lng } = e.latlng;
      onSelect(lat, lng);
    },
  });
  return null;
}

function MapViewController({ viewTarget }) {
  const map = useMap();
  useEffect(() => {
    if (!viewTarget || !Array.isArray(viewTarget.center)) return;
    map.flyTo(viewTarget.center, viewTarget.zoom, { duration: 0.7 });
  }, [map, viewTarget]);
  return null;
}

const LEVEL_COLOR = {
  LOW: 'success',
  MODERATE: 'warning',
  MEDIUM: 'warning',
  HIGH: 'error',
  SEVERE: 'error',
};

const CONGESTION_BAR_COLOR = {
  LOW: '#16a34a',
  MODERATE: '#d97706',
  MEDIUM: '#d97706',
  HIGH: '#dc2626',
  SEVERE: '#991b1b',
};

function formatLastUpdated(isoValue) {
  if (!isoValue || typeof isoValue !== 'string') return null;
  const dt = new Date(isoValue);
  if (Number.isNaN(dt.getTime())) return isoValue;
  return dt.toLocaleString([], {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

const EMPTY_LOCATION_DETAILS = {
  name: '',
  fullAddress: '',
  area: '',
  city: '',
  state: '',
  country: '',
};

export default function Dashboard() {
  const initialSaved = useMemo(() => loadConfirmedLocation(), []);
  const [locationConfirmed, setLocationConfirmed] = useState(() => Boolean(initialSaved));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Map related state (initial center is viewport-only; restored only when confirmed location exists)
  const defaultMapCenter = [16.5062, 80.648];
  const [position, setPosition] = useState(() =>
    initialSaved ? [initialSaved.latitude, initialSaved.longitude] : null
  );
  const [mapViewTarget, setMapViewTarget] = useState(() =>
    initialSaved
      ? { center: [initialSaved.latitude, initialSaved.longitude], zoom: 15, seq: 1 }
      : null
  );
  const [selectedAddress, setSelectedAddress] = useState(() => initialSaved?.address || '');
  const [locationDetails, setLocationDetails] = useState(() =>
    initialSaved
      ? {
          name: initialSaved.name || 'Selected Coordinate',
          fullAddress: initialSaved.fullAddress || initialSaved.address || '',
          area: initialSaved.area || '',
          city: initialSaved.city || '',
          state: initialSaved.state || '',
          country: initialSaved.country || '',
        }
      : EMPTY_LOCATION_DETAILS
  );
  const [resolvingAddress, setResolvingAddress] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchSuggestions, setSearchSuggestions] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [mapError, setMapError] = useState(null);
  const [changeNotice, setChangeNotice] = useState(false);
  const [coordsCopied, setCoordsCopied] = useState(false);

  // Confirmed location & traffic assessment state
  const [confirmedLocation, setConfirmedLocation] = useState(() => initialSaved);
  const [assessmentLoading, setAssessmentLoading] = useState(() =>
    Boolean(initialSaved && !initialSaved.latestAssessment)
  );
  const [assessmentError, setAssessmentError] = useState(null);
  const [assessment, setAssessment] = useState(() => initialSaved?.latestAssessment || null);
  const [assessmentIsSaved, setAssessmentIsSaved] = useState(() =>
    Boolean(initialSaved?.latestAssessment)
  );

  // Refs for cancellation, reverse-geocode skipping, input focus, and copy timer
  const requestSeqRef = useRef(0);
  const abortControllerRef = useRef(null);
  const searchAbortRef = useRef(null);
  const skipReverseGeocodeRef = useRef(Boolean(initialSaved));
  const searchInputRef = useRef(null);
  const copyTimerRef = useRef(null);

  // Fetch backend health on mount
  useEffect(() => {
    async function fetchHealth() {
      try {
        await getHealth();
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    }
    fetchHealth();
  }, []);

  // Cleanup pending requests and timers on unmount
  useEffect(() => {
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      if (searchAbortRef.current) {
        searchAbortRef.current.abort();
      }
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  // Reverse geocode only after the user explicitly selects a map position
  useEffect(() => {
    if (!position) {
      return undefined;
    }
    if (skipReverseGeocodeRef.current) {
      skipReverseGeocodeRef.current = false;
      return undefined;
    }
    const [lat, lng] = position;
    const controller = new AbortController();

    const fetchAddress = async () => {
      setResolvingAddress(true);
      try {
        const res = await fetch(
          `${NOMINATIM_REVERSE_URL}?format=jsonv2&lat=${lat}&lon=${lng}&addressdetails=1`,
          { signal: controller.signal }
        );
        if (!res.ok) {
          throw new Error(`Reverse geocoding returned HTTP ${res.status}`);
        }
        const data = await res.json();
        if (!controller.signal.aborted) {
          if (data && data.display_name) {
            setSelectedAddress(data.display_name);
            setLocationDetails(extractNominatimDetails(data));
          } else {
            setSelectedAddress('Address unavailable');
            setLocationDetails({
              ...EMPTY_LOCATION_DETAILS,
              name: 'Selected Coordinate',
              fullAddress: 'Address unavailable',
            });
          }
        }
      } catch (e) {
        if (e?.name !== 'AbortError' && !controller.signal.aborted) {
          setSelectedAddress('Address lookup unavailable');
          setLocationDetails({
            ...EMPTY_LOCATION_DETAILS,
            name: 'Selected Coordinate',
            fullAddress: 'Address lookup unavailable',
          });
        }
      } finally {
        if (!controller.signal.aborted) {
          setResolvingAddress(false);
        }
      }
    };

    fetchAddress();
    return () => {
      controller.abort();
    };
  }, [position]);

  const queryNominatim = useCallback(async (query, signal) => {
    const params = new URLSearchParams({
      format: 'jsonv2',
      q: query,
      limit: '6',
      addressdetails: '1',
      viewbox: DEFAULT_VIEWBOX,
      bounded: '0',
    });
    const res = await fetch(`${NOMINATIM_SEARCH_URL}?${params.toString()}`, { signal });
    if (!res.ok) {
      throw new Error(`Geocoding service returned HTTP ${res.status}`);
    }
    const data = await res.json();
    return Array.isArray(data) ? data : [];
  }, []);

  // Debounced live location suggestions while typing
  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (trimmed.length < 2) {
      if (searchAbortRef.current) {
        searchAbortRef.current.abort();
      }
      return undefined;
    }

    const timer = setTimeout(async () => {
      if (searchAbortRef.current) {
        searchAbortRef.current.abort();
      }
      const controller = new AbortController();
      searchAbortRef.current = controller;
      setSearchLoading(true);
      try {
        const results = await queryNominatim(trimmed, controller.signal);
        setSearchSuggestions(results);
        setMapError(null);
      } catch (e) {
        if (e?.name !== 'AbortError') {
          setSearchSuggestions([]);
        }
      } finally {
        if (!controller.signal.aborted) {
          setSearchLoading(false);
        }
      }
    }, 350);

    return () => {
      clearTimeout(timer);
    };
  }, [searchQuery, queryNominatim]);

  const invalidatePendingAssessment = useCallback(() => {
    requestSeqRef.current += 1;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setAssessmentLoading(false);
    setAssessmentError(null);
    setAssessment(null);
    setConfirmedLocation(null);
  }, []);

  const applySelectedPlace = useCallback(
    (item) => {
      if (!item) return;
      const lat = parseFloat(item.lat);
      const lon = parseFloat(item.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
        setMapError('Selected location returned invalid coordinates.');
        return;
      }
      skipReverseGeocodeRef.current = true;
      setPosition([lat, lon]);
      setMapViewTarget({
        center: [lat, lon],
        zoom: getZoomForNominatimResult(item),
        seq: Date.now(),
      });
      const fallbackCoordText = `${lat.toFixed(6)}, ${lon.toFixed(6)}`;
      setSelectedAddress(item.display_name || fallbackCoordText);
      setLocationDetails(extractNominatimDetails(item, fallbackCoordText));
      setResolvingAddress(false);
      setLocationConfirmed(false);
      setChangeNotice(false);
      setMapError(null);
      invalidatePendingAssessment();
    },
    [invalidatePendingAssessment]
  );

  const handleMapSelect = useCallback(
    (lat, lng) => {
      setPosition([lat, lng]);
      setLocationConfirmed(false);
      setChangeNotice(false);
      setMapError(null);
      invalidatePendingAssessment();
    },
    [invalidatePendingAssessment]
  );

  const runLocationAssessment = useCallback(async (locPayload) => {
    if (!locPayload) return;
    requestSeqRef.current += 1;
    const seq = requestSeqRef.current;

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    setAssessmentLoading(true);
    setAssessmentError(null);

    try {
      const res = await assessLocationCongestion(
        {
          latitude: locPayload.latitude,
          longitude: locPayload.longitude,
          address: locPayload.address,
        },
        controller.signal
      );

      // Ignore stale response if a newer request was started or location was invalidated
      if (seq !== requestSeqRef.current) {
        return;
      }
      setAssessment(res.data);
      setAssessmentIsSaved(false);
      const updatedRecord = updateConfirmedLocationAssessment(locPayload, res.data);
      if (updatedRecord) {
        setConfirmedLocation(updatedRecord);
      }
    } catch (e) {
      if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') {
        return;
      }
      if (seq !== requestSeqRef.current) {
        return;
      }
      const msg = e.response?.data?.detail || e.message || 'Failed to assess location traffic context.';
      setAssessmentError(msg);
      setAssessment(null);
    } finally {
      if (seq === requestSeqRef.current) {
        setAssessmentLoading(false);
      }
    }
  }, []);

  const handleSearch = async () => {
    const trimmed = searchQuery.trim();
    if (!trimmed) {
      setMapError('Please enter a location name to search.');
      if (searchInputRef.current) {
        searchInputRef.current.focus();
      }
      return;
    }
    if (searchAbortRef.current) {
      searchAbortRef.current.abort();
    }
    const controller = new AbortController();
    searchAbortRef.current = controller;
    setSearchLoading(true);
    setMapError(null);
    try {
      const results = await queryNominatim(trimmed, controller.signal);
      setSearchSuggestions(results);
      if (results.length > 0) {
        applySelectedPlace(results[0]);
      } else {
        setMapError(`No matching locations found for "${trimmed}".`);
      }
    } catch (e) {
      if (e?.name !== 'AbortError') {
        setMapError('Location search failed. Please check your connection and try again.');
      }
    } finally {
      if (!controller.signal.aborted) {
        setSearchLoading(false);
      }
    }
  };

  const handleChangeLocation = () => {
    setLocationConfirmed(false);
    setChangeNotice(true);
    setMapError(null);
    invalidatePendingAssessment();
    if (searchInputRef.current) {
      searchInputRef.current.focus();
      searchInputRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };

  const handleFocusSearch = () => {
    if (searchInputRef.current) {
      searchInputRef.current.focus();
      searchInputRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };

  // Fetch assessment on mount only if a saved location exists without a saved assessment snapshot
  useEffect(() => {
    if (!initialSaved || initialSaved.latestAssessment) return undefined;

    const controller = new AbortController();
    abortControllerRef.current = controller;
    requestSeqRef.current += 1;
    const seq = requestSeqRef.current;

    assessLocationCongestion(
      {
        latitude: initialSaved.latitude,
        longitude: initialSaved.longitude,
        address: initialSaved.address,
      },
      controller.signal
    )
      .then((res) => {
        if (seq !== requestSeqRef.current) return;
        setAssessment(res.data);
        setAssessmentIsSaved(false);
        const updatedRecord = updateConfirmedLocationAssessment(initialSaved, res.data);
        if (updatedRecord) {
          setConfirmedLocation(updatedRecord);
        }
      })
      .catch((e) => {
        if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') return;
        if (seq !== requestSeqRef.current) return;
        const msg =
          e.response?.data?.detail || e.message || 'Failed to assess location traffic context.';
        setAssessmentError(msg);
      })
      .finally(() => {
        if (seq === requestSeqRef.current && !controller.signal.aborted) {
          setAssessmentLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [initialSaved]);

  const handleConfirm = () => {
    if (!position) return;
    const saved = saveConfirmedLocation({
      name: locationDetails.name,
      address: selectedAddress,
      fullAddress: locationDetails.fullAddress || selectedAddress,
      area: locationDetails.area,
      city: locationDetails.city,
      state: locationDetails.state,
      country: locationDetails.country,
      latitude: position[0],
      longitude: position[1],
      confirmedAt: new Date().toISOString(),
    });
    setLocationConfirmed(true);
    setChangeNotice(false);
    setConfirmedLocation(saved);
    setAssessmentIsSaved(false);
    runLocationAssessment(saved);
  };

  const handleClearLocation = () => {
    invalidatePendingAssessment();
    clearConfirmedLocation();
    skipReverseGeocodeRef.current = false;
    setPosition(null);
    setMapViewTarget(null);
    setLocationConfirmed(false);
    setConfirmedLocation(null);
    setAssessment(null);
    setAssessmentError(null);
    setAssessmentIsSaved(false);
    setSelectedAddress('');
    setLocationDetails(EMPTY_LOCATION_DETAILS);
    setSearchQuery('');
    setSearchSuggestions([]);
    setChangeNotice(false);
    setMapError(null);
  };

  const combinedCoordinates = position
    ? `${position[0].toFixed(6)}, ${position[1].toFixed(6)}`
    : '';

  const handleCopyCoordinates = async () => {
    if (!combinedCoordinates) return;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(combinedCoordinates);
      } else {
        const tempInput = document.createElement('textarea');
        tempInput.value = combinedCoordinates;
        tempInput.setAttribute('readonly', '');
        tempInput.style.position = 'absolute';
        tempInput.style.left = '-9999px';
        document.body.appendChild(tempInput);
        tempInput.select();
        document.execCommand('copy');
        document.body.removeChild(tempInput);
      }
      setCoordsCopied(true);
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = setTimeout(() => {
        setCoordsCopied(false);
      }, 2000);
    } catch (e) {
      console.error('Failed to copy coordinates', e);
    }
  };

  if (loading) return <CircularProgress />;
  if (error) return <Alert severity="error">{error}</Alert>;

  const temporal = assessment?.temporal_context;
  const liveTraffic = assessment?.live_traffic;
  const estimated = assessment?.estimated_assessment;

  return (
    <Box sx={{ flexGrow: 1, p: { xs: 1.5, md: 3 }, backgroundColor: THEME_COLORS.pageBg, minHeight: '100%' }}>
      {/* Section Header */}
      <Box sx={{ mb: 2 }}>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <TrafficIcon sx={{ color: THEME_COLORS.accent, fontSize: 24, flexShrink: 0 }} />
          <Typography variant="h5" fontWeight={700} color={THEME_COLORS.heading} sx={{ lineHeight: 1.25 }}>
            Traffic Location &amp; Live Congestion
          </Typography>
        </Stack>
      </Box>

      {/* 1. Live Traffic Map Section (Full Width) */}
      <Card
        variant="outlined"
        sx={{
          mb: 3,
          borderRadius: 2.5,
          borderColor: THEME_COLORS.border,
          backgroundColor: THEME_COLORS.cardBg,
          boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
        }}
      >
        <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1}
            sx={{ mb: 1.75, justifyContent: 'space-between', alignItems: { sm: 'center' } }}
          >
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
              <MapIcon sx={{ color: THEME_COLORS.accent, fontSize: 20 }} />
              <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading}>
                Live Traffic Map
              </Typography>
            </Stack>
            <Typography variant="caption" color={THEME_COLORS.textMuted}>
              Click anywhere on the map to select a road or junction.
            </Typography>
          </Stack>

          {/* Retained functional location search input + Clear Location button */}
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1.25}
            sx={{ mb: 1.75, alignItems: { sm: 'center' } }}
          >
            <Autocomplete
              freeSolo
              fullWidth
              sx={{ flex: 1, minWidth: 0 }}
              options={searchQuery.trim().length < 2 ? [] : searchSuggestions}
              filterOptions={(options) => options}
              loading={searchLoading}
              inputValue={searchQuery}
              onInputChange={(_, newInputValue, reason) => {
                setSearchQuery(newInputValue);
                if (newInputValue.trim().length < 2) {
                  setSearchSuggestions([]);
                  setSearchLoading(false);
                }
                if (reason === 'clear') {
                  setMapError(null);
                }
              }}
              onChange={(_, selectedOption) => {
                if (selectedOption && typeof selectedOption === 'object') {
                  setSearchQuery(selectedOption.name || selectedOption.display_name || '');
                  applySelectedPlace(selectedOption);
                }
              }}
              getOptionLabel={(option) =>
                typeof option === 'string' ? option : option.display_name || ''
              }
              isOptionEqualToValue={(opt, val) => opt.place_id === val.place_id}
              noOptionsText={
                searchQuery.trim().length < 2
                  ? 'Type at least 2 characters...'
                  : 'No matching locations found'
              }
              renderOption={(props, option) => {
                const { key, ...optionProps } = props;
                const primaryLabel =
                  option.name || (option.display_name ? option.display_name.split(',')[0] : 'Location');
                return (
                  <Box component="li" key={option.place_id || key} {...optionProps}>
                    <LocationOnIcon sx={{ color: THEME_COLORS.accent, mr: 1.5, flexShrink: 0 }} fontSize="small" />
                    <Box sx={{ minWidth: 0 }}>
                      <Typography variant="body2" fontWeight={600} noWrap>
                        {primaryLabel}
                      </Typography>
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }} noWrap>
                        {option.display_name}
                      </Typography>
                    </Box>
                  </Box>
                );
              }}
              renderInput={(params) => {
                const inputSlotProps = params?.slotProps?.input ?? params?.InputProps ?? {};
                return (
                  <TextField
                    {...params}
                    inputRef={(el) => {
                      searchInputRef.current = el;
                      const slotRef = inputSlotProps.ref;
                      if (typeof slotRef === 'function') {
                        slotRef(el);
                      } else if (slotRef && typeof slotRef === 'object') {
                        slotRef.current = el;
                      }
                    }}
                    placeholder="Search city, road, junction, or address (press Enter)..."
                    aria-label="Search Location"
                    variant="outlined"
                    size="small"
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        handleSearch();
                      }
                    }}
                    sx={{
                      '& .MuiOutlinedInput-root': {
                        height: 40,
                        borderRadius: 1.5,
                        backgroundColor: THEME_COLORS.cardBg,
                      },
                    }}
                    slotProps={{
                      ...params?.slotProps,
                      input: {
                        ...inputSlotProps,
                        startAdornment: (
                          <>
                            <InputAdornment position="start">
                              <SearchIcon sx={{ color: THEME_COLORS.accent }} fontSize="small" />
                            </InputAdornment>
                            {inputSlotProps.startAdornment}
                          </>
                        ),
                        endAdornment: (
                          <>
                            {searchLoading ? <CircularProgress color="primary" size={16} /> : null}
                            {inputSlotProps.endAdornment}
                          </>
                        ),
                      },
                    }}
                  />
                );
              }}
            />
            <Button
              variant="outlined"
              color="error"
              startIcon={<ClearIcon />}
              onClick={handleClearLocation}
              disabled={!position && !locationConfirmed && !confirmedLocation}
              sx={{
                height: 40,
                px: 2,
                borderRadius: 1.5,
                flexShrink: 0,
                whiteSpace: 'nowrap',
                textTransform: 'none',
                fontWeight: 600,
              }}
            >
              Clear Location
            </Button>
          </Stack>

          {mapError && (
            <Alert severity="warning" sx={{ mb: 1.5 }} onClose={() => setMapError(null)}>
              {mapError}
            </Alert>
          )}

          {changeNotice && !locationConfirmed && (
            <Alert severity="info" sx={{ mb: 1.5 }} onClose={() => setChangeNotice(false)}>
              Select a location on the map or search above, then confirm.
            </Alert>
          )}

          {/* Full-Width Prominent Leaflet Map */}
          <Box
            sx={{
              height: { xs: 340, sm: 420, md: 480 },
              width: '100%',
              borderRadius: 2,
              overflow: 'hidden',
              border: `1px solid ${THEME_COLORS.border}`,
            }}
          >
            <MapContainer
              center={defaultMapCenter}
              zoom={12}
              style={{ height: '100%', width: '100%' }}
            >
              <TileLayer
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              />
              {position && (
                <Marker position={position} icon={locationConfirmed ? redIcon : blueIcon} />
              )}
              <MapViewController viewTarget={mapViewTarget} />
              <MapClickHandler onSelect={handleMapSelect} />
            </MapContainer>
          </Box>
        </CardContent>
      </Card>

      {/* 2. Selected Traffic Location Panel (Full Width Below Map) */}
      <Card
        variant="outlined"
        sx={{
          mb: 3,
          borderRadius: 2.5,
          borderColor: locationConfirmed
            ? '#86efac'
            : position
              ? THEME_COLORS.selectedBorder
              : THEME_COLORS.border,
          backgroundColor: THEME_COLORS.cardBg,
          boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
        }}
      >
        <CardContent sx={{ p: { xs: 2, md: 3 } }}>
          {/* Panel Header & Confirmation Status */}
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1}
            sx={{ mb: 2.5, justifyContent: 'space-between', alignItems: { sm: 'center' } }}
          >
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
              <PinDropIcon
                sx={{
                  color: locationConfirmed
                    ? THEME_COLORS.success
                    : position
                      ? THEME_COLORS.accent
                      : THEME_COLORS.textMuted,
                }}
              />
              <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading}>
                Selected Traffic Location
              </Typography>
            </Stack>
            {!position ? (
              <Chip
                size="small"
                icon={<PendingOutlinedIcon />}
                label="No Location Selected"
                color="default"
                variant="outlined"
              />
            ) : locationConfirmed ? (
              <Chip
                size="small"
                icon={<CheckCircleIcon />}
                label="Confirmed"
                color="success"
                variant="filled"
              />
            ) : (
              <Chip
                size="small"
                icon={<PendingOutlinedIcon />}
                label="Pending Confirmation"
                color="warning"
                variant="outlined"
              />
            )}
          </Stack>

          {!position ? (
            <Alert severity="info" sx={{ mb: 2.5 }}>
              No location selected yet. Click anywhere on the map or search for a location above to view coordinates and address details.
            </Alert>
          ) : (
            <>
              {/* Location Name & Full Address */}
              <Paper
                variant="outlined"
                sx={{
                  p: 2,
                  mb: 2.5,
                  borderRadius: 2,
                  backgroundColor: THEME_COLORS.pageBg,
                  borderColor: THEME_COLORS.border,
                }}
              >
                <Box
                  sx={{
                    display: 'grid',
                    gridTemplateColumns: { xs: '1fr', md: '1fr 2fr' },
                    gap: 2,
                    alignItems: 'stretch',
                  }}
                >
                  <Box
                    sx={{
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      justifyContent: 'center',
                      textAlign: 'center',
                      py: { xs: 1, md: 1.5 },
                      px: 1.5,
                      borderBottom: { xs: `1px solid ${THEME_COLORS.border}`, md: 'none' },
                      borderRight: { xs: 'none', md: `1px solid ${THEME_COLORS.border}` },
                    }}
                  >
                    <Typography
                      variant="overline"
                      sx={{ color: THEME_COLORS.accent, fontWeight: 700, letterSpacing: 0.6, display: 'block', lineHeight: 1.3 }}
                    >
                      Location Name
                    </Typography>
                    <Typography variant="subtitle1" fontWeight={700} color={THEME_COLORS.heading} sx={{ mt: 0.5 }}>
                      {resolvingAddress && !locationDetails.name
                        ? 'Resolving location...'
                        : locationDetails.name || 'Selected Coordinate'}
                    </Typography>
                  </Box>
                  <Box
                    sx={{
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'center',
                      py: { xs: 0.5, md: 1.5 },
                    }}
                  >
                    <Typography
                      variant="overline"
                      sx={{ color: THEME_COLORS.accent, fontWeight: 700, letterSpacing: 0.6, display: 'block', lineHeight: 1.3 }}
                    >
                      Full Address
                    </Typography>
                    <Stack direction="row" spacing={1} sx={{ alignItems: 'flex-start', mt: 0.5 }}>
                      <LocationOnIcon fontSize="small" sx={{ color: THEME_COLORS.accent, mt: 0.25, flexShrink: 0 }} />
                      <Typography variant="body2" color={THEME_COLORS.textBody} sx={{ wordBreak: 'break-word', lineHeight: 1.5 }}>
                        {selectedAddress || locationDetails.fullAddress || 'Resolving address...'}
                      </Typography>
                    </Stack>
                  </Box>
                </Box>
              </Paper>

              {/* Administrative Details (Area, City, State, Country) */}
              <Box sx={{ mb: 2.5 }}>
                <Stack direction="row" spacing={0.75} sx={{ mb: 1.25, alignItems: 'center' }}>
                  <PublicIcon fontSize="small" sx={{ color: THEME_COLORS.accent }} />
                  <Typography variant="subtitle2" fontWeight={700} color={THEME_COLORS.heading}>
                    Administrative Details
                  </Typography>
                </Stack>
                <Box
                  sx={{
                    display: 'grid',
                    gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)', md: 'repeat(4, 1fr)' },
                    gap: 1.5,
                  }}
                >
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.cardBg }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                      Area / Locality
                    </Typography>
                    <Typography variant="body2" fontWeight={600} color={locationDetails.area ? THEME_COLORS.heading : 'text.secondary'}>
                      {locationDetails.area || 'Unavailable'}
                    </Typography>
                  </Paper>
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.cardBg }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                      City
                    </Typography>
                    <Typography variant="body2" fontWeight={600} color={locationDetails.city ? THEME_COLORS.heading : 'text.secondary'}>
                      {locationDetails.city || 'Unavailable'}
                    </Typography>
                  </Paper>
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.cardBg }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                      State
                    </Typography>
                    <Typography variant="body2" fontWeight={600} color={locationDetails.state ? THEME_COLORS.heading : 'text.secondary'}>
                      {locationDetails.state || 'Unavailable'}
                    </Typography>
                  </Paper>
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.cardBg }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                      Country
                    </Typography>
                    <Typography variant="body2" fontWeight={600} color={locationDetails.country ? THEME_COLORS.heading : 'text.secondary'}>
                      {locationDetails.country || 'Unavailable'}
                    </Typography>
                  </Paper>
                </Box>
              </Box>

              {/* Coordinates (Latitude, Longitude, Copyable Combined) */}
              <Box sx={{ mb: 2.5 }}>
                <Typography variant="subtitle2" fontWeight={700} color={THEME_COLORS.heading} sx={{ mb: 1.25 }}>
                  Coordinates
                </Typography>
                <Box
                  sx={{
                    display: 'grid',
                    gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)', md: '1fr 1fr 1.4fr' },
                    gap: 1.5,
                  }}
                >
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                      Latitude
                    </Typography>
                    <Typography variant="body1" fontWeight={700} sx={{ fontFamily: 'monospace', color: THEME_COLORS.heading }}>
                      {position[0].toFixed(6)}
                    </Typography>
                  </Paper>
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                      Longitude
                    </Typography>
                    <Typography variant="body1" fontWeight={700} sx={{ fontFamily: 'monospace', color: THEME_COLORS.heading }}>
                      {position[1].toFixed(6)}
                    </Typography>
                  </Paper>
                  <Paper
                    variant="outlined"
                    sx={{
                      px: 1.5,
                      py: 1.25,
                      borderRadius: 1.5,
                      borderColor: THEME_COLORS.selectedBorder,
                      backgroundColor: THEME_COLORS.cardBg,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 1,
                    }}
                  >
                    <Box sx={{ minWidth: 0 }}>
                      <Typography variant="caption" color={THEME_COLORS.accent} sx={{ display: 'block', fontWeight: 600 }}>
                        Combined Coordinate (Lat, Lng)
                      </Typography>
                      <Typography
                        variant="body2"
                        fontWeight={700}
                        sx={{ fontFamily: 'monospace', color: THEME_COLORS.heading }}
                        noWrap
                      >
                        {combinedCoordinates}
                      </Typography>
                    </Box>
                    <Tooltip title={coordsCopied ? 'Copied!' : 'Copy coordinates'}>
                      <IconButton
                        size="small"
                        color={coordsCopied ? 'success' : 'primary'}
                        onClick={handleCopyCoordinates}
                        aria-label="Copy combined coordinates"
                      >
                        {coordsCopied ? <CheckIcon fontSize="small" /> : <ContentCopyIcon fontSize="small" />}
                      </IconButton>
                    </Tooltip>
                  </Paper>
                </Box>
              </Box>
            </>
          )}

          <Divider sx={{ my: 2 }} />

          {/* Action Buttons */}
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1.5}
            useFlexGap
            sx={{ alignItems: { sm: 'center' }, flexWrap: 'wrap' }}
          >
            <Button
              variant="contained"
              startIcon={<CheckCircleIcon />}
              onClick={handleConfirm}
              disabled={!position || assessmentLoading}
              sx={{
                textTransform: 'none',
                fontWeight: 600,
                px: 3,
                backgroundColor: THEME_COLORS.primary,
                '&:hover': { backgroundColor: THEME_COLORS.primaryHover },
              }}
            >
              Confirm Location
            </Button>
            <Button
              variant="outlined"
              color="inherit"
              startIcon={<EditLocationAltIcon />}
              onClick={handleChangeLocation}
              disabled={!position || assessmentLoading}
              sx={{ textTransform: 'none', fontWeight: 600, borderColor: THEME_COLORS.border }}
            >
              Change Location
            </Button>
            <Button
              variant="outlined"
              startIcon={<SearchIcon />}
              onClick={handleFocusSearch}
              disabled={searchLoading}
              sx={{
                textTransform: 'none',
                fontWeight: 600,
                borderColor: THEME_COLORS.selectedBorder,
                color: THEME_COLORS.primary,
              }}
            >
              Search Location
            </Button>
          </Stack>
        </CardContent>
      </Card>

      {/* Location-Based Traffic Assessment Section (rendered only after Confirm Location) */}
      {locationConfirmed && confirmedLocation && (
        <Card
          variant="outlined"
          sx={{
            mb: 3,
            borderRadius: 2.5,
            borderColor: THEME_COLORS.border,
            backgroundColor: THEME_COLORS.cardBg,
            boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
          }}
        >
          <CardContent sx={{ p: { xs: 2, md: 3 } }}>
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              spacing={1.5}
              sx={{
                mb: 2.5,
                justifyContent: 'space-between',
                alignItems: { sm: 'center' },
              }}
            >
              <Box>
                <Typography variant="h5" fontWeight={700} color={THEME_COLORS.heading}>
                  Location-Based Traffic Assessment
                </Typography>
                {assessment && !assessmentLoading && (
                  <Stack direction="row" spacing={1} useFlexGap sx={{ mt: 1, alignItems: 'center', flexWrap: 'wrap' }}>
                    <Chip
                      size="small"
                      label={assessmentIsSaved ? 'Saved Assessment' : 'Live Measurement'}
                      color={assessmentIsSaved ? 'default' : 'primary'}
                      variant={assessmentIsSaved ? 'outlined' : 'filled'}
                      sx={{ height: 22, fontSize: '0.7rem', fontWeight: 600 }}
                    />
                    <Typography variant="caption" color="text.secondary">
                      {assessmentIsSaved ? 'Saved' : 'Assessed'}:{' '}
                      {formatLastUpdated(
                        confirmedLocation?.assessmentSavedAt ||
                          assessment?.assessed_at ||
                          liveTraffic?.observed_at
                      ) || 'Just now'}
                    </Typography>
                  </Stack>
                )}
              </Box>
              <Button
                size="small"
                variant="outlined"
                startIcon={<RefreshIcon />}
                onClick={() => runLocationAssessment(confirmedLocation)}
                disabled={assessmentLoading}
                sx={{
                  textTransform: 'none',
                  fontWeight: 600,
                  flexShrink: 0,
                  borderColor: THEME_COLORS.selectedBorder,
                  color: THEME_COLORS.primary,
                }}
              >
                Refresh Assessment
              </Button>
            </Stack>

          {assessmentLoading && (
            <Box sx={{ my: 2 }}>
              <LinearProgress sx={{ mb: 1.5, borderRadius: 1 }} />
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                <CircularProgress size={16} />
                <Typography variant="body2" color="text.secondary">
                  Loading live traffic and congestion metrics...
                </Typography>
              </Stack>
            </Box>
          )}

          {assessmentError && (
            <Alert
              severity="error"
              sx={{ my: 2 }}
              action={
                confirmedLocation && (
                  <Button
                    color="inherit"
                    size="small"
                    onClick={() => runLocationAssessment(confirmedLocation)}
                  >
                    Retry
                  </Button>
                )
              }
            >
              {assessmentError}
            </Alert>
          )}

          {assessment && !assessmentLoading && (
            <Box
              sx={{
                display: 'grid',
                gridTemplateColumns: { xs: '1fr', md: 'repeat(2, 1fr)' },
                gap: 2.5,
                alignItems: 'stretch',
              }}
            >
              {/* Card 1: Live Traffic */}
              <Card
                variant="outlined"
                sx={{
                  borderRadius: 2,
                  borderColor: THEME_COLORS.border,
                  backgroundColor: THEME_COLORS.cardBg,
                  display: 'flex',
                  flexDirection: 'column',
                }}
              >
                <CardContent
                  sx={{
                    p: 2.5,
                    flexGrow: 1,
                    display: 'flex',
                    flexDirection: 'column',
                  }}
                >
                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{ mb: 1.5, justifyContent: 'space-between', alignItems: 'center' }}
                  >
                    <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                      {liveTraffic?.available ? (
                        <SensorsIcon sx={{ color: THEME_COLORS.success, fontSize: 20, flexShrink: 0 }} />
                      ) : (
                        <SensorsOffIcon color="action" sx={{ fontSize: 20, flexShrink: 0 }} />
                      )}
                      <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading} noWrap>
                        Live Traffic
                      </Typography>
                    </Stack>
                    <Chip
                      size="small"
                      label={
                        liveTraffic?.available
                          ? 'Available'
                          : (liveTraffic?.status || 'Unavailable').replaceAll('_', ' ')
                      }
                      color={liveTraffic?.available ? 'success' : 'default'}
                      variant={liveTraffic?.available ? 'filled' : 'outlined'}
                      sx={{ textTransform: 'capitalize', fontWeight: 600 }}
                    />
                  </Stack>

                  <Stack direction="row" spacing={0.75} sx={{ mb: 2, alignItems: 'center' }}>
                    <Box
                      sx={{
                        width: 8,
                        height: 8,
                        borderRadius: '50%',
                        backgroundColor: liveTraffic?.available ? '#16a34a' : '#94a3b8',
                        flexShrink: 0,
                      }}
                    />
                    <Typography variant="caption" color="text.secondary">
                      Provider: {liveTraffic?.provider || 'Unavailable'}
                    </Typography>
                  </Stack>

                  {liveTraffic?.available ? (
                    <>
                      {/* Featured Current Speed */}
                      <Paper
                        variant="outlined"
                        sx={{
                          p: 2,
                          mb: 1.5,
                          borderRadius: 1.75,
                          borderColor: THEME_COLORS.selectedBorder,
                          backgroundColor: THEME_COLORS.pageBg,
                        }}
                      >
                        <Typography
                          variant="caption"
                          sx={{ color: THEME_COLORS.accent, fontWeight: 700, display: 'block', mb: 0.25 }}
                        >
                          Current Speed
                        </Typography>
                        <Stack direction="row" spacing={0.75} sx={{ alignItems: 'baseline' }}>
                          <Typography variant="h3" fontWeight={700} color={THEME_COLORS.heading} sx={{ lineHeight: 1.1 }}>
                            {liveTraffic.current_speed_kmh}
                          </Typography>
                          <Typography variant="subtitle1" fontWeight={600} color="text.secondary">
                            km/h
                          </Typography>
                        </Stack>
                      </Paper>

                      {/* Compact Metrics Row */}
                      <Box
                        sx={{
                          display: 'grid',
                          gridTemplateColumns: { xs: '1fr', sm: 'repeat(3, 1fr)' },
                          gap: 1.25,
                        }}
                      >
                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                            Free-Flow Speed
                          </Typography>
                          <Typography variant="body2" fontWeight={700} color={THEME_COLORS.heading} sx={{ mt: 0.25 }}>
                            {liveTraffic.free_flow_speed_kmh} km/h
                          </Typography>
                        </Paper>
                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                            Speed Ratio
                          </Typography>
                          <Typography variant="body2" fontWeight={700} color={THEME_COLORS.heading} sx={{ mt: 0.25 }}>
                            {liveTraffic.speed_ratio !== null && liveTraffic.speed_ratio !== undefined
                              ? `${Number(liveTraffic.speed_ratio).toFixed(2)} (${(Number(liveTraffic.speed_ratio) * 100).toFixed(0)}%)`
                              : 'N/A'}
                          </Typography>
                        </Paper>
                        <Paper variant="outlined" sx={{ p: 1.25, borderRadius: 1.5, borderColor: THEME_COLORS.border, backgroundColor: THEME_COLORS.pageBg }}>
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                            Data Confidence
                          </Typography>
                          <Typography variant="body2" fontWeight={700} color={THEME_COLORS.heading} sx={{ mt: 0.25 }}>
                            {liveTraffic.confidence !== null && liveTraffic.confidence !== undefined
                              ? `${Number(liveTraffic.confidence).toFixed(2)} (${(Number(liveTraffic.confidence) * 100).toFixed(0)}%)`
                              : 'N/A'}
                          </Typography>
                        </Paper>
                      </Box>
                    </>
                  ) : (
                    <Alert
                      severity={liveTraffic?.status === 'insufficient_data' ? 'warning' : 'info'}
                      sx={{ mt: 0.5 }}
                    >
                      {liveTraffic?.error || liveTraffic?.note || 'Live traffic observations are unavailable for these coordinates.'}
                    </Alert>
                  )}

                  {/* Subtle Footer */}
                  <Stack
                    direction="row"
                    spacing={0.75}
                    sx={{ mt: 'auto', pt: 2, alignItems: 'center', color: 'text.secondary' }}
                  >
                    <AccessTimeIcon sx={{ fontSize: 14 }} />
                    <Typography variant="caption" color="text.secondary">
                      Last updated: {formatLastUpdated(liveTraffic?.observed_at || temporal?.local_time_iso) || 'Unavailable'}
                    </Typography>
                  </Stack>
                </CardContent>
              </Card>

              {/* Card 2: Congestion Assessment */}
              <Card
                variant="outlined"
                sx={{
                  borderRadius: 2,
                  borderColor: THEME_COLORS.border,
                  backgroundColor: THEME_COLORS.cardBg,
                  display: 'flex',
                  flexDirection: 'column',
                }}
              >
                <CardContent
                  sx={{
                    p: 2.5,
                    flexGrow: 1,
                    display: 'flex',
                    flexDirection: 'column',
                  }}
                >
                  <Stack
                    direction="row"
                    spacing={1}
                    sx={{ mb: 1.5, justifyContent: 'space-between', alignItems: 'center' }}
                  >
                    <Stack direction="row" spacing={1} sx={{ alignItems: 'center', minWidth: 0 }}>
                      <TrafficIcon sx={{ color: THEME_COLORS.accent, fontSize: 20, flexShrink: 0 }} />
                      <Typography variant="h6" fontWeight={700} color={THEME_COLORS.heading} noWrap>
                        Congestion Assessment
                      </Typography>
                    </Stack>
                    {estimated?.status === 'available' ? (
                      <Chip
                        size="small"
                        label={estimated.congestion_level}
                        color={LEVEL_COLOR[estimated.congestion_level] || 'default'}
                        sx={{ fontWeight: 700, flexShrink: 0 }}
                      />
                    ) : (
                      <Chip
                        size="small"
                        label="Insufficient Data"
                        color="warning"
                        variant="outlined"
                        sx={{ fontWeight: 600, flexShrink: 0 }}
                      />
                    )}
                  </Stack>

                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 2 }}>
                    Nearest road-segment speed reduction index
                  </Typography>

                  {estimated?.status === 'available' ? (
                    <>
                      <Paper
                        variant="outlined"
                        sx={{
                          p: 2,
                          mb: 1.5,
                          borderRadius: 1.75,
                          borderColor: THEME_COLORS.border,
                          backgroundColor: THEME_COLORS.pageBg,
                        }}
                      >
                        <Typography
                          variant="caption"
                          color="text.secondary"
                          sx={{ fontWeight: 700, display: 'block', mb: 0.25 }}
                        >
                          Congestion Score
                        </Typography>
                        <Stack direction="row" spacing={0.5} sx={{ alignItems: 'baseline', mb: 1.25 }}>
                          <Typography variant="h3" fontWeight={700} color={THEME_COLORS.heading} sx={{ lineHeight: 1.1 }}>
                            {estimated.congestion_score}
                          </Typography>
                          <Typography variant="h6" fontWeight={600} color="text.secondary">
                            / 100
                          </Typography>
                        </Stack>
                        <LinearProgress
                          variant="determinate"
                          value={Math.min(100, Math.max(0, Number(estimated.congestion_score ?? 0)))}
                          sx={{
                            height: 8,
                            borderRadius: 4,
                            backgroundColor: THEME_COLORS.border,
                            '& .MuiLinearProgress-bar': {
                              borderRadius: 4,
                              backgroundColor: CONGESTION_BAR_COLOR[estimated.congestion_level] || THEME_COLORS.primary,
                            },
                          }}
                        />
                      </Paper>

                      <Paper
                        variant="outlined"
                        sx={{
                          p: 1.25,
                          borderRadius: 1.5,
                          borderColor: THEME_COLORS.border,
                          backgroundColor: THEME_COLORS.pageBg,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: 1.5,
                        }}
                      >
                        <Box>
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 600 }}>
                            Traffic Level
                          </Typography>
                          <Typography variant="body2" fontWeight={700} color={THEME_COLORS.heading} sx={{ mt: 0.25 }}>
                            {estimated.congestion_level}
                          </Typography>
                        </Box>
                        <Typography variant="caption" color="text.secondary" sx={{ textAlign: 'right' }}>
                          Derived from live speed vs. free-flow speed
                        </Typography>
                      </Paper>
                    </>
                  ) : (
                    <Alert severity="warning" sx={{ mt: 0.5 }}>
                      {estimated?.reason || 'Insufficient traffic data to compute a congestion score.'}
                    </Alert>
                  )}

                  {/* Subtle Footer */}
                  <Stack
                    direction="row"
                    spacing={0.75}
                    sx={{ mt: 'auto', pt: 2, alignItems: 'center', color: 'text.secondary' }}
                  >
                    <AccessTimeIcon sx={{ fontSize: 14 }} />
                    <Typography variant="caption" color="text.secondary">
                      Last updated: {formatLastUpdated(estimated?.observed_at || liveTraffic?.observed_at || temporal?.local_time_iso) || 'Unavailable'}
                    </Typography>
                  </Stack>
                </CardContent>
              </Card>
            </Box>
          )}
        </CardContent>
      </Card>
      )}
    </Box>
  );
}
