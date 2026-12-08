/**
 * Sequential job-status polling with transient error retries and AbortController support.
 */

export const POLL_INTERVAL_MS = 2000;
export const MAX_CONSECUTIVE_POLL_FAILURES = 10;

export function isAbortError(error) {
  return (
    error?.name === 'CanceledError' ||
    error?.code === 'ERR_CANCELED' ||
    error?.name === 'AbortError'
  );
}

export function isTransientStatusError(error) {
  if (!error || isAbortError(error)) {
    return false;
  }
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
    return true;
  }
  if (!error.response) {
    return true;
  }
  const status = Number(error.response.status);
  return Number.isFinite(status) && status >= 500 && status < 600;
}

export function extractStatusErrorMessage(
  error,
  fallback = 'Failed to check detection job status.'
) {
  return error?.response?.data?.detail || error?.message || fallback;
}

export function startDetectionStatusPolling({
  jobId,
  fetchStatus,
  pollIntervalMs = POLL_INTERVAL_MS,
  initialDelayMs = POLL_INTERVAL_MS,
  maxConsecutiveFailures = MAX_CONSECUTIVE_POLL_FAILURES,
  onStatus,
  onTransientError,
  onMaxFailures,
  onTerminalError,
}) {
  let stopped = false;
  let timerId = null;
  let inFlight = false;
  let inFlightController = null;
  let consecutiveFailures = 0;

  const clearScheduled = () => {
    if (timerId !== null) {
      clearTimeout(timerId);
      timerId = null;
    }
  };

  const scheduleNext = (delayMs) => {
    if (stopped) return;
    clearScheduled();
    timerId = setTimeout(runOnce, delayMs);
  };

  async function runOnce() {
    if (stopped || inFlight) return;
    timerId = null;
    inFlight = true;
    const controller = new AbortController();
    inFlightController = controller;

    let shouldContinue = false;
    try {
      const res = await fetchStatus(jobId, controller.signal);
      if (stopped || controller.signal.aborted) {
        return;
      }

      consecutiveFailures = 0;
      const data = res?.data ?? null;
      if (data) {
        onStatus?.(data);
        if (data.status === 'completed' || data.status === 'failed') {
          stopped = true;
          return;
        }
      }
      shouldContinue = !stopped;
    } catch (error) {
      if (stopped || controller.signal.aborted || isAbortError(error)) {
        return;
      }

      if (isTransientStatusError(error)) {
        consecutiveFailures += 1;
        const message = extractStatusErrorMessage(error);
        if (consecutiveFailures >= maxConsecutiveFailures) {
          stopped = true;
          onMaxFailures?.({
            consecutiveFailures,
            maxConsecutiveFailures,
            error,
            message,
          });
          return;
        }

        onTransientError?.({
          consecutiveFailures,
          maxConsecutiveFailures,
          error,
          message,
        });
        shouldContinue = !stopped;
      } else {
        stopped = true;
        onTerminalError?.({
          error,
          status: error?.response?.status ?? null,
          message: extractStatusErrorMessage(error),
        });
        return;
      }
    } finally {
      if (inFlightController === controller) {
        inFlightController = null;
      }
      inFlight = false;
      if (shouldContinue && !stopped) {
        scheduleNext(pollIntervalMs);
      }
    }
  }

  function stop() {
    if (stopped) return;
    stopped = true;
    clearScheduled();
    if (inFlightController) {
      inFlightController.abort();
      inFlightController = null;
    }
  }

  scheduleNext(initialDelayMs);

  return {
    stop,
    isStopped: () => stopped,
    isInFlight: () => inFlight,
    getConsecutiveFailures: () => consecutiveFailures,
  };
}

export function restoreDetectionJobStatus({
  jobId,
  fetchStatus,
  onRestored,
  onTransientError,
  onNotFound,
  onTerminalError,
  onSettled,
}) {
  let stopped = false;
  let inFlight = true;
  const controller = new AbortController();

  Promise.resolve()
    .then(() => fetchStatus(jobId, controller.signal))
    .then((res) => {
      if (stopped || controller.signal.aborted) {
        return;
      }
      onRestored?.(res?.data ?? null);
    })
    .catch((error) => {
      if (stopped || controller.signal.aborted || isAbortError(error)) {
        return;
      }
      const status = error?.response?.status ?? null;
      const message = extractStatusErrorMessage(error);
      if (status === 404) {
        onNotFound?.({ error, status, message });
      } else if (isTransientStatusError(error)) {
        onTransientError?.({ error, status, message });
      } else {
        onTerminalError?.({ error, status, message });
      }
    })
    .finally(() => {
      inFlight = false;
      if (!stopped && !controller.signal.aborted) {
        onSettled?.();
      }
    });

  return {
    stop() {
      if (stopped) return;
      stopped = true;
      controller.abort();
    },
    isStopped: () => stopped,
    isInFlight: () => inFlight,
  };
}
