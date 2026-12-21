# Stage 13 — Performance and resource management

The system was measured first, then changed only where the measurement
showed a real limit. The full numbers on this machine are in
[`PERFORMANCE_REPORT.md`](PERFORMANCE_REPORT.md); re-run the script on the
deployment host for numbers that apply there.

## What is measured and where

| Metric | Source | Where to read it |
|---|---|---|
| Processing FPS | wall clock around real frame processing | run record `processing_fps`; job summary |
| End-to-end latency | submit → finish for jobs; HTTP request time for API | run record `e2e_latency_s`, `queue_wait_s`; HTTP table |
| CPU usage | `/proc/self/stat` CPU ticks over wall time | `GET /api/v1/performance` → `process.cpu_percent` |
| RAM usage | `/proc/self/statm` (current) and `ru_maxrss` (peak) | `process.rss_mb`, `process.rss_peak_mb` |
| Model load time | timer around `cv2.dnn.readNetFromDarknet` | `model.load_ms`; detector `load_ms` |
| Frame queue size | queue depth / peak depth | bounded job queue stats; `BoundedFrameQueue.stats()` |
| Dropped frames | live transport sequence gaps, queue drops | run record `dropped_frames`; `totals.dropped_frames` |
| Active tracking count | pipeline `peak_active_tracks`; live/RTSP current tracks | run record `active_tracks_peak`; `active.active_tracks` |
| Active camera count | live and RTSP captures currently open | `active.active_cameras` |
| Processing failures | jobs, RTSP and failures ending in error | `totals.processing_failures`; `recent_runs` |

Nothing in these fields is estimated. Unknown values are `null`.

`GET /api/v1/performance` returns process metrics, model load record, active
counters, queue state, configured limits, totals and the last 20 run records.
The registry is in memory: it resets when the API process restarts.

## Measured results (this VM, 2 logical cores, CPU-only)

Measured with `scripts/benchmark_performance.py`:

- YOLOv4-tiny model load: 16–26 ms. Inference: **12.7 FPS** at input 512,
  **16.5–18.3 FPS** at input 416 on 640×360 and 1280×720 frames.
- Full file analysis on the bundled synthetic clips: **26.0 FPS**
  (normal_traffic, 300 frames) and **22.6 FPS** (anomaly_clip, 420 frames).
  End-to-end: 11.8 s and 19.0 s. Database save: 0.22–0.27 s. CPU about
  112–122 % of one core. Peak RSS 577–616 MiB (includes OpenCV and the model).
- Bounded job queue (workers=1, queue=4, 10 submits): 5 accepted, 5 refused
  with queue full, 5 completed. Workers=2: 6 accepted, 4 refused, 6 completed;
  throughput rose from 5.16 to 7.74 small jobs/s.
- Bounded frame queue (maxsize=3, 1000 puts, no consumer): depth stays 3,
  997 frames dropped, 0.89 ms total.
- HTTP latency (live server with auth on):

| Endpoint | p50 ms | p95 ms |
|---|---|---|
| `/health` | 1.7 | 32.3 |
| `/api/v1/auth/status` | 4.0 | 5.1 |
| `/api/v1/sessions` (auth) | 10.6 | 27.0 |
| `/api/v1/performance` (auth) | 6.8 | 23.5 |
| `/api/v1/cameras` (auth) | 8.1 | 25.8 |
| `/api/v1/system` (auth) | 27.6 | 43.5 |

The bundled clips are synthetic colour-shape footage, so they exercise the
colour/contour engine. Detector numbers come from the real COCO model on
frames from those clips at camera sizes.

## Optimisations applied

- **Bounded job admission**: `NEURAL_MAX_QUEUED_JOBS` (default 8). When that
  many jobs already wait, `POST /api/v1/jobs` returns HTTP 429 `queue_full`
  with `queued` and `limit`. Running jobs are never dropped. This closes the
  only unbounded work queue: the `ThreadPoolExecutor` wait list.
- **Bounded per-camera work**: live captures and RTSP captures keep hard
  session caps, now configurable: `NEURAL_MAX_LIVE_SESSIONS` (default 4) and
  `NEURAL_MAX_RTSP_SESSIONS` (default 2). Live frames are processed
  synchronously in the HTTP request, so a slow client waits instead of
  building a server-side frame backlog. RTSP reads and processes one frame at
  a time; the camera buffer is already set to one frame. Preview buffers stay
  capped at 240 frames.
- **Reusable bounded frame queue**: `src/observability/performance.py`
  provides `BoundedFrameQueue`, which drops the oldest frame when full and
  counts drops. It never grows beyond `maxsize`.
- **Model loaded once, inference serialized**: the shared YOLO instance
  records its real load time. OpenCV's DNN net is not thread-safe, so
  `detect()` holds a lock; one inference runs at a time in a process.
