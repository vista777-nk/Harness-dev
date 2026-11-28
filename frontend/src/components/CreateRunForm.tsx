import { useState, type FormEvent } from "react";

import type { RunCreateInput } from "../types";

interface Props {
  busy: boolean;
  onCreate: (input: RunCreateInput) => Promise<boolean>;
}

export function CreateRunForm({ busy, onCreate }: Props) {
  const [title, setTitle] = useState("");
  const [project, setProject] = useState("");
  const [model, setModel] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTitle = title.trim();
    if (!trimmedTitle) return;

    const created = await onCreate({
      title: trimmedTitle,
      project: project.trim() || null,
      model: model.trim() || null,
    });
    if (created) {
      setTitle("");
      setProject("");
      setModel("");
    }
  }

  return (
    <section aria-labelledby="create-run-heading">
      <h2 id="create-run-heading">新建任务</h2>
      <form className="stack" onSubmit={handleSubmit}>
        <label>
          标题
          <input
            name="title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            required
            maxLength={200}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：实验作业2 · 基线复跑"
          />
        </label>
        <label>
          项目
          <input
            name="project"
            value={project}
            onChange={(event) => setProject(event.target.value)}
            maxLength={500}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：University studies/机器学习/实验作业2"
          />
        </label>
        <label>
          模型
          <input
            name="model"
            value={model}
            onChange={(event) => setModel(event.target.value)}
            maxLength={200}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：deepseek-chat（可留空）"
          />
        </label>
        <button type="submit" className="primary" disabled={busy || !title.trim()}>
          {busy ? "登记中…" : "登记任务"}
        </button>
      </form>
    </section>
  );
}
