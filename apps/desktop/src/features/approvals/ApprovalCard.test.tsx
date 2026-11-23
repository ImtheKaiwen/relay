import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApprovalCard } from "./ApprovalCard";

const approval = {
  approval_id: "apr-1",
  call_id: "call-1",
  action: "tasks.add",
  target: { title: "<img src=x onerror=alert(1)>" },
  params_hash: "b".repeat(64),
  expires_at: new Date(Date.now() + 60_000).toISOString(),
  prompt_key: "approval.tasks_add",
  scope: "once" as const,
};

describe("ApprovalCard", () => {
  it("renders the target as inert text and sends the bound params hash", async () => {
    const onDecide = vi.fn().mockResolvedValue(null);
    render(<ApprovalCard approval={approval} onDecide={onDecide} />);
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Yalnız bu kez izin ver" }));
    expect(onDecide).toHaveBeenCalledWith(approval, "approve");
    // No optimistic success: buttons stay disabled, a pending note is shown.
    expect(screen.getByText("Karar gönderildi, sonuç bekleniyor…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yalnız bu kez izin ver" })).toBeDisabled();
  });

  it("focuses deny by default and treats Escape as deny", async () => {
    const onDecide = vi.fn().mockResolvedValue(null);
    render(<ApprovalCard approval={approval} onDecide={onDecide} />);
    expect(screen.getByRole("button", { name: "Reddet" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(onDecide).toHaveBeenCalledWith(approval, "deny");
  });

  it("re-enables after a refused decision and shows a safe error", async () => {
    const onDecide = vi.fn().mockResolvedValue("APPROVAL_BINDING_MISMATCH");
    render(<ApprovalCard approval={approval} onDecide={onDecide} />);
    await userEvent.click(screen.getByRole("button", { name: "Yalnız bu kez izin ver" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("İzin bu isteğe ait değil");
    expect(screen.getByRole("button", { name: "Yalnız bu kez izin ver" })).toBeEnabled();
  });

  it("cannot approve once expired", () => {
    render(
      <ApprovalCard
        approval={{ ...approval, expires_at: new Date(Date.now() - 1000).toISOString() }}
        onDecide={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "Yalnız bu kez izin ver" })).toBeDisabled();
  });
});
