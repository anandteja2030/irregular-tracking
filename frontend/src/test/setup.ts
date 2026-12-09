import { afterEach, vi } from "vitest";
import { cleanup, configure } from "@testing-library/react";

// Async UI assertions wait for real state, not for a fixed sleep. The default
// 1 s is tight when the full suite runs in parallel on a shared CPU, and a
// slow render then looks like a failure. 5 s changes no assertion.
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
