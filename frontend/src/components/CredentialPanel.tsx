import { useState, type FormEvent } from "react";

import type { Credential, CredentialSaveInput } from "../types";

interface Props {
  credentials: Credential[];
  loading: boolean;
  busy: boolean;
  error: string | null;
  onSave: (input: CredentialSaveInput) => Promise<boolean>;
  onDelete: (credential: Credential) => Promise<void>;
  onRefresh: () => void;
}

export function CredentialPanel({
  credentials,
  loading,
  busy,
  error,
  onSave,
  onDelete,
  onRefresh,
}: Props) {
  const [provider, setProvider] = useState("deepseek");
  const [profile, setProfile] = useState("default");
  const [displayName, setDisplayName] = useState("");
  const [secret, setSecret] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!secret.trim()) {
      setFormError("请输入密钥。");
      return;
    }
    setFormError(null);
    const saved = await onSave({
      provider: provider.trim().toLowerCase(),
      profile: profile.trim().toLowerCase(),
      display_name: displayName.trim() || null,
      key: secret,
    });
    setSecret("");
    if (saved) {
      setDisplayName("");
    }
  }

  return (
    <section className="credential-section" aria-labelledby="credentials-heading">
      <div className="section-head">
        <h2 id="credentials-heading">模型凭证</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? "读取中" : "刷新"}
        </button>
      </div>
      <p className="hint">
        密钥只写入操作系统凭证库（Windows Credential Manager / Ubuntu Secret
        Service）。这里只显示掩码与指纹，保存后不会回传密钥。
      </p>

      <form className="stack credential-form" onSubmit={handleSubmit}>
        <div className="field-row">
          <label>
            Provider
            <input
              name="provider"
              value={provider}
              onChange={(event) => setProvider(event.target.value)}
              maxLength={64}
              disabled={busy}
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          <label>
            Profile
            <input
              name="profile"
              value={profile}
              onChange={(event) => setProfile(event.target.value)}
              maxLength={64}
              disabled={busy}
              autoComplete="off"
              spellCheck={false}
            />
          </label>
        </div>
        <label>
          显示名（可选）
          <input
            name="displayName"
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            maxLength={100}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：DeepSeek 主账号"
          />
        </label>
        <label>
          密钥
          <input
            name="secret"
            type="password"
            value={secret}
            onChange={(event) => setSecret(event.target.value)}
            minLength={8}
            maxLength={4096}
            disabled={busy}
            autoComplete="off"
            spellCheck={false}
            placeholder="由你在本机输入，不进入聊天"
          />
        </label>
        {formError ? (
          <p className="inline-error" role="alert">
            {formError}
          </p>
        ) : null}
        <button type="submit" className="primary" disabled={busy || !secret.trim()}>
          {busy ? "保存中…" : "保存到系统凭证库"}
        </button>
      </form>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading && credentials.length === 0 ? (
        <p className="muted">正在读取凭证…</p>
      ) : credentials.length === 0 ? (
        <p className="muted">尚未保存凭证。</p>
      ) : (
        <ul className="credential-list" aria-label="已保存凭证">
          {credentials.map((credential) => (
            <li key={`${credential.provider}:${credential.profile}`}>
              <div className="credential-main">
                <span className="credential-name">{credential.display_name}</span>
                <span className="credential-id">
                  {credential.provider}:{credential.profile}
                </span>
              </div>
              <div className="credential-meta">
                <span>{credential.masked}</span>
                <span className="mono">sha256:{credential.fingerprint}</span>
              </div>
              <button
                type="button"
                className="danger compact"
                onClick={() => void onDelete(credential)}
                disabled={busy}
                aria-label={`删除 ${credential.provider}:${credential.profile}`}
              >
                删除
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
