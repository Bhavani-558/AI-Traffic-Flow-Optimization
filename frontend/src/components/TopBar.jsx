import * as React from 'react';
import { AppBar, Toolbar, Typography } from '@mui/material';

export default function TopBar() {
  return (
    <AppBar position="fixed" sx={{ zIndex: (theme) => theme.zIndex.drawer + 1 }}>
      <Toolbar>
        <Typography variant="h6" noWrap component="div" sx={{ color: '#FFFFFF', fontWeight: 600 }}>
          AI Traffic Flow Optimization
        </Typography>
      </Toolbar>
    </AppBar>
  );
}
