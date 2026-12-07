import * as React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Box, ThemeProvider, Toolbar } from '@mui/material';
import Grid from '@mui/material/Grid'; // kept for potential future use
import Sidebar from './components/Sidebar';
import TopBar from './components/TopBar';
import Dashboard from './pages/Dashboard';
import VehicleDetection from './pages/VehicleDetection';
import TrafficAnalytics from './pages/TrafficAnalytics';
import SignalControl from './pages/SignalControl';
import Simulation from './pages/Simulation';
import VideoComparison from './pages/VideoComparison';
import theme, { THEME_COLORS } from './theme';

export default function App() {
  return (
    <ThemeProvider theme={theme}>
      <BrowserRouter>
        {/* Flex container holds the navigation drawer and the main content area */}
        <Box sx={{ display: 'flex', backgroundColor: THEME_COLORS.pageBg, minHeight: '100vh' }}>
          <Sidebar />
          {/* Main content – consistent page background, takes remaining width */}
          <Box component="main" sx={{ flexGrow: 1, p: 0, bgcolor: THEME_COLORS.pageBg, minWidth: 0 }}>
            <TopBar />
            {/* Toolbar component provides spacing equal to the drawer height */}
            <Toolbar />
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/vehicle-detection" element={<VehicleDetection />} />
              <Route path="/traffic-analytics" element={<TrafficAnalytics />} />
              <Route path="/signal-control" element={<SignalControl />} />
              <Route path="/simulation" element={<Simulation />} />
              <Route path="/video-comparison" element={<VideoComparison />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Box>
        </Box>
      </BrowserRouter>
    </ThemeProvider>
  );
}