- **Worker management and graceful shutdown**: fixed worker count
  (`NEURAL_JOB_WORKERS`, default 1). On shutdown the API stops live captures,
  joins RTSP threads with a 3 s bound (each releases its camera in `finally`),
  marks the job manager closed, cancels queued and running jobs, waits up to
  3 s, and shuts the executor down. On the next in-process startup the manager
  starts again with a fresh executor. A closed manager refuses new submits.
- **Memory cleanup**: finished jobs hold no frames; run records are capped at
  200 entries in a ring; live rows/previews belong to one session; model
  weights load once.

## Options left opt-in (and why)

- **Frame resizing**: the pipeline preprocessor already resizes every frame to
  `video.frame_width` (default 1280, auto-fit when `None`) and the detector
  resizes its own input to `input_size`. Changing these changes detection and
  zone coordinates and must be re-validated on labelled clips.
- **Model input size**: `NEURAL_YOLO_INPUT_SIZE=416` raises detector
  throughput by about 30 % on this VM (visible in the report table). Accuracy
  at 416 is NOT YET MEASURED, so the default stays 512.
- **Inference frequency**: `NEURAL_INFERENCE_STRIDE` (file runs) and
  `NEURAL_LIVE_INFERENCE_STRIDE` (live/RTSP) default to 1. A value N runs the
  model every Nth frame and uses colour/motion candidates on the others.
  Skipping inference loses detections, so it stays off until measured on
  labelled footage.
- **Batch inference**: not useful here. YOLOv4-tiny through this OpenCV DNN
  build processes one frame per call and the tracker updates per frame; a
  batch would add latency with no measured CPU gain.
- **Video decoding and database writes**: existing sequential decode and
  one-transaction-per-session save were already efficient (DB save under
  0.3 s for 300–420 frames), so they were left unchanged.

## CPU-only deployment

- Requirements: Python 3.10+, `requirements.txt` + `requirements-api.txt`
  (OpenCV headless, NumPy, SciPy, scikit-learn, pandas, FastAPI, Uvicorn).
- Model files in `models/`: `yolov4-tiny.cfg`, `yolov4-tiny.weights`,
  `coco.names`.
- No GPU needed. On the measured 2-core VM the detector gives about 13 FPS at
  input 512 and the colour engine about 22–26 FPS on 640×360 clips.
- Size the worker count to real cores: `NEURAL_JOB_WORKERS` (1 by default;
  2 gave 1.5× on small jobs here). Inference is serialized by the shared
  detector lock, so extra workers overlap decoding, tracking and persistence,
  not model calls.
- Set `NEURAL_MAX_QUEUED_JOBS`, `NEURAL_MAX_LIVE_SESSIONS` and
  `NEURAL_MAX_RTSP_SESSIONS` for the host's memory. Live sessions hold their
  own pipeline, rows and up to 240 preview frames each.

## GPU-capable deployment

- Needs an OpenCV build compiled with CUDA (`cv2.dnn.DNN_BACKEND_CUDA`,
  `cv2.cuda.getCudaEnabledDeviceCount() > 0`) and matching NVIDIA driver and
  CUDA runtime. The default `opencv-python-headless` wheel on PyPI is CPU-only;
  install an OpenCV CUDA build and keep the same Python API.
- Set `NEURAL_YOLO_TARGET=cuda` (or `gpu`). When CUDA is unavailable the
  detector stays on CPU and records `backend: "cpu"`; it never fails the run.
  `NEURAL_YOLO_TARGET=opencl` uses OpenCL when the build supports it.
- The model is loaded once per process onto the selected backend; inference
  still runs one frame at a time per process. For several GPUs run several API
  processes and put a shared rate limiter at the proxy (the login and API
  rate limiters are per process).
- GPU speed was **not measured** on this machine: it has no CUDA OpenCV.
  Re-run `scripts/benchmark_performance.py` on the GPU host; the report will
  show the real backend and numbers.

## Environment variables added

| Variable | Default | Purpose |
|---|---|---|
| `NEURAL_MAX_QUEUED_JOBS` | 8 | waiting-job limit before 429 `queue_full` |
| `NEURAL_MAX_LIVE_SESSIONS` | 4 | concurrent live webcam captures |
| `NEURAL_MAX_RTSP_SESSIONS` | 2 | concurrent RTSP captures |
| `NEURAL_INFERENCE_STRIDE` | 1 | file-run detector stride (opt-in) |
| `NEURAL_LIVE_INFERENCE_STRIDE` | 1 | live/RTSP detector stride (opt-in) |
| `NEURAL_YOLO_INPUT_SIZE` | config (512) | detector input size, multiple of 32 |
| `NEURAL_YOLO_TARGET` | cpu | `cpu`, `cuda`/`gpu`, `opencl` |

## Limits

- Counters are per process and in memory. Several workers need an external
  monitor or polling each process.
- CPU percent is relative to one core.
- The benchmark clips are synthetic; detector throughput is measured on
  frames from them, not on a production camera stream.
- The bounded frame queue is a building block and is unit-tested; current file,
  live and RTSP paths apply backpressure or process inline instead of queueing
  frames, so it is not in the default hot path.
