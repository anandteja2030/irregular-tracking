# Stage 13 — Performance measurement report

Measured: 2026-12-15T05:27:11+00:00 on this machine.
Every value below was measured by `scripts/benchmark_performance.py`.
Nothing is estimated. Re-run the script on the deployment host for
numbers that apply to that host.

## Environment

- Platform: Linux-4.19.0-gvisor-x86_64-with-glibc2.39
- Python: 3.12.3
- OpenCV: 4.14.0 (CPU build; `NEURAL_YOLO_TARGET=cuda` used only when OpenCV has CUDA)
- CPU: unknown — 2 logical cores
- Process RSS at report time: 624.7 MiB

CPU percent is relative to one core (100 % = one full core).

## Model and detector

| Workload | Input | Model load ms | Inference FPS | ms/frame | CPU % | Peak RSS MiB |
|---|---|---|---|---|---|---|
| 640x360 frames | 512 | 25.8 | 12.74 | 78.5 | 138.5 | 517.1 |
| 640x360 frames | 416 | 16.3 | 16.52 | 60.5 | 140.5 | 517.1 |
| 1280x720 frames | 512 | 18.4 | 12.47 | 80.2 | 141.1 | 523.4 |
| 1280x720 frames | 416 | 6.3 | 18.34 | 54.5 | 152.9 | 523.4 |

The model is loaded once per process and shared. Inference runs one
frame at a time behind a lock because OpenCV's DNN net is not thread-safe.

## File analysis (end to end)

| Clip | Frames | Process FPS | ms/frame | End-to-end s | DB save s | Peaks tracks | CPU % | Peak RSS MiB |
|---|---|---|---|---|---|---|---|---|
| normal_traffic.mp4 | 300 | 26.02 | 38.4 | 11.809 | 0.221 | 2 | 122.4 | 576.7 |
| anomaly_clip.mp4 | 420 | 22.58 | 44.3 | 18.96 | 0.267 | 3 | 112.1 | 616.2 |

The bundled clips are synthetic colour-shape samples, so they use the
colour/contour engine rather than the COCO model. The detector table
above is the real model cost.

## Bounded job queue

| Workload | Submitted | Accepted | Refused (queue full) | Completed | Failed | Wall s | Jobs/s |
|---|---|---|---|---|---|---|---|
| jobs workers=1 queue=4 | 10 | 5 | 5 | 5 | 0 | 0.969 | 5.16 |
| jobs workers=2 queue=4 | 10 | 6 | 4 | 6 | 0 | 0.776 | 7.74 |

## Bounded frame queue

- maxsize=3, 1000 puts with no consumer: enqueued=1000, dropped=997, depth=3, peak depth=3, time=0.89 ms.
- The queue never grows beyond `maxsize`; the oldest frame is dropped.

## HTTP latency (live server)

Server: http://127.0.0.1:3000 — 

| Endpoint | Status | Mean ms | p50 ms | p95 ms | Max ms |
|---|---|---|---|---|---|
| /health | 200 | 5.0 | 1.7 | 32.3 | 34.3 |
| /api/v1/auth/status | 200 | 5.5 | 4.0 | 5.1 | 38.1 |
| /api/v1/sessions | 200 | 13.0 | 10.6 | 27.0 | 45.0 |
| /api/v1/performance | 200 | 8.4 | 6.8 | 23.5 | 26.9 |
| /api/v1/cameras | 200 | 10.1 | 8.1 | 25.8 | 30.9 |
| /api/v1/system | 200 | 31.5 | 27.6 | 43.5 | 77.3 |

Authenticated requests: True.

## Optimisation decisions (measure first)

| Option | Decision | Evidence |
|---|---|---|
| Model input size | Opt-in: `NEURAL_YOLO_INPUT_SIZE=416` | The detector table shows higher FPS at a lower input; accuracy at 416 is NOT YET MEASURED on labelled footage, so the default stays 512. |
| Frame resizing | Not applied to the pipeline frame | The detector already resizes its own input (`blobFromImage`); resizing the frame would shrink overlay, zone and preview coordinates. |
| Inference frequency | Opt-in: `NEURAL_INFERENCE_STRIDE` / `NEURAL_LIVE_INFERENCE_STRIDE` (default 1) | Skipping model frames raises speed only by losing detections; it is never on by default. |
| Bounded job queue | Applied | `NEURAL_MAX_QUEUED_JOBS` (default 8); extra jobs get HTTP 429 `queue_full` instead of growing memory. |
| Bounded live/RTSP sessions | Applied (existing caps, now env-tunable) | `NEURAL_MAX_LIVE_SESSIONS` (4), `NEURAL_MAX_RTSP_SESSIONS` (2). |
| Batch inference | Not useful for this pipeline | OpenCV DNN YOLOv4-tiny here handles one frame per call and the tracker updates per frame; a batch would add latency without a measured CPU gain. |
| Worker management | Applied | Fixed-size `ThreadPoolExecutor` (`NEURAL_JOB_WORKERS`, default 1); graceful shutdown cancels and waits. |
| Memory cleanup | Applied (existing caps) | Preview buffers are capped at 240 frames, live rows/previews are per session, finished jobs hold no frames, the model is loaded once. |
| Video decoding | Existing sequential read | Frames are decoded in order with no queue; no frame backlog can build up in a file run. |
| Database writes | Existing single transaction | `save_session_to_db` writes one transaction per session; the DB save time is in the table above. |
