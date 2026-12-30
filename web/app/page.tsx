"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import ReactMarkdown from "react-markdown";

export type UserProfile = {
  id: string;
  name: string;
  email: string;
  role: string;
  department: string;
  avatar: string;
};

function formatContent(raw: string): string {
  // Convert 【source.md】 or 【http...】 citations into cleaner inline markdown syntax
  return raw.replace(/【([^】]+)】/g, (_, source) => {
    const trimmed = String(source).trim();
    if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
      try {
        const host = new URL(trimmed).hostname.replace(/^www\./, "");
        return ` [↗ ${host}](${trimmed})`;
      } catch {
        return ` [↗ link](${trimmed})`;
      }
    }
    return ` \`📄 ${trimmed}\``;
  });
}

function MarkdownRenderer({ content }: { content: string }) {
  const formatted = formatContent(content);

  return (
    <div className="markdown-body">
      <ReactMarkdown
        components={{
          code({ className, children, ...props }) {
            const text = String(children);
            if (text.startsWith("📄 ")) {
              return (
                <span className="citation-pill">
                  <span className="citation-pill-icon">📄</span>
                  <span>{text.slice(2)}</span>
                </span>
              );
            }
            return (
              <code className={`inline-code ${className ?? ""}`.trim()} {...props}>
                {children}
              </code>
            );
          },
          a({ href, children, ...props }) {
            return (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="markdown-link"
                {...props}
              >
                {children}
              </a>
            );
          },
        }}
      >
        {formatted}
      </ReactMarkdown>
    </div>
  );
}

const THREAD_STORAGE_KEY = "helpdesk_thread_id";

type Path = "KNOWLEDGE BASE" | "WEB" | "FALLBACK" | "DIRECT";
type Step = { node: string; sec: number };
type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  path?: Path;
  sources?: string[];
  steps?: Step[];
  latency?: number;
  error?: boolean;
};
type ChatResponse = {
  thread_id?: string;
  answer: string;
  path: Path;
  sources?: string[];
  steps?: Step[];
  latency?: number;
};

const suggestions = [
  { icon: "↻", label: "Reset my password", question: "How do I reset my password?" },
  { icon: "⌁", label: "Fix my VPN connection", question: "VPN keeps disconnecting" },
  { icon: "▣", label: "Set up MFA", question: "How do I set up MFA on my phone?" },
  { icon: "⌑", label: "Troubleshoot an error", question: "How do I fix Error 0x80070005?" },
];

const pathLabels: Record<Path, string> = {
  "KNOWLEDGE BASE": "Knowledge base",
  WEB: "Web search",
  FALLBACK: "Best effort",
  DIRECT: "Quick reply",
};

function isChatResponse(value: unknown): value is ChatResponse {
  if (typeof value !== "object" || value === null) return false;
  const data = value as Record<string, unknown>;
  return (
    typeof data.answer === "string" &&
    typeof data.path === "string" &&
    data.path in pathLabels
  );
}

function getErrorMessage(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "object" && value !== null && "detail" in value) {
    return getErrorMessage(value.detail);
  }
  return "The request failed. Please try again.";
}

