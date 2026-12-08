import test from 'node:test';
import assert from 'node:assert/strict';

import api, {
  RUN_DETECTION_TIMEOUT_MS,
  STATUS_POLL_TIMEOUT_MS,
  getHealth,
  getVehicleDetectionCongestion,
  getVehicleDetectionStatus,
  runVehicleDetection,
  uploadVideo,
} from '../src/api.js';
import {
  MAX_CONSECUTIVE_POLL_FAILURES,
  POLL_INTERVAL_MS,
  isAbortError,
  isTransientStatusError,
  restoreDetectionJobStatus,
  startDetectionStatusPolling,
} from '../src/detectionPolling.js';
import {
  STORAGE_KEYS,
  loadDetectionJob,
  saveDetectionJob,
} from '../src/persistence.js';

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function makeMemoryWindowAndStorage() {
  const store = new Map();
  const dispatched = [];
  const mockLocalStorage = {
    getItem(k) {
      return store.has(k) ? store.get(k) : null;
    },
    setItem(k, v) {
      store.set(k, String(v));
    },
    removeItem(k) {
      store.delete(k);
    },
  };
  const mockWindow = {
    dispatchEvent(evt) {
      dispatched.push(evt);
    },
  };
  return { mockLocalStorage, mockWindow, dispatched };
}

test('API request timeout configuration and AbortSignal forwarding', async () => {
  assert.equal(api.defaults.timeout, 15000);
  assert.equal(RUN_DETECTION_TIMEOUT_MS, 60000);
  assert.equal(STATUS_POLL_TIMEOUT_MS, 30000);

  const originalAdapter = api.defaults.adapter;
  const captured = [];
  api.defaults.adapter = async (config) => {
    captured.push(config);
    return {
      data: { ok: true },
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    };
  };

  try {
    await runVehicleDetection({ source_type: 'sample', filename: 'rain.mp4' });
    const runCfg = captured.at(-1);
    assert.equal(runCfg.timeout, 60000);
    assert.equal(runCfg.url, '/api/vehicle-detection/run');

    const controller = new AbortController();
    await getVehicleDetectionStatus('job_123', controller.signal);
    const statusCfg = captured.at(-1);
    assert.equal(statusCfg.timeout, 30000);
    assert.equal(statusCfg.signal, controller.signal);
    assert.equal(statusCfg.url, '/api/vehicle-detection/status/job_123');

    // Unrelated endpoints keep their existing timeouts
    await getHealth();
    assert.equal(captured.at(-1).timeout, 15000);

    await getVehicleDetectionCongestion('job_123');
    assert.equal(captured.at(-1).timeout, 30000);

    // Ensure uploadVideo still sets 60000 without needing browser FormData submission quirks
    globalThis.FormData ??= class {
      append() {}
    };
    await uploadVideo({ name: 'clip.mp4' });
    assert.equal(captured.at(-1).timeout, 60000);
  } finally {
    api.defaults.adapter = originalAdapter;
  }
});

test('Sequential polling never overlaps requests and waits pollIntervalMs after settling', async () => {
  assert.equal(POLL_INTERVAL_MS, 2000);

  let activeCount = 0;
  let maxConcurrent = 0;
  let calls = 0;
  const settleTimestamps = [];
  const startTimestamps = [];

  await new Promise((resolve) => {
    startDetectionStatusPolling({
      jobId: 'job_seq',
      initialDelayMs: 5,
      pollIntervalMs: 25,
      fetchStatus: async () => {
        calls += 1;
        activeCount += 1;
        maxConcurrent = Math.max(maxConcurrent, activeCount);
        startTimestamps.push(Date.now());
        await delay(35);
        activeCount -= 1;
        settleTimestamps.push(Date.now());
        return {
          data: {
            job_id: 'job_seq',
            status: calls >= 3 ? 'completed' : 'processing',
          },
        };
      },
      onStatus: (data) => {
        if (data.status === 'completed') {
          resolve();
        }
      },
    });
  });

  assert.equal(calls, 3);
  assert.equal(maxConcurrent, 1);
  // Start of call N+1 occurs after settle of call N (never overlapping during 35 ms flight)
  assert.ok(startTimestamps[1] >= settleTimestamps[0]);
  assert.ok(startTimestamps[2] >= settleTimestamps[1]);

  // Confirm no further polls run after backend completion
  await delay(50);
  assert.equal(calls, 3);
});

