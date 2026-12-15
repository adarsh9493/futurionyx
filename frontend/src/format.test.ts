import { describe, expect, it, vi, afterEach } from "vitest";
import { formatDate, initials, pct, sourceLabel, timeAgo, titleCase } from "./format";

describe("format helpers", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("formats relative time across minutes, hours, days and older dates", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-06-15T12:00:00Z"));
    expect(timeAgo(null)).toBe("");
    expect(timeAgo("not-a-date")).toBe("");
    expect(timeAgo("2026-06-15T11:59:40Z")).toBe("just now");
    expect(timeAgo("2026-06-15T11:45:00Z")).toBe("15m ago");
    expect(timeAgo("2026-06-15T09:00:00Z")).toBe("3h ago");
    expect(timeAgo("2026-06-12T12:00:00Z")).toBe("3d ago");
    expect(timeAgo("2025-01-10T12:00:00Z")).toMatch(/2025/);
  });

  it("formats dates and falls back to the raw value when unparseable", () => {
    expect(formatDate(null)).toBe("");
    expect(formatDate("2026-03-04T12:00:00Z")).toMatch(/2026/);
    expect(formatDate("soon")).toBe("soon");
  });

  it("derives initials from names", () => {
    expect(initials("")).toBe("F");
    expect(initials(null)).toBe("F");
    expect(initials("jordan")).toBe("J");
    expect(initials("Jordan Avery")).toBe("JA");
    expect(initials("  Mary   Jane   Watson ")).toBe("MW");
  });

  it("humanises snake_case values", () => {
    expect(titleCase("clinical_nurse_coordinator")).toBe("Clinical Nurse Coordinator");
    expect(titleCase("")).toBe("");
  });

  it("formats percentages defensively", () => {
    expect(pct(null)).toBe("—");
    expect(pct(undefined)).toBe("—");
    expect(pct(Number.NaN)).toBe("—");
    expect(pct(93.4)).toBe("93%");
    expect(pct(80.44, 1)).toBe("80.4%");
    expect(pct(0)).toBe("0%");
  });

  it("maps source types to readable labels", () => {
    expect(sourceLabel("curated_reference")).toBe("Curated reference");
    expect(sourceLabel("ai_generated")).toBe("AI-generated");
    expect(sourceLabel("deterministic_builtin")).toBe("Built-in deterministic");
    expect(sourceLabel("manual")).toBe("Manual");
    expect(sourceLabel("research")).toBe("Live job board");
    expect(sourceLabel("custom_source")).toBe("custom_source");
    expect(sourceLabel(null)).toBe("");
  });
});