export default function Home() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loginSubmitting, setLoginSubmitting] = useState(false);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [activeStep, setActiveStep] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [showSources, setShowSources] = useState(true);
  const [showPath, setShowPath] = useState(true);
  const [showSteps, setShowSteps] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Wake the Render backend immediately on page load so cold starts happen before the first message.
    void fetch("/api/health").catch(() => {});

    async function checkAuthAndHistory() {
      try {
        const res = await fetch("/api/auth/me");
        if (res.ok) {
          const data = await res.json();
          if (data.authenticated && data.user) {
            setUser(data.user);
            const savedThreadId = window.localStorage.getItem(THREAD_STORAGE_KEY);
            if (savedThreadId) {
              setThreadId(savedThreadId);
              const histRes = await fetch(`/api/threads/${encodeURIComponent(savedThreadId)}`);
              if (histRes.ok) {
                const histData = (await histRes.json()) as {
                  messages?: Array<{
                    role: "user" | "assistant";
                    content: string;
                    path?: Path;
                    sources?: string[];
                    steps?: Step[];
                    latency?: number;
                  }>;
                };
                if (Array.isArray(histData.messages) && histData.messages.length > 0) {
                  setMessages(
                    histData.messages.map((m) => ({
                      id: crypto.randomUUID(),
                      role: m.role,
                      content: m.content,
                      path: m.path,
                      sources: m.sources,
                      steps: m.steps,
                      latency: m.latency,
                    })),
                  );
                }
              }
            }
          }
        }
      } catch {
        // Fallback or unauthenticated
      } finally {
        setAuthLoading(false);
      }
    }
    void checkAuthAndHistory();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, pending]);

  async function handleLogin(emailToUse?: string, passwordToUse?: string) {
    const targetEmail = (emailToUse ?? loginEmail).trim();
    const targetPassword = (passwordToUse ?? loginPassword).trim();
    if (!targetEmail) {
      setLoginError("Please enter your corporate email.");
      return;
    }
    setLoginError("");
    setLoginSubmitting(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: targetEmail, password: targetPassword }),
      });
      const data = await res.json();
      if (!res.ok) {
        setLoginError(data.error || "Login failed.");
      } else {
        setUser(data.user);
      }
    } catch {
      setLoginError("Network error. Please try again.");
    } finally {
      setLoginSubmitting(false);
    }
  }

  async function handleLogout() {
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } catch {}
    window.localStorage.removeItem(THREAD_STORAGE_KEY);
    setThreadId(null);
    setUser(null);
    setMessages([]);
  }

  function startNewConversation() {
    window.localStorage.removeItem(THREAD_STORAGE_KEY);
    setThreadId(null);
    setMessages([]);
  }

  async function sendMessage(rawMessage: string) {
    const message = rawMessage.trim();
    if (!message || pending) return;

    const assistantId = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", content: message },
    ]);
    setDraft("");
    setPending(true);
    setActiveStep("routing");

    try {
      let response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, thread_id: threadId ?? undefined }),
      });

      // Retry once automatically if the Render backend is still finishing a cold start
      if (response.status === 502 || response.status === 503 || response.status === 504) {
        await new Promise((resolve) => setTimeout(resolve, 2500));
        response = await fetch("/api/chat/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message, thread_id: threadId ?? undefined }),
        });
      }

      const contentType = response.headers.get("content-type") ?? "";
      if (!response.ok || !response.body || !contentType.includes("text/event-stream")) {
        const result: unknown = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(getErrorMessage(result));
        if (!isChatResponse(result)) {
          throw new Error("The API returned an invalid chat response.");
        }
        if (result.thread_id) {
          setThreadId(result.thread_id);
          window.localStorage.setItem(THREAD_STORAGE_KEY, result.thread_id);
        }
        setMessages((current) => [
          ...current,
          {
            id: assistantId,
            role: "assistant",
            content: result.answer,
            path: result.path,
            sources: result.sources ?? [],
            steps: result.steps ?? [],
            latency: result.latency,
          },
        ]);
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let spawned = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          const line = frame
            .split("\n")
            .find((l) => l.startsWith("data: "));
          if (!line) continue;

          const event = JSON.parse(line.slice(6)) as {
            type?: string;
            thread_id?: string;
            node?: string;
            content?: string;
            answer?: string;
            path?: Path;
            sources?: string[];
            steps?: Step[];
            latency?: number;
            detail?: string;
          };

          if (event.type === "thread" && event.thread_id) {
            setThreadId(event.thread_id);
            window.localStorage.setItem(THREAD_STORAGE_KEY, event.thread_id);
          } else if (event.type === "step" && event.node) {
            setActiveStep(event.node.replaceAll("_", " "));
          } else if (event.type === "token" && typeof event.content === "string") {
            const chunk = event.content;
            if (!spawned) {
              spawned = true;
              setMessages((current) => [
                ...current,
                { id: assistantId, role: "assistant", content: chunk },
              ]);
            } else {
              setMessages((current) =>
                current.map((m) =>
                  m.id === assistantId ? { ...m, content: m.content + chunk } : m,
                ),
              );
            }
          } else if (event.type === "done") {
            if (event.thread_id) {
              setThreadId(event.thread_id);
              window.localStorage.setItem(THREAD_STORAGE_KEY, event.thread_id);
            }
            if (!spawned) {
              spawned = true;
              setMessages((current) => [
                ...current,
                {
                  id: assistantId,
                  role: "assistant",
                  content: event.answer ?? "",
                  path: event.path,
                  sources: event.sources ?? [],
                  steps: event.steps ?? [],
                  latency: event.latency,
                },
              ]);
            } else {
              setMessages((current) =>
                current.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        content: event.answer ?? m.content,
                        path: event.path,
                        sources: event.sources ?? [],
                        steps: event.steps ?? [],
                        latency: event.latency,
                      }
                    : m,
                ),
              );
            }
          } else if (event.type === "error") {
            throw new Error(event.detail ?? "Streaming failed.");
          }
        }
      }
    } catch (error) {
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: error instanceof Error ? error.message : "Something went wrong.",
          error: true,
        },
      ]);
    } finally {
      setPending(false);
      setActiveStep(null);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendMessage(draft);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendMessage(draft);
  }

  if (authLoading) {
    return (
      <div className="auth-container">
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 14 }}>
          <div className="brand-mark" style={{ width: 44, height: 44, fontSize: 22 }}>it</div>
          <span className="send-spinner" style={{ width: 22, height: 22, borderTopColor: "#2e9b77" }} />
          <p style={{ color: "#7f8b84", fontSize: 12 }}>Loading workspace...</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="auth-container">
        <div className="auth-card">
          <div className="auth-brand">
            <div className="brand-mark">it</div>
            <div className="brand-name">helpdesk<span>copilot</span></div>
          </div>
          <h2>Employee Sign In</h2>
          <p className="auth-subtitle">Access company IT guidance and step-by-step support.</p>

          {loginError && <div className="auth-error">{loginError}</div>}

          <div className="demo-section">
            <p className="demo-label">Demo Profiles (One-Click Sign In)</p>
            <div className="demo-grid">
              <button
                type="button"
                className="demo-btn"
                onClick={() => void handleLogin("employee@xyz.example", "password123")}
                disabled={loginSubmitting}
              >
                <div className="demo-avatar">M</div>
                <div className="demo-info">
                  <strong>Morgan Brooks</strong>
                  <small>Employee · Engineering</small>
                </div>
                <span className="demo-arrow">→</span>
              </button>
              <button
                type="button"
                className="demo-btn"
                onClick={() => void handleLogin("alex@xyz.example", "password123")}
                disabled={loginSubmitting}
              >
                <div className="demo-avatar">A</div>
                <div className="demo-info">
                  <strong>Alex Chen</strong>
                  <small>Staff Engineer · Platform Infrastructure</small>
                </div>
                <span className="demo-arrow">→</span>
              </button>
              <button
                type="button"
                className="demo-btn"
                onClick={() => void handleLogin("admin@xyz.example", "admin123")}
                disabled={loginSubmitting}
              >
                <div className="demo-avatar">J</div>
                <div className="demo-info">
                  <strong>Jordan Lee</strong>
                  <small>IT Administrator · Corporate Security</small>
                </div>
                <span className="demo-arrow">→</span>
              </button>
            </div>
          </div>

          <div className="auth-divider">or use corporate email</div>

          <form onSubmit={(e) => { e.preventDefault(); void handleLogin(); }} className="auth-form">
            <div className="input-group">
              <label htmlFor="auth-email">Corporate Email</label>
              <input
                id="auth-email"
                type="email"
                placeholder="username@xyz.example"
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                required
              />
            </div>
            <div className="input-group">
              <label htmlFor="auth-password">Password</label>
              <input
                id="auth-password"
                type="password"
                placeholder="••••••••"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="auth-submit" disabled={loginSubmitting}>
              {loginSubmitting ? "Authenticating..." : "Sign In to Copilot"}
            </button>
          </form>

          <div className="auth-footer">
            <span>◇</span> Demo workspace · Sample accounts
          </div>
        </div>
      </div>
    );
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">it</div>
          <div className="brand-name">helpdesk<span>copilot</span></div>
        </div>

        <button
          className="new-chat"
          onClick={startNewConversation}
          disabled={pending}
        >
          <span>+</span> New conversation
        </button>

        <div className="sidebar-section">
          <p className="section-label">YOUR WORKSPACE</p>
          <div className="workspace-card">
            <div className="workspace-icon">A</div>
            <div>
              <strong>Demo Company</strong>
              <small>IT Support</small>
            </div>
            <span className="chevron">⌄</span>
          </div>
        </div>

        <div className="sidebar-section">
          <p className="section-label">SUGGESTED TOPICS</p>
          {suggestions.map((item) => (
            <button
              className="topic-link"
              key={item.label}
              onClick={() => void sendMessage(item.question)}
              disabled={pending}
            >
              <span className="topic-icon">{item.icon}</span>{item.label}
            </button>
          ))}
        </div>

        <div className="sidebar-bottom">
          <div className="status-card">
            <span className="status-dot" />
            <span><strong>Support assistant online</strong><small>Answers grounded in your IT guide</small></span>
          </div>
          <div className="profile">
            <div className="avatar user-avatar">{user.avatar}</div>
            <span><strong>{user.name}</strong><small>{user.role} · {user.department}</small></span>
            <button className="logout-btn" onClick={() => void handleLogout()} title="Sign out">
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <section className="main-panel">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><b>/</b><strong>IT Support</strong></div>
          <div className="topbar-right">
            <span className="secure-label"><span>◇</span> {user.email}</span>
          </div>
        </header>

        <div className={`conversation ${messages.length ? "has-messages" : ""}`}>
          {messages.length === 0 ? (
            <section className="welcome">
              <div className="welcome-art" aria-hidden="true">
                <div className="art-orbit orbit-one" />
                <div className="art-orbit orbit-two" />
                <div className="art-center"><span>✳</span></div>
                <span className="art-spark spark-one">✦</span>
                <span className="art-spark spark-two">✧</span>
                <span className="art-spark spark-three">·</span>
              </div>
              <p className="eyebrow"><span className="status-dot" /> WELCOME, {user.name.toUpperCase().split(" ")[0]}</p>
              <h1>How can I help<br />you <span>today?</span></h1>
              <p className="welcome-copy">
                Get clear, step-by-step help with your workplace tech.
                Ask a question to get started.
              </p>
              <div className="suggestion-grid">
                {suggestions.map((item) => (
                  <button
                    className="suggestion-card"
                    key={item.label}
                    onClick={() => void sendMessage(item.question)}
                    disabled={pending}
                  >
                    <span className="suggestion-icon">{item.icon}</span>
                    <span>{item.label}</span>
                    <span className="card-arrow">↗</span>
                  </button>
                ))}
              </div>
              <p className="privacy-note"><span>◇</span> Responses are based on your company IT resources</p>
            </section>
          ) : (
            <div className="message-list">
              {messages.map((message) => (
                <article className={`message-row ${message.role}`} key={message.id}>
                  <div className={`avatar ${message.role === "assistant" ? "assistant-avatar" : "user-avatar"}`}>
                    {message.role === "assistant" ? "✳" : user.avatar}
                  </div>
                  <div className="message-content">
                    <div className="message-heading">
                      <strong>{message.role === "assistant" ? "Support Copilot" : user.name}</strong>
                      {message.role === "assistant" && !message.error && message.latency !== undefined && (
                        <span>{message.latency}s</span>
                      )}
                    </div>
                    {message.role === "assistant" && message.path && showPath && (
                      <span className={`path-badge path-${message.path.toLowerCase().replace(" ", "-")}`}>
                        <span />{pathLabels[message.path]}
                      </span>
                    )}
                    <div className={`message-bubble ${message.error ? "error-bubble" : ""}`}>
                      {message.role === "assistant" && !message.error ? (
                        <MarkdownRenderer content={message.content} />
                      ) : (
                        message.content
                      )}
                    </div>
                    {message.role === "assistant" && !message.error && (
                      <div className="message-meta">
                        {showSources && message.sources && message.sources.length > 0 && (
                          <div className="source-chips">
                            <span className="sources-label">Sources:</span>
                            {message.sources.map((src, idx) => {
                              const isUrl = src.startsWith("http://") || src.startsWith("https://");
                              if (isUrl) {
                                let label = src;
                                try {
                                  label = new URL(src).hostname.replace(/^www\./, "");
                                } catch {}
                                return (
                                  <a
                                    key={idx}
                                    href={src}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="source-chip source-chip-link"
                                  >
                                    <span className="source-chip-icon">🌐</span> {label}
                                  </a>
                                );
                              }
                              return (
                                <span key={idx} className="source-chip">
                                  <span className="source-chip-icon">📄</span> {src}
                                </span>
                              );
                            })}
                          </div>
                        )}
                        {showSteps && message.steps && message.steps.length > 0 && (
                          <details className="steps-details">
                            <summary>Agent steps</summary>
                            <ul>
                              {message.steps.map((step, index) => (
                                <li key={`${step.node}-${index}`}>
                                  <span>{step.node.replaceAll("_", " ")}</span><small>{step.sec}s</small>
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                        {message.path === "FALLBACK" && (
                          <a className="helpdesk-link" href="mailto:helpdesk@xyz.example">
                            Contact helpdesk · ext. 4357
                          </a>
                        )}
                      </div>
                    )}
                  </div>
                </article>
              ))}
              {pending && (
                <div className="message-row assistant">
                  <div className="avatar assistant-avatar">✳</div>
                  <div className="message-content">
                    <div className="message-heading">
                      <strong>Support Copilot</strong>
                      {activeStep && <span>{activeStep}…</span>}
                    </div>
                    <div className="typing-indicator" aria-label="Assistant is responding"><i /><i /><i /></div>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <footer className="composer-wrap">
          <div className="composer-options">
            <label><input type="checkbox" checked={showSources} onChange={(event) => setShowSources(event.target.checked)} /> Sources</label>
            <label><input type="checkbox" checked={showPath} onChange={(event) => setShowPath(event.target.checked)} /> Agent path</label>
            <label><input type="checkbox" checked={showSteps} onChange={(event) => setShowSteps(event.target.checked)} /> Steps</label>
          </div>
          <form className="composer" onSubmit={submit}>
            <textarea
              aria-label="Describe your IT issue"
              placeholder="Describe your IT issue..."
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              rows={1}
              disabled={pending}
            />
            <button className="send-button" type="submit" disabled={pending || !draft.trim()} aria-label="Send message">
              {pending ? <span className="send-spinner" /> : <span>↑</span>}
            </button>
          </form>
          <p className="disclaimer">AI can make mistakes. Check important information with your IT team.</p>
        </footer>
      </section>
    </main>
  );
}