test('Transient error classification covers ECONNABORTED, network errors, and 5xx only', () => {
  assert.equal(isTransientStatusError({ code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' }), true);
  assert.equal(isTransientStatusError({ message: 'Network Error' }), true);
  assert.equal(isTransientStatusError({ response: { status: 500 } }), true);
  assert.equal(isTransientStatusError({ response: { status: 502 } }), true);
  assert.equal(isTransientStatusError({ response: { status: 503 } }), true);
  assert.equal(isTransientStatusError({ response: { status: 504 } }), true);

  assert.equal(isTransientStatusError({ response: { status: 404 } }), false);
  assert.equal(isTransientStatusError({ response: { status: 400 } }), false);
  assert.equal(isTransientStatusError({ name: 'CanceledError', code: 'ERR_CANCELED' }), false);
  assert.equal(isAbortError({ name: 'AbortError' }), true);
});

test('Transient timeouts & 5xx retry, reset counter on success, and never overwrite localStorage with false failure', async () => {
  const { mockLocalStorage, mockWindow } = makeMemoryWindowAndStorage();
  const prevLocalStorage = globalThis.localStorage;
  const prevWindow = globalThis.window;
  const prevCustomEvent = globalThis.CustomEvent;
  globalThis.localStorage = mockLocalStorage;
  globalThis.window = mockWindow;
  globalThis.CustomEvent = class {
    constructor(type, init) {
      this.type = type;
      this.detail = init?.detail;
    }
  };

  try {
    let currentJob = { job_id: 'job_retry', status: 'processing', progress: 12 };
    saveDetectionJob(currentJob);

    // Sequence: 3 timeouts, 1 success, 3 HTTP 5xx, then completed (7 transient total, max is 10)
    const script = [
      () => Promise.reject({ code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' }),
      () => Promise.reject({ code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' }),
      () => Promise.reject({ message: 'Network Error' }),
      () => Promise.resolve({ data: { job_id: 'job_retry', status: 'processing', progress: 50 } }),
      () => Promise.reject({ response: { status: 502, data: { detail: 'Bad Gateway' } } }),
      () => Promise.reject({ response: { status: 503, data: { detail: 'Service Unavailable' } } }),
      () => Promise.reject({ response: { status: 504, data: { detail: 'Gateway Timeout' } } }),
      () => Promise.resolve({ data: { job_id: 'job_retry', status: 'completed', progress: 100 } }),
    ];

    let idx = 0;
    const transientEvents = [];
    let maxFailureCalled = false;
    let terminalErrorCalled = false;
    const seenFailureCountsAfterSuccess = [];

    await new Promise((resolve) => {
      const poller = startDetectionStatusPolling({
        jobId: 'job_retry',
        initialDelayMs: 5,
        pollIntervalMs: 5,
        maxConsecutiveFailures: 10,
        fetchStatus: () => {
          const step = script[idx++];
          return step();
        },
        onStatus: (data) => {
          currentJob = data;
          saveDetectionJob(data);
          seenFailureCountsAfterSuccess.push(poller.getConsecutiveFailures());
          if (data.status === 'completed') {
            resolve();
          }
        },
        onTransientError: (info) => {
          transientEvents.push(info);
        },
        onMaxFailures: () => {
          maxFailureCalled = true;
          resolve();
        },
        onTerminalError: () => {
          terminalErrorCalled = true;
          resolve();
        },
      });
    });

    assert.equal(maxFailureCalled, false);
    assert.equal(terminalErrorCalled, false);
    assert.deepEqual(seenFailureCountsAfterSuccess, [0, 0]);
    assert.deepEqual(
      transientEvents.map((e) => e.consecutiveFailures),
      [1, 2, 3, 1, 2, 3]
    );
    assert.equal(currentJob.status, 'completed');
    assert.equal(loadDetectionJob().status, 'completed');
  } finally {
    globalThis.localStorage = prevLocalStorage;
    globalThis.window = prevWindow;
    globalThis.CustomEvent = prevCustomEvent;
  }
});

test('Stops after MAX_CONSECUTIVE_POLL_FAILURES (10) without marking backend job failed in localStorage', async () => {
  assert.equal(MAX_CONSECUTIVE_POLL_FAILURES, 10);

  const { mockLocalStorage, mockWindow } = makeMemoryWindowAndStorage();
  const prevLocalStorage = globalThis.localStorage;
  const prevWindow = globalThis.window;
  const prevCustomEvent = globalThis.CustomEvent;
  globalThis.localStorage = mockLocalStorage;
  globalThis.window = mockWindow;
  globalThis.CustomEvent = class {
    constructor(type, init) {
      this.type = type;
      this.detail = init?.detail;
    }
  };

  try {
    saveDetectionJob({ job_id: 'job_max_fail', status: 'processing', progress: 40 });

    let attempts = 0;
    const warnings = [];
    let maxEvent = null;
    let pollerRef = null;

    await new Promise((resolve) => {
      pollerRef = startDetectionStatusPolling({
        jobId: 'job_max_fail',
        initialDelayMs: 5,
        pollIntervalMs: 5,
        fetchStatus: () => {
          attempts += 1;
          return Promise.reject({ code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' });
        },
        onStatus: (data) => {
          saveDetectionJob(data);
        },
        onTransientError: (info) => {
          warnings.push(info.consecutiveFailures);
        },
        onMaxFailures: (info) => {
          maxEvent = info;
          resolve();
        },
      });
    });

    // Wait briefly to confirm no 11th attempt fires
    await delay(25);
    assert.equal(attempts, 10);
    assert.deepEqual(warnings, [1, 2, 3, 4, 5, 6, 7, 8, 9]);
    assert.equal(maxEvent.consecutiveFailures, 10);
    assert.equal(pollerRef.isStopped(), true);

    // localStorage remains intact with genuine last backend state ('processing'), never 'failed'
    const stored = JSON.parse(mockLocalStorage.getItem(STORAGE_KEYS.DETECTION_JOB));
    assert.equal(stored.status, 'processing');
    assert.equal(stored.error, null);
  } finally {
    globalThis.localStorage = prevLocalStorage;
    globalThis.window = prevWindow;
    globalThis.CustomEvent = prevCustomEvent;
  }
});

test('Cleanup cancels scheduled polling timer, aborts in-flight request, and prevents stale state updates', async () => {
  // 1. Cancelling before a scheduled timeout fires stops any request from running
  let scheduledCalls = 0;
  const scheduledPoller = startDetectionStatusPolling({
    jobId: 'job_scheduled_cancel',
    initialDelayMs: 50,
    pollIntervalMs: 50,
    fetchStatus: async () => {
      scheduledCalls += 1;
      return { data: { job_id: 'job_scheduled_cancel', status: 'processing' } };
    },
  });
  scheduledPoller.stop();
  await delay(80);
  assert.equal(scheduledCalls, 0);
  assert.equal(scheduledPoller.isStopped(), true);

  // 2. Cancelling while in-flight aborts request and ignores late resolve
  let aborted = false;
  let statusCalls = 0;
  let errorCalls = 0;
  let resolveFetch;

  const poller = startDetectionStatusPolling({
    jobId: 'job_abort',
    initialDelayMs: 5,
    pollIntervalMs: 5,
    fetchStatus: (_jobId, signal) =>
      new Promise((resolve) => {
        signal.addEventListener('abort', () => {
          aborted = true;
        });
        resolveFetch = resolve;
      }),
    onStatus: () => {
      statusCalls += 1;
    },
    onTransientError: () => {
      errorCalls += 1;
    },
    onTerminalError: () => {
      errorCalls += 1;
    },
  });

  // Wait for first poll to start in-flight
  await delay(20);
  assert.equal(poller.isInFlight(), true);

  poller.stop();
  assert.equal(poller.isStopped(), true);
  assert.equal(aborted, true);

  // Even if the cancelled promise later settles, callbacks must not fire
  resolveFetch({ data: { job_id: 'job_abort', status: 'completed' } });
  await delay(20);
  assert.equal(statusCalls, 0);
  assert.equal(errorCalls, 0);

  // 3. Cancelling while in-flight ignores late rejection without updating state
  let rejectFetch;
  let lateErrorCalls = 0;
  const pollerLateReject = startDetectionStatusPolling({
    jobId: 'job_abort_reject',
    initialDelayMs: 5,
    pollIntervalMs: 5,
    fetchStatus: () =>
      new Promise((_resolve, reject) => {
        rejectFetch = reject;
      }),
    onTransientError: () => {
      lateErrorCalls += 1;
    },
    onTerminalError: () => {
      lateErrorCalls += 1;
    },
  });

  await delay(20);
  pollerLateReject.stop();
  rejectFetch({ code: 'ECONNABORTED', message: 'late timeout' });
  await delay(20);
  assert.equal(lateErrorCalls, 0);
});

test('Genuine backend failed status and genuine 4xx errors terminate polling appropriately', async () => {
  // 1. Genuine backend status === 'failed'
  const receivedStatuses = [];
  let transientCount = 0;
  let pollerFailed;

  await new Promise((resolve) => {
    pollerFailed = startDetectionStatusPolling({
      jobId: 'job_backend_fail',
      initialDelayMs: 5,
      pollIntervalMs: 5,
      fetchStatus: async () => ({
        data: { job_id: 'job_backend_fail', status: 'failed', error: 'Corrupt video stream' },
      }),
      onStatus: (data) => {
        receivedStatuses.push(data);
        resolve();
      },
      onTransientError: () => {
        transientCount += 1;
      },
    });
  });

  await delay(20);
  assert.equal(pollerFailed.isStopped(), true);
  assert.equal(transientCount, 0);
  assert.equal(receivedStatuses.length, 1);
  assert.equal(receivedStatuses[0].status, 'failed');

  // 2. Genuine 404 from /status/{job_id} stops immediately without transient retries
  let terminalInfo = null;
  let retriesOn404 = 0;
  let poller404;

  await new Promise((resolve) => {
    poller404 = startDetectionStatusPolling({
      jobId: 'job_missing',
      initialDelayMs: 5,
      pollIntervalMs: 5,
      fetchStatus: async () => {
        throw { response: { status: 404, data: { detail: 'Job not found' } } };
      },
      onTransientError: () => {
        retriesOn404 += 1;
      },
      onTerminalError: (info) => {
        terminalInfo = info;
        resolve();
      },
    });
  });

  assert.equal(retriesOn404, 0);
  assert.equal(terminalInfo.status, 404);
  assert.equal(terminalInfo.message, 'Job not found');
  assert.equal(poller404.isStopped(), true);
});

test('Restored active job runs single immediate status check without overlapping when request exceeds pollIntervalMs', async () => {
  const { mockLocalStorage, mockWindow } = makeMemoryWindowAndStorage();
  const prevLocalStorage = globalThis.localStorage;
  const prevWindow = globalThis.window;
  const prevCustomEvent = globalThis.CustomEvent;
  globalThis.localStorage = mockLocalStorage;
  globalThis.window = mockWindow;
  globalThis.CustomEvent = class {
    constructor(type, init) {
      this.type = type;
      this.detail = init?.detail;
    }
  };

  try {
    saveDetectionJob({ job_id: 'job_restore_slow', status: 'processing', progress: 25 });

    let activeCount = 0;
    let maxConcurrent = 0;
    let callCount = 0;
    const callTimestamps = [];
    const settleTimestamps = [];

    // 1. Slow initial check (60 ms > 15 ms pollIntervalMs), then transient timeout, then completed
    await new Promise((resolve) => {
      startDetectionStatusPolling({
        jobId: 'job_restore_slow',
        initialDelayMs: 0,
        pollIntervalMs: 15,
        fetchStatus: async () => {
          callCount += 1;
          activeCount += 1;
          maxConcurrent = Math.max(maxConcurrent, activeCount);
          callTimestamps.push(Date.now());
          await delay(callCount === 1 ? 60 : 10);
          activeCount -= 1;
          settleTimestamps.push(Date.now());
          if (callCount === 1) {
            return { data: { job_id: 'job_restore_slow', status: 'processing', progress: 60 } };
          }
          if (callCount === 2) {
            throw { code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' };
          }
          return { data: { job_id: 'job_restore_slow', status: 'completed', progress: 100 } };
        },
        onStatus: (data) => {
          saveDetectionJob(data);
          if (data.status === 'completed') {
            resolve();
          }
        },
        onTransientError: () => {
          // Saved job must remain in non-failed 'processing' state during transient recovery
          assert.equal(loadDetectionJob().status, 'processing');
        },
      });
    });

    assert.equal(callCount, 3);
    assert.equal(maxConcurrent, 1);
    assert.ok(callTimestamps[1] >= settleTimestamps[0]);
    assert.ok(callTimestamps[2] >= settleTimestamps[1]);
    assert.equal(loadDetectionJob().status, 'completed');

    // 2. When immediate restoration check already sees completed/failed, zero extra polls occur
    let singleCalls = 0;
    await new Promise((resolve) => {
      startDetectionStatusPolling({
        jobId: 'job_restore_done',
        initialDelayMs: 0,
        pollIntervalMs: 10,
        fetchStatus: async () => {
          singleCalls += 1;
          return { data: { job_id: 'job_restore_done', status: 'completed', progress: 100 } };
        },
        onStatus: () => resolve(),
      });
    });
    await delay(30);
    assert.equal(singleCalls, 1);
  } finally {
    globalThis.localStorage = prevLocalStorage;
    globalThis.window = prevWindow;
    globalThis.CustomEvent = prevCustomEvent;
  }
});

test('restoreDetectionJobStatus supports cancellation/abort and 404 cleanup without calling stale callbacks', async () => {
  let aborted = false;
  let restoredCalls = 0;
  let settledCalls = 0;
  let resolveFetch;

  const handle = restoreDetectionJobStatus({
    jobId: 'job_terminal_abort',
    fetchStatus: (_jobId, signal) =>
      new Promise((resolve) => {
        signal.addEventListener('abort', () => {
          aborted = true;
        });
        resolveFetch = resolve;
      }),
    onRestored: () => {
      restoredCalls += 1;
    },
    onSettled: () => {
      settledCalls += 1;
    },
  });

  await delay(10);
  handle.stop();
  assert.equal(aborted, true);
  assert.equal(handle.isStopped(), true);

  resolveFetch({ data: { job_id: 'job_terminal_abort', status: 'completed' } });
  await delay(15);
  assert.equal(restoredCalls, 0);
  assert.equal(settledCalls, 0);

  let notFoundHandled = false;
  let cleanSettled = false;
  await new Promise((resolve) => {
    restoreDetectionJobStatus({
      jobId: 'job_404',
      fetchStatus: async () => {
        throw { response: { status: 404, data: { detail: 'Missing' } } };
      },
      onNotFound: () => {
        notFoundHandled = true;
      },
      onSettled: () => {
        cleanSettled = true;
        resolve();
      },
    });
  });

  assert.equal(notFoundHandled, true);
  assert.equal(cleanSettled, true);
});

test('Page refresh restores existing processing job, retries transient errors without duplicating jobs, and completes', async () => {
  const { mockLocalStorage, mockWindow } = makeMemoryWindowAndStorage();
  const prevLocalStorage = globalThis.localStorage;
  const prevWindow = globalThis.window;
  const prevCustomEvent = globalThis.CustomEvent;
  globalThis.localStorage = mockLocalStorage;
  globalThis.window = mockWindow;
  globalThis.CustomEvent = class {
    constructor(type, init) {
      this.type = type;
      this.detail = init?.detail;
    }
  };

  try {
    // Simulate persisted pre-refresh processing job in localStorage
    saveDetectionJob(
      {
        job_id: 'job_restored_1',
        source_type: 'upload',
        filename: 'abc_stored.mp4',
        status: 'processing',
        progress: 35,
        processed_frames: 70,
        total_frames: 200,
      },
      { originalFilename: 'intersection.mp4' }
    );

    const restored = loadDetectionJob();
    assert.equal(restored.jobId, 'job_restored_1');
    assert.equal(restored.status, 'processing');

    let runCalls = 0;
    let statusCalls = 0;
    const restoredResponses = [
      () => Promise.reject({ code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' }),
      () =>
        Promise.resolve({
          data: { job_id: 'job_restored_1', status: 'processing', progress: 65 },
        }),
      () =>
        Promise.resolve({
          data: {
            job_id: 'job_restored_1',
            status: 'completed',
            progress: 100,
            summary: { counts: { total_unique_vehicles: 42 } },
          },
        }),
    ];

    const warnings = [];
    let restoredSnapshot = restored;

    await new Promise((resolve) => {
      startDetectionStatusPolling({
        jobId: restored.jobId,
        initialDelayMs: 0,
        pollIntervalMs: 10,
        fetchStatus: (id) => {
          assert.equal(id, 'job_restored_1');
          statusCalls += 1;
          return restoredResponses[statusCalls - 1]();
        },
        onTransientError: (info) => {
          warnings.push(info.consecutiveFailures);
          // Saved job remains 'processing' in localStorage during transient error
          restoredSnapshot = loadDetectionJob();
        },
        onStatus: (data) => {
          saveDetectionJob(data);
          restoredSnapshot = loadDetectionJob();
          if (data.status === 'completed') {
            resolve();
          }
        },
      });
    });

    assert.equal(runCalls, 0);
    assert.equal(statusCalls, 3);
    assert.deepEqual(warnings, [1]);
    assert.equal(restoredSnapshot.jobId, 'job_restored_1');
    assert.equal(restoredSnapshot.originalFilename, 'intersection.mp4');
    assert.equal(restoredSnapshot.status, 'completed');
    assert.equal(restoredSnapshot.progress, 100);
  } finally {
    globalThis.localStorage = prevLocalStorage;
    globalThis.window = prevWindow;
    globalThis.CustomEvent = prevCustomEvent;
  }
});
