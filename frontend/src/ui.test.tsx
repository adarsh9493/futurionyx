import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import {
  Badge,
  Button,
  Callout,
  Card,
  ChipsInput,
  DiffText,
  EmptyState,
  ErrorBanner,
  Field,
  Modal,
  ProgressBar,
  ScoreRing,
  Tabs,
  ToastProvider,
  cx,
  diffWords,
  toneForScore,
  useToast,
} from "./ui";

describe("design system primitives", () => {
  it("cx joins truthy class names", () => {
    expect(cx("btn", false, undefined, null, "btn-primary", "")).toBe("btn btn-primary");
  });

  it("Button defaults to type=button and shows a busy state while loading", () => {
    const { container } = render(<Button loading>Saving</Button>);
    const btn = container.querySelector("button")!;
    expect(btn.getAttribute("type")).toBe("button");
    expect(btn.disabled).toBe(true);
    expect(btn.getAttribute("aria-busy")).toBe("true");
    expect(btn.querySelector(".spinner.light")).toBeTruthy();
  });

  it("Button forwards clicks and variant classes when enabled", () => {
    const onClick = vi.fn();
    render(<Button variant="primary" size="sm" onClick={onClick}>Run</Button>);
    const btn = screen.getByRole("button", { name: "Run" });
    expect(btn.className).toContain("btn-primary");
    expect(btn.className).toContain("btn-sm");
    fireEvent.click(btn);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("Badge applies tone and optional dot classes", () => {
    const { container } = render(<Badge tone="green" dot>Strong match</Badge>);
    const badge = container.querySelector(".badge")!;
    expect(badge.className).toContain("badge-green");
    expect(badge.className).toContain("badge-dot");
  });

  it("ProgressBar clamps values and exposes progressbar semantics", () => {
    const { container, rerender } = render(<ProgressBar value={140} tone="green" />);
    const bar = container.querySelector('[role="progressbar"]')!;
    expect(bar.getAttribute("aria-valuenow")).toBe("100");
    expect((bar.firstElementChild as HTMLElement).style.width).toBe("100%");
    rerender(<ProgressBar value={-5} />);
    expect(container.querySelector('[role="progressbar"]')!.getAttribute("aria-valuenow")).toBe("0");
  });

  it("ScoreRing describes its value to assistive tech and handles missing data", () => {
    const { container, rerender } = render(<ScoreRing score={82.4} label="Quality" />);
    expect(container.querySelector(".score-ring")!.getAttribute("aria-label")).toBe("Quality: 82.4 out of 100");
    rerender(<ScoreRing score={null} label="Quality" />);
    expect(container.querySelector(".score-ring")!.getAttribute("aria-label")).toBe("Quality: not available");
  });

  it("toneForScore maps thresholds to semantic tones", () => {
    expect(toneForScore(null)).toBe("slate");
    expect(toneForScore(80)).toBe("green");
    expect(toneForScore(79.9)).toBe("teal");
    expect(toneForScore(65)).toBe("teal");
    expect(toneForScore(50)).toBe("amber");
    expect(toneForScore(49.9)).toBe("rose");
  });

  it("Field prefers the error message over the hint", () => {
    const { rerender } = render(<Field label="Email" hint="We never share it" optional><input /></Field>);
    expect(screen.getByText("We never share it")).toBeTruthy();
    expect(screen.getByText("optional")).toBeTruthy();
    rerender(<Field label="Email" hint="We never share it" error="Enter a valid email"><input /></Field>);
    expect(screen.queryByText("We never share it")).toBeNull();
    expect(screen.getByText("Enter a valid email")).toBeTruthy();
  });

  it("Callout renders one semantic icon and its content", () => {
    const { container } = render(<Callout kind="danger">Something went wrong</Callout>);
    const callout = container.querySelector(".callout-danger")!;
    expect(callout.querySelectorAll("svg").length).toBe(1);
    expect(callout.textContent).toContain("Something went wrong");
  });

  it("EmptyState and ErrorBanner expose their actions", () => {
    const onRetry = vi.fn();
    render(
      <>
        <EmptyState title="Nothing here" description="Add something" action={<button type="button">Add</button>} />
        <ErrorBanner message="Could not load" onRetry={onRetry} />
      </>
    );
    expect(screen.getByText("Nothing here")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("alert").textContent).toContain("Could not load");
  });

  it("Card applies padding by default and can opt out", () => {
    const { container, rerender } = render(<Card>Content</Card>);
    expect(container.firstElementChild!.className).toContain("card-pad");
    rerender(<Card pad={false} className="surface-accent">Content</Card>);
    expect(container.firstElementChild!.className).not.toContain("card-pad");
    expect(container.firstElementChild!.className).toContain("surface-accent");
  });

  it("Tabs reports selection and invokes onChange", () => {
    const onChange = vi.fn();
    render(<Tabs tabs={[{ id: "overview", label: "Overview" }, { id: "quality", label: "Quality", count: 3 }]} active="overview" onChange={onChange} />);
    expect(screen.getByRole("tab", { name: /Overview/ }).getAttribute("aria-selected")).toBe("true");
    fireEvent.click(screen.getByRole("tab", { name: /Quality/ }));
    expect(onChange).toHaveBeenCalledWith("quality");
  });

  it("Modal is labelled, closes with Escape, backdrop click, and restores body scroll", () => {
    const onClose = vi.fn();
    const { rerender } = render(<Modal open title="Delete data?" onClose={onClose} footer={<button type="button">Confirm</button>}>Body</Modal>);
    const dialog = screen.getByRole("dialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    const titleId = dialog.getAttribute("aria-labelledby")!;
    expect(document.getElementById(titleId)!.textContent).toBe("Delete data?");
    expect(document.body.style.overflow).toBe("hidden");

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.mouseDown(dialog);
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.mouseDown(dialog.parentElement!);
    expect(onClose).toHaveBeenCalledTimes(2);

    rerender(<Modal open={false} title="Delete data?" onClose={onClose}>Body</Modal>);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.body.style.overflow).not.toBe("hidden");
  });

  it("ChipsInput adds unique chips on Enter, splits commas and removes chips", () => {
    function Harness() {
      const [values, setValues] = useState(["Epic"]);
      return <ChipsInput values={values} onChange={setValues} />;
    }
    render(<Harness />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "epic" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.queryByRole("button", { name: "Remove epic" })).toBeNull();
    fireEvent.change(input, { target: { value: "Triage, Wound care" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByRole("button", { name: "Remove Triage" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove Wound care" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Remove Epic" }));
    expect(screen.queryByRole("button", { name: "Remove Epic" })).toBeNull();
  });

  it("diffWords marks unchanged, added and removed words, and DiffText renders them", () => {
    const parts = diffWords("Led bedside care", "Led safe bedside care");
    expect(parts.filter((p) => p.type === "same").map((p) => p.text).join("")).toContain("Led");
    expect(parts.filter((p) => p.type === "add").map((p) => p.text).join("").trim()).toBe("safe");
    expect(diffWords("", "")).toEqual([]);

    const removed = diffWords("old wording", "new wording");
    expect(removed.some((p) => p.type === "del" && p.text.includes("old"))).toBe(true);
    expect(removed.some((p) => p.type === "add" && p.text.includes("new"))).toBe(true);

    const { container } = render(<DiffText original="old wording" proposed="new wording" />);
    expect(container.querySelector(".diff-del")!.textContent).toContain("old");
    expect(container.querySelector(".diff-add")!.textContent).toContain("new");
  });

  it("ToastProvider announces success and error toasts with live-region roles", () => {
    function Trigger() {
      const { toast } = useToast();
      return (
        <>
          <button type="button" onClick={() => toast("Profile saved.", "success")}>Save</button>
          <button type="button" onClick={() => toast("Could not save.", "error")}>Fail</button>
        </>
      );
    }
    render(<ToastProvider><Trigger /></ToastProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByRole("status").textContent).toContain("Profile saved.");
    fireEvent.click(screen.getByRole("button", { name: "Fail" }));
    const alerts = screen.getAllByRole("alert");
    expect(alerts.some((a) => a.textContent?.includes("Could not save."))).toBe(true);
  });
});
