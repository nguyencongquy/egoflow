import { confirmAction } from "./dialogActions";
import { workflow } from "./editorState";

export function WorkflowActions() {
  const view = workflow.useSnapshot();
  if (!view) return null;
  const { status, reviewer, execute, askReason } = view;
  async function submit() {
    if (await confirmAction("Submit scene for review?",
      "Check the boxes and predicted segments. Submission locks the scene until changes are requested.",
      status === "rework" ? "Resubmit" : "Submit for review")) execute("submit_qa");
  }
  const primary = "btn btn-sm btn-primary";
  if (status === "todo" || status === "pre_labeled")
    return (
      <button type="button" className={primary} onClick={() => execute("claim")}>
        Claim scene
      </button>
    );
  if (status === "in_labeling" || status === "rework")
    return (
      <>
        {status === "in_labeling" && (
          <button type="button" className="btn btn-sm" onClick={() => execute("unclaim")}>
            Release scene
          </button>
        )}
        <button type="button" className={primary} onClick={submit}>
          {status === "rework" ? "Resubmit" : "Submit for review"}
        </button>
      </>
    );
  if (!reviewer) return null;
  if (status === "in_qa")
    return (
      <>
        <button
          type="button"
          className="btn btn-sm btn-danger"
          onClick={() => askReason("request_rework", "Request changes", "Reason for requesting changes")}
        >
          Request changes
        </button>
        <button type="button" className={primary} onClick={() => execute("approve")}>
          Approve scene
        </button>
      </>
    );
  if (status === "approved" || status === "exported")
    return (
      <button
        type="button"
        className="btn btn-sm"
        onClick={() => askReason("reopen", "Reopen scene", "Reason for reopening")}
      >
        Reopen
      </button>
    );
  return null;
}
