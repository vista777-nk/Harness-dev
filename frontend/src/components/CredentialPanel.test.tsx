import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CredentialPanel } from "../components/CredentialPanel";
import type { Credential } from "../types";

const SYNTHETIC_KEY = "synthetic-ui-key-0001";

const CREDENTIAL: Credential = {
  provider: "deepseek",
  profile: "default",
  display_name: "DeepSeek 主账号",
  masked: "****0001",
  fingerprint: "abc123def456",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

describe("CredentialPanel", () => {
  it("saves a key without rendering it and clears the input", async () => {
    const onSave = vi.fn().mockResolvedValue(true);
    const onDelete = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();

    render(
      <CredentialPanel
        credentials={[CREDENTIAL]}
        loading={false}
        busy={false}
        error={null}
        onSave={onSave}
        onDelete={onDelete}
        onRefresh={vi.fn()}
      />,
    );

    expect(screen.getByText("****0001")).toBeInTheDocument();
    expect(screen.getByText("sha256:abc123def456")).toBeInTheDocument();

    const secretInput = screen.getByLabelText("密钥");
    await user.type(secretInput, SYNTHETIC_KEY);
    await user.click(
      screen.getByRole("button", { name: "保存到系统凭证库" }),
    );

    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith({
        provider: "deepseek",
        profile: "default",
        display_name: null,
        key: SYNTHETIC_KEY,
      }),
    );
    await waitFor(() => expect(secretInput).toHaveValue(""));
    expect(screen.queryByText(SYNTHETIC_KEY)).not.toBeInTheDocument();
  });

  it("deletes a saved credential and shows backend errors", async () => {
    const onDelete = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();

    render(
      <CredentialPanel
        credentials={[CREDENTIAL]}
        loading={false}
        busy={false}
        error="未找到可用的操作系统凭证库。"
        onSave={vi.fn().mockResolvedValue(false)}
        onDelete={onDelete}
        onRefresh={vi.fn()}
      />,
    );

    expect(
      screen.getByText("未找到可用的操作系统凭证库。"),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "删除 deepseek:default" }),
    );
    expect(onDelete).toHaveBeenCalledWith(CREDENTIAL);
  });
});
