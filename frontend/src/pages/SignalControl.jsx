import * as React from 'react';
import { useEffect, useState } from 'react';
import { Box, Card, CardContent, Typography, CircularProgress, Alert, Grid } from '@mui/material';
import { getMetrics } from '../api';

export default function SignalControl() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [data, setData] = useState(null);

  useEffect(() => {
    async function fetch() {
      try {
        const res = await getMetrics();
        setData(res.data);
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    }
    fetch();
  }, []);

  if (loading) return <CircularProgress />;
  if (error) return <Alert severity="error">{error}</Alert>;

  // Expect data to contain signal timing info; we simply pretty‑print it.
  return (
    <Box sx={{ flexGrow: 1, p: 2 }}>
      <Typography variant="h4" gutterBottom>Signal Control</Typography>
      <Grid container spacing={2}>
        <Grid item xs={12} md={6}>
          <Card>
            <CardContent>
              <Typography variant="h6">NS / EW Status</Typography>
              <Typography component="pre" sx={{ whiteSpace: 'pre-wrap' }}>
                {JSON.stringify(data, null, 2)}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={6}>
          <Card>
            <CardContent>
              <Typography variant="h6">Adaptive Timing Results</Typography>
              {/* If the API provides a specific field, display it; otherwise show the whole object */}
              <Typography component="pre" sx={{ whiteSpace: 'pre-wrap' }}>
                {JSON.stringify(data, null, 2)}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
