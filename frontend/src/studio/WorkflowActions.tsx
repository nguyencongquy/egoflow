import { workflow } from "./editorState";

export function WorkflowActions() {
  const view = workflow.useSnapshot();
  if (!view) return null;
  const { status, reviewer, execute, askReason } = view;
  function submit() {
    if (
      confirm(
        "Đã kiểm tra các hộp và đoạn dự đoán? Gửi cảnh cho người duyệt sẽ khóa chỉnh sửa đến khi có yêu cầu sửa.",
      )
    )
      execute("submit_qa");
  }
  const primary = "btn btn-sm btn-primary";
  if (status === "todo" || status === "pre_labeled")
    return (
      <button type="button" className={primary} onClick={() => execute("claim")}>
        Nhận cảnh
      </button>
    );
  if (status === "in_labeling" || status === "rework")
    return (
      <>
        {status === "in_labeling" && (
          <button type="button" className="btn btn-sm" onClick={() => execute("unclaim")}>
            Trả cảnh
          </button>
        )}
        <button type="button" className={primary} onClick={submit}>
          {status === "rework" ? "Gửi lại" : "Gửi kiểm tra"}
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
          onClick={() => askReason("request_rework", "Request Rework", "Reason for rework")}
        >
          Request Rework
        </button>
        <button type="button" className={primary} onClick={() => execute("approve")}>
          Approve Scene
        </button>
      </>
    );
  if (status === "approved" || status === "exported")
    return (
      <button
        type="button"
        className="btn btn-sm"
        onClick={() => askReason("reopen", "Reopen Scene", "Reason for reopening")}
      >
        Reopen
      </button>
    );
  return null;
}
