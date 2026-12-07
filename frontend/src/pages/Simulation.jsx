import * as React from 'react';
import { useEffect, useState } from 'react';
import { Box, Card, CardContent, Typography, CircularProgress, Alert, Grid } from '@mui/material';
import { getMetrics } from '../api';

export default function Simulation() {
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

  return (
    <Box sx={{ flexGrow: 1, p: 2 }}>
      <Typography variant="h4" gutterBottom>Simulation Results</Typography>
      <Grid container spacing={2}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Card>
            <CardContent>
              <Typography variant="h6">Fixed‑time Simulation</Typography>
              <Typography component="pre" sx={{ whiteSpace: 'pre-wrap' }}>
                {JSON.stringify(data, null, 2)}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <Card>
            <CardContent>
              <Typography variant="h6">Adaptive Simulation</Typography>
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
