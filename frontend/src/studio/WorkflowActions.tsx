import { confirmAction } from "./dialogActions";
import { workflow } from "./editorState";

export function WorkflowActions() {
  const view = workflow.useSnapshot();
  if (!view) return null;
  const { status, reviewer, execute, askReason } = view;
  async function submit() {
    if (await confirmAction("Gửi cảnh để kiểm tra?",
      "Hãy kiểm tra các hộp và đoạn dự đoán. Sau khi gửi, cảnh sẽ bị khóa cho đến khi có yêu cầu sửa.",
      status === "rework" ? "Gửi lại" : "Gửi kiểm tra")) execute("submit_qa");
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
          onClick={() => askReason("request_rework", "Yêu cầu sửa", "Lý do yêu cầu sửa")}
        >
          Yêu cầu sửa
        </button>
        <button type="button" className={primary} onClick={() => execute("approve")}>
          Duyệt cảnh
        </button>
      </>
    );
  if (status === "approved" || status === "exported")
    return (
      <button
        type="button"
        className="btn btn-sm"
        onClick={() => askReason("reopen", "Mở lại cảnh", "Lý do mở lại")}
      >
        Mở lại
      </button>
    );
  return null;
}
