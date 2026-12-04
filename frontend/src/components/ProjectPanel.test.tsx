import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectPanel } from "./ProjectPanel";

function jsonResponse(body: unknown, status = 200): Response {
  const text = JSON.stringify(body);
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 200 ? "OK" : "ERROR",
    headers: { get: () => "application/json" },
    json: async () => JSON.parse(text) as unknown,
    text: async () => text,
  } as unknown as Response;
}

function renderPanel() {
  return render(
    <ProjectPanel
      projects={[]}
      loading={false}
      error={null}
      busy={false}
      onCreate={vi.fn(async () => true)}
      onRefresh={vi.fn()}
    />,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("ProjectPanel", () => {
  it("fills the root and an empty name from the native picker", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        path: "F:\\linux\\Documents\\实验",
        cancelled: false,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    renderPanel();
    await user.click(screen.getByRole("button", { name: "浏览…" }));

    expect(
      screen.getByPlaceholderText("例如：F:\\linux\\Documents\\实验"),
    ).toHaveValue("F:\\linux\\Documents\\实验");
    expect(screen.getByPlaceholderText("例如：实验作业2")).toHaveValue("实验");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/system/pick-directory",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("keeps a typed name when the picker returns a directory", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          path: "F:\\linux\\Documents\\实验",
          cancelled: false,
        }),
      ),
    );
    const user = userEvent.setup();

    renderPanel();
    await user.type(screen.getByPlaceholderText("例如：实验作业2"), "我的项目");
    await user.click(screen.getByRole("button", { name: "浏览…" }));

    expect(screen.getByPlaceholderText("例如：实验作业2")).toHaveValue("我的项目");
  });

  it("leaves the form unchanged when the picker is cancelled", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ path: "", cancelled: true })),
    );
    const user = userEvent.setup();

    renderPanel();
    await user.click(screen.getByRole("button", { name: "浏览…" }));

    expect(
      screen.getByPlaceholderText("例如：F:\\linux\\Documents\\实验"),
    ).toHaveValue("");
    expect(screen.getByPlaceholderText("例如：实验作业2")).toHaveValue("");
  });

  it("shows the picker error without hiding the form", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          { detail: "当前环境无法打开原生目录选择窗口，请手动输入绝对路径。" },
          501,
        ),
      ),
    );
    const user = userEvent.setup();

    renderPanel();
    await user.click(screen.getByRole("button", { name: "浏览…" }));

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent("当前环境无法打开原生目录选择窗口");
    expect(screen.getByPlaceholderText("例如：实验作业2")).toBeInTheDocument();
  });
});
