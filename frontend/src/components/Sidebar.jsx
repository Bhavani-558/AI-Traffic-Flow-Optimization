import * as React from 'react';
import { Drawer, List, ListItem, ListItemButton, ListItemIcon, ListItemText, Toolbar } from '@mui/material';
import DashboardIcon from '@mui/icons-material/Dashboard';
import DirectionsCarIcon from '@mui/icons-material/DirectionsCar';
import BarChartIcon from '@mui/icons-material/BarChart';
import SettingsIcon from '@mui/icons-material/Settings';
import PlayCircleIcon from '@mui/icons-material/PlayCircle';
import MovieIcon from '@mui/icons-material/Movie';
import { NavLink } from 'react-router-dom';
import { THEME_COLORS } from '../theme';

const drawerWidth = 240;

const menuItems = [
  { text: 'Dashboard', icon: <DashboardIcon />, path: '/' },
  { text: 'Vehicle Detection', icon: <DirectionsCarIcon />, path: '/vehicle-detection' },
  { text: 'Traffic Analytics', icon: <BarChartIcon />, path: '/traffic-analytics' },
  { text: 'Signal Control', icon: <SettingsIcon />, path: '/signal-control' },
  { text: 'Simulation', icon: <PlayCircleIcon />, path: '/simulation' },
  { text: 'Video Comparison', icon: <MovieIcon />, path: '/video-comparison' },
];

export default function Sidebar() {
  return (
    <Drawer
      variant="permanent"
      sx={{
        width: drawerWidth,
        flexShrink: 0,
        [`& .MuiDrawer-paper`]: { width: drawerWidth, boxSizing: 'border-box' },
      }}
    >
      <Toolbar />
      <List sx={{ px: 1.25, py: 1.5 }}>
        {menuItems.map((item) => (
          <ListItem key={item.text} disablePadding sx={{ mb: 0.5 }}>
            <NavLink
              to={item.path}
              end={item.path === '/'}
              style={{ textDecoration: 'none', width: '100%' }}
            >
              {({ isActive }) => (
                <ListItemButton
                  selected={isActive}
                  sx={{
                    borderRadius: 1.5,
                    px: 1.5,
                    py: 1,
                    border: '1px solid',
                    borderColor: isActive ? THEME_COLORS.primary : 'transparent',
                    backgroundColor: isActive ? `${THEME_COLORS.primary} !important` : 'transparent',
                    color: isActive ? '#FFFFFF' : THEME_COLORS.textBody,
                    '&:hover': {
                      backgroundColor: isActive
                        ? `${THEME_COLORS.primaryHover} !important`
                        : THEME_COLORS.subtleHoverBg,
                    },
                  }}
                >
                  <ListItemIcon
                    sx={{
                      minWidth: 36,
                      color: isActive ? '#FFFFFF' : THEME_COLORS.textMuted,
                    }}
                  >
                    {item.icon}
                  </ListItemIcon>
                  <ListItemText
                    primary={item.text}
                    primaryTypographyProps={{
                      fontSize: '0.9rem',
                      fontWeight: isActive ? 700 : 500,
                      color: isActive ? '#FFFFFF' : THEME_COLORS.textBody,
                    }}
                  />
                </ListItemButton>
              )}
            </NavLink>
          </ListItem>
        ))}
      </List>
    </Drawer>
  );
}
