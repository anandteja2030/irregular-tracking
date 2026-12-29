# Benchmark source values

Source of every performance value: `docs/PERFORMANCE_REPORT.md`, measured
2026-12-15T05:27:11+00:00 with `scripts/benchmark_performance.py`.
Machine-generated copies: `benchmark_yolo.csv`, `benchmark_video.csv`,
`benchmark_http.csv`, `experiment_values.json`.

## Environment

- Platform: Linux-4.19.0-gvisor-x86_64-with-glibc2.39
- Python: 3.12.3
- OpenCV: 4.14.0 (CPU build)
- CPU: unknown model, 2 logical cores
- Process RSS at report time: 624.7 MiB
- CPU percent is relative to one full core.

## YOLOv4-tiny inference (COCO pretrained, OpenCV DNN, CPU)

| Frame size | Input | Model load ms | Inference FPS | ms/frame | CPU % | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|
| 640x360 | 512 | 25.8 | 12.74 | 78.5 | 138.5 | 517.1 |
| 640x360 | 416 | 16.3 | 16.52 | 60.5 | 140.5 | 517.1 |
| 1280x720 | 512 | 18.4 | 12.47 | 80.2 | 141.1 | 523.4 |
| 1280x720 | 416 | 6.3 | 18.34 | 54.5 | 152.9 | 523.4 |

Accuracy at 416 input is NOT YET MEASURED. The default remains 512.

## Recorded synthetic video (colour/contour route, end to end)

| Clip | Frames | Process FPS | ms/frame | End-to-end s | DB save s | Peak tracks | CPU % | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| normal_traffic.mp4 | 300 | 26.02 | 38.4 | 11.809 | 0.221 | 2 | 122.4 | 576.7 |
| anomaly_clip.mp4 | 420 | 22.58 | 44.3 | 18.960 | 0.267 | 3 | 112.1 | 616.2 |

The two clips use HSV colour and contour detection, not YOLO.

## HTTP latency (live local server, authenticated)

| Endpoint | Status | Mean ms | p50 ms | p95 ms | Max ms |
|---|---:|---:|---:|---:|---:|
| /health | 200 | 5.0 | 1.7 | 32.3 | 34.3 |
| /api/v1/auth/status | 200 | 5.5 | 4.0 | 5.1 | 38.1 |
| /api/v1/sessions | 200 | 13.0 | 10.6 | 27.0 | 45.0 |
| /api/v1/performance | 200 | 8.4 | 6.8 | 23.5 | 26.9 |
| /api/v1/cameras | 200 | 10.1 | 8.1 | 25.8 | 30.9 |
| /api/v1/system | 200 | 31.5 | 27.6 | 43.5 | 77.3 |

## Software verification values

Source: `docs/FINAL_QA_REPORT.md` (2026-12-15).

- Backend: 477 passed, 0 failed, 1 warning, 130.24 s, 38 test modules.
- Frontend: 31 files, 212 tests passed; type check exit 0; production build succeeded.
- Local production deployment verification: 22 passed, 0 failed.
- Session persistence after restart: 10 passed, 0 failed.

These are software verification values, not model accuracy values.
