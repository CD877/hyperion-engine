import type {
  Reporter,
  FullConfig,
  FullResult,
  TestCase,
  TestResult,
} from "@playwright/test/reporter";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

/** No error text, request URL, headers, cookies, storage or attachments are serialized. */
export default class SanitizedReporter implements Reporter {
  private counts: Record<string, number> = {};
  onBegin(_config: FullConfig) {
    this.counts = {};
  }
  onTestEnd(_test: TestCase, result: TestResult) {
    this.counts[result.status] = (this.counts[result.status] ?? 0) + 1;
  }
  onEnd(result: FullResult) {
    const directory = resolve("artifacts/e2e");
    mkdirSync(directory, { recursive: true });
    writeFileSync(
      resolve(directory, "summary.json"),
      JSON.stringify(
        {
          syntheticProvider: true,
          status: result.status,
          counts: this.counts,
          durationMs: result.duration,
          trace: false,
          video: false,
          storageState: false,
        },
        null,
        2,
      ),
    );
  }
}
