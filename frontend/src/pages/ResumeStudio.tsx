import { Sparkles, Target } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { cx } from "../ui";
import MasterResumeStudio from "./MasterResumeStudio";
import TailorResumeStudio from "./TailorResumeStudio";

type StudioMode = "master" | "tailor";

/**
 * Resume Studio hosts two separate workflows:
 *  - Career-Targeted Master Resume: improve the comprehensive master resume for a career direction
 *    (never a single job description) and upload/manage iterative master versions.
 *  - Job / Role Tailoring: existing job-specific and role/industry change-set workflow.
 */
export default function ResumeStudio() {
  const [params, setParams] = useSearchParams();
  const explicitMode = params.get("mode");
  const hasTailorParams = Boolean(
    params.get("target") || params.get("job") || params.get("set") || params.get("industry") || params.get("role")
  );
  const mode: StudioMode = explicitMode === "tailor" || (explicitMode !== "master" && hasTailorParams) ? "tailor" : "master";

  const switchMode = (next: StudioMode) => {
    const nextParams = new URLSearchParams();
    nextParams.set("mode", next);
    setParams(nextParams);
  };

  return (
    <div className="stack-lg">
      <div className="row between" style={{ alignItems: "center" }}>
        <div className="tabs" role="tablist" aria-label="Resume Studio workflow">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "master"}
            className={cx("tab", mode === "master" && "active")}
            onClick={() => switchMode("master")}
          >
            <Sparkles /> Career-Targeted Master Resume
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "tailor"}
            className={cx("tab", mode === "tailor" && "active")}
            onClick={() => switchMode("tailor")}
          >
            <Target /> Job / Role Tailoring
          </button>
        </div>
        <span className="tiny faint">Two separate workflows — master-resume improvements never require a job description.</span>
      </div>
      {mode === "master" ? <MasterResumeStudio /> : <TailorResumeStudio />}
    </div>
  );
}
