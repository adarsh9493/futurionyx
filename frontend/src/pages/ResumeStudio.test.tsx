import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ResumeStudio from "./ResumeStudio";

vi.mock("./MasterResumeStudio", () => ({
  default: () => <div data-testid="master-studio">MasterResumeStudio</div>,
}));
vi.mock("./TailorResumeStudio", () => ({
  default: () => <div data-testid="tailor-studio">TailorResumeStudio</div>,
}));

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ResumeStudio />
    </MemoryRouter>
  );
}

describe("ResumeStudio workflow separation", () => {
  it("defaults to the career-targeted master-resume workflow", () => {
    renderAt("/studio");
    expect(screen.getByTestId("master-studio")).toBeTruthy();
    expect(screen.queryByTestId("tailor-studio")).toBeNull();
    expect(screen.getByRole("tab", { name: /Career-Targeted Master Resume/i }).getAttribute("aria-selected")).toBe("true");
  });

  it("opens the existing tailoring workflow for legacy job/target query params", () => {
    renderAt("/studio?job=job-123");
    expect(screen.getByTestId("tailor-studio")).toBeTruthy();
    expect(screen.queryByTestId("master-studio")).toBeNull();
  });

  it("switches tabs explicitly between master and tailoring workflows", () => {
    renderAt("/studio?mode=master");
    fireEvent.click(screen.getByRole("tab", { name: /Job \/ Role Tailoring/i }));
    expect(screen.getByTestId("tailor-studio")).toBeTruthy();
    expect(screen.queryByTestId("master-studio")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: /Career-Targeted Master Resume/i }));
    expect(screen.getByTestId("master-studio")).toBeTruthy();
  });
});
