import { useCallback, useEffect, useMemo, useState } from "react";
import type { ChangeEvent, DragEvent, FormEvent } from "react";

type JobStatus =
  | "awaiting_approval"
  | "submitting"
  | "queued"
  | "running"
  | "downloading"
  | "succeeded"
  | "failed"
  | "cancelled";

type LogEntry = {
  level: string;
  message: string;
  created_at: string;
};

type Job = {
  id: string;
  prompt: string;
  status: JobStatus;
  progress: number;
  model: string;
  seed: number;
  motion_bucket_id: number;
  fps: number;
  created_at: string;
  updated_at: string;
  error_message: string | null;
  output_available: boolean;
  video_url: string | null;
  download_url: string | null;
};

type Health = {
  status: string;
  provider: string;
  execution_enabled: boolean;
};

const API = "/api/v1";
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(API + path, init);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof payload.detail === "string" ? payload.detail : "The request could not be completed.";
    throw new Error(detail);
  }
  return payload as T;
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Unknown date"
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function shortId(id: string): string {
  return id.slice(0, 8).toUpperCase();
}

function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [prompt, setPrompt] = useState("");
  const [seed, setSeed] = useState("42");
  const [motion, setMotion] = useState(127);
  const [fps, setFps] = useState(7);
  const [sourceImage, setSourceImage] = useState<File | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [dragging, setDragging] = useState(false);

  const imagePreview = useMemo(
    () => (sourceImage ? URL.createObjectURL(sourceImage) : ""),
    [sourceImage]
  );

  useEffect(() => {
    return () => {
      if (imagePreview) URL.revokeObjectURL(imagePreview);
    };
  }, [imagePreview]);

  const refresh = useCallback(async () => {
    try {
      const [healthData, jobData] = await Promise.all([
        apiRequest<Health>("/health"),
        apiRequest<{ items: Job[]; count: number }>("/jobs?limit=50")
      ]);
      setHealth(healthData);
      setJobs(jobData.items);
    } catch {
      setHealth(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 5000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const acceptImage = (file: File | null) => {
    if (!file) return;
    if (!IMAGE_TYPES.includes(file.type)) {
      setError("Choose a JPEG, PNG or WebP image.");
      return;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      setError("The source image must be 10 MB or smaller.");
      return;
    }
    setSourceImage(file);
    setError("");
    setMessage("");
  };

  const handleImageChange = (event: ChangeEvent<HTMLInputElement>) => {
    acceptImage(event.target.files?.[0] ?? null);
  };

  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    acceptImage(event.dataTransfer.files?.[0] ?? null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");

    if (!sourceImage) {
      setError("Choose a source image before creating a job.");
      return;
    }
    if (!prompt.trim()) {
      setError("Add a scene or motion description.");
      return;
    }
    if (seed.trim() && (!Number.isInteger(Number(seed)) || Number(seed) < 0 || Number(seed) > 2147483647)) {
      setError("Seed must be a whole number between 0 and 2147483647.");
      return;
    }

    const body = new FormData();
    body.append("prompt", prompt.trim());
    body.append("source_image", sourceImage);
    body.append("seed", seed.trim() || "42");
    body.append("motion_bucket_id", String(motion));
    body.append("fps", String(fps));

    setSubmitting(true);
    try {
      const job = await apiRequest<Job>("/jobs", { method: "POST", body });
      setMessage("Job " + shortId(job.id) + " was saved locally. No Kaggle run was started.");
      setPrompt("");
      setSourceImage(null);
      const picker = document.getElementById("source-image") as HTMLInputElement | null;
      if (picker) picker.value = "";
      await refresh();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to create the job.");
    } finally {
      setSubmitting(false);
    }
  };

  const readyJobs = jobs.filter((job) => job.output_available).length;
  const runningJobs = jobs.filter((job) => job.status === "running" || job.status === "queued").length;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#workspace" aria-label="Kaggle AI Studio home">
          <span className="brand-mark"><span /></span>
          <span className="brand-copy">
            <strong>KAGGLE</strong>
            <small>AI STUDIO</small>
          </span>
        </a>

        <div className="sidebar-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a className="nav-link active" href="#workspace"><span className="nav-icon">▦</span> Studio</a>
          <a className="nav-link" href="#history"><span className="nav-icon">◷</span> Job history <span className="nav-count">{jobs.length}</span></a>
        </nav>

        <div className="sidebar-bottom">
          <div className="compute-card">
            <div className="compute-heading"><span className="status-dot muted" /> Compute provider</div>
            <strong>Kaggle GPU</strong>
            <span className="compute-state">Not connected</span>
            <div className="compute-divider" />
            <p>Remote execution is locked until the integration and approval workflow are ready.</p>
          </div>
          <div className="sidebar-foot">LOCAL WORKSPACE <span>v0.1.0</span></div>
        </div>
      </aside>

      <main className="main-content" id="workspace">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><b>/</b><strong>Studio</strong></div>
          <div className="topbar-right">
            <span className={"connection-pill " + (health ? "online" : "offline")}>
              <i /> {health ? "API connected" : "API offline"}
            </span>
            <span className="avatar">KA</span>
          </div>
        </header>

        <section className="page-heading">
          <div>
            <div className="eyebrow"><span className="eyebrow-line" /> IMAGE TO VIDEO WORKSPACE</div>
            <h1>Turn a still into <span>motion.</span></h1>
            <p>Prepare an SVD-XT generation job, configure motion and keep every run organised.</p>
          </div>
          <div className="model-chip">
            <span className="model-glyph">✳</span>
            <div><small>SELECTED MODEL</small><strong>Stable Video Diffusion XT</strong></div>
            <span className="chip-version">XT</span>
          </div>
        </section>

        <div className="notice">
          <span className="notice-icon">i</span>
          <p><strong>Local-safe mode is active.</strong> Jobs are saved locally only. Kaggle GPU execution is not connected, and no notebook will run from this screen.</p>
          <span className="locked-label">EXECUTION LOCKED</span>
        </div>

        <section className="workspace-grid">
          <form className="panel create-panel" onSubmit={handleSubmit}>
            <div className="panel-heading">
              <div><span className="step-number">01</span><h2>New generation</h2></div>
              <span className="required-label">SOURCE IMAGE REQUIRED</span>
            </div>

            <label className="field-label" htmlFor="prompt">Scene direction / job notes <span>Required · up to 500 characters</span></label>
            <textarea
              id="prompt"
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              maxLength={500}
              placeholder="Describe the movement, atmosphere or visual direction..."
              rows={3}
              required
            />
            <div className="field-meta"><span>Stored with the job; SVD-XT generation is image-conditioned.</span><span>{prompt.length}/500</span></div>

            <div className="field-label upload-label">Starting frame <span>JPG, PNG or WebP · up to 10 MB</span></div>
            <label
              className={"upload-box " + (sourceImage ? "has-image " : "") + (dragging ? "dragging" : "")}
              htmlFor="source-image"
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
            >
              {imagePreview ? (
                <>
                  <img className="upload-preview" src={imagePreview} alt="Selected source frame preview" />
                  <span className="upload-overlay"><strong>{sourceImage?.name}</strong><small>Click or drop to replace</small></span>
                </>
              ) : (
                <span className="upload-empty">
                  <span className="upload-icon">↑</span>
                  <strong>Drop your starting frame here</strong>
                  <small>or <b>browse files</b> from your device</small>
                </span>
              )}
              <input id="source-image" type="file" accept="image/jpeg,image/png,image/webp" onChange={handleImageChange} />
            </label>
            <div className="image-hint"><span>◇</span> SVD-XT animates an image; text notes are saved as job metadata.</div>

            <div className="settings-heading"><span className="step-number">02</span><h2>Generation settings</h2><span className="settings-note">MODEL DEFAULTS</span></div>
            <div className="settings-grid">
              <label className="setting-field">
                <span>Motion bucket <b>{motion}</b></span>
                <input type="range" min="1" max="255" value={motion} onChange={(event) => setMotion(Number(event.target.value))} />
                <small>Lower = subtle · Higher = more motion</small>
              </label>
              <label className="setting-field">
                <span>Frame rate</span>
                <select value={fps} onChange={(event) => setFps(Number(event.target.value))}>
                  <option value={7}>7 FPS · Model default</option>
                  <option value={8}>8 FPS</option>
                  <option value={10}>10 FPS</option>
                  <option value={12}>12 FPS</option>
                </select>
                <small>25 frames · approximately {(25 / fps).toFixed(1)}s</small>
              </label>
              <label className="setting-field seed-field">
                <span>Random seed</span>
                <input type="number" min="0" max="2147483647" value={seed} onChange={(event) => setSeed(event.target.value)} />
                <small>Use the same seed to reproduce settings.</small>
              </label>
            </div>

            {(error || message) && <div className={"form-message " + (error ? "is-error" : "is-success")} role="status">{error || message}</div>}

            <div className="form-footer">
              <span className="local-note"><span className="shield-icon">◇</span> Saved locally · No GPU usage</span>
              <button type="submit" className="primary-button" disabled={submitting || !health}>
                {submitting ? "Saving job..." : "Create local job"} <span>↗</span>
              </button>
            </div>
            {!health && <p className="api-help">Start the FastAPI backend to enable job creation.</p>}
          </form>

          <div className="right-column">
            <section className="panel model-panel">
              <div className="panel-heading compact">
                <div><span className="step-number">03</span><h2>Model profile</h2></div>
                <span className="profile-tag">IMAGE → VIDEO</span>
              </div>
              <div className="model-art">
                <div className="art-orbit orbit-one" />
                <div className="art-orbit orbit-two" />
                <div className="art-core"><span>✳</span></div>
                <div className="art-caption"><small>STABILITY AI</small><strong>SVD <em>XT</em></strong></div>
                <span className="art-coordinate">576 × 1024</span>
              </div>
              <div className="profile-stats">
                <div><small>OUTPUT FRAMES</small><strong>25</strong></div>
                <div><small>BASE RESOLUTION</small><strong>576 × 1024</strong></div>
                <div><small>CLIP LENGTH</small><strong>~3.6 sec</strong></div>
              </div>
              <p className="model-footnote">SVD-XT is image-conditioned. Final MP4 duration depends on the frame rate used when exporting.</p>
            </section>

            <section className="panel queue-panel">
              <div className="panel-heading compact">
                <div><span className="step-number">04</span><h2>Workspace status</h2></div>
                <span className="live-indicator"><i /> LIVE</span>
              </div>
              <div className="queue-stats">
                <div><span className="queue-icon">▤</span><div><strong>{jobs.length}</strong><small>Saved jobs</small></div></div>
                <div><span className="queue-icon">◌</span><div><strong>{runningJobs}</strong><small>Running</small></div></div>
                <div><span className="queue-icon">▶</span><div><strong>{readyJobs}</strong><small>MP4 outputs</small></div></div>
              </div>
              <div className="queue-footer"><span className="status-dot muted" /> Remote queue unavailable <b>·</b> Local history active</div>
            </section>
          </div>
        </section>

        <section className="history-section" id="history">
          <div className="history-heading">
            <div><div className="eyebrow"><span className="eyebrow-line" /> YOUR WORK</div><h2>Recent jobs <span>{jobs.length.toString().padStart(2, "0")}</span></h2></div>
            <button className="refresh-button" type="button" onClick={() => void refresh()}>↻ Refresh</button>
          </div>

          {jobs.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">▤</div>
              <strong>No generation jobs yet</strong>
              <p>Your saved jobs will appear here. Create a local job to begin building your history.</p>
            </div>
          ) : (
            <div className="job-list">
              {jobs.map((job) => <JobRow key={job.id} job={job} />)}
            </div>
          )}
        </section>

        <footer className="page-footer"><span>KAGGLE AI STUDIO <b>·</b> LOCAL WORKSPACE</span><span>Remote execution requires explicit approval.</span></footer>
      </main>
    </div>
  );
}

function JobRow({ job }: { job: Job }) {
  const [logs, setLogs] = useState<LogEntry[] | null>(null);
  const [showLogs, setShowLogs] = useState(false);
  const [logsError, setLogsError] = useState("");
  const [loadingLogs, setLoadingLogs] = useState(false);

  const toggleLogs = async () => {
    const next = !showLogs;
    setShowLogs(next);
    if (!next || logs !== null || loadingLogs) return;
    setLoadingLogs(true);
    setLogsError("");
    try {
      const result = await apiRequest<{ items: LogEntry[] }>("/jobs/" + job.id + "/logs");
      setLogs(result.items);
    } catch (requestError) {
      setLogsError(requestError instanceof Error ? requestError.message : "Unable to load logs.");
    } finally {
      setLoadingLogs(false);
    }
  };

  const statusLabel = job.status.replaceAll("_", " ");
  const progress = Math.max(0, Math.min(100, job.progress ?? 0));

  return (
    <article className="job-card">
      <div className="job-row">
        <div className="job-thumb">{job.output_available ? <span>▶</span> : <span>◌</span>}</div>
        <div className="job-info">
          <strong>{job.prompt || "Untitled generation"}</strong>
          <span>JOB-{shortId(job.id)} <b>·</b> {formatDate(job.created_at)}</span>
          <div className="job-progress"><span style={{ width: progress + "%" }} /></div>
        </div>
        <div className={"job-status status-" + job.status}><i />{statusLabel}</div>
        <div className="job-actions">
          <button type="button" onClick={() => void toggleLogs()}>{showLogs ? "Hide logs" : "Logs"}</button>
        </div>
      </div>

      {job.output_available && job.video_url ? (
        <div className="job-output">
          <video controls playsInline preload="metadata" src={job.video_url}>Your browser does not support HTML video.</video>
          {job.download_url && <a href={job.download_url}>Download MP4 ↓</a>}
        </div>
      ) : (
        <div className="job-footnote">
          <span>{job.error_message || "No verified MP4 output is available yet."}</span>
          <span>{progress}%</span>
        </div>
      )}

      {showLogs && (
        <div className="job-logs">
          {loadingLogs && <p>Loading logs...</p>}
          {logsError && <p className="log-error">{logsError}</p>}
          {logs?.map((entry, index) => (
            <div className="log-entry" key={index}>
              <time>{formatDate(entry.created_at)}</time>
              <b>{entry.level.toUpperCase()}</b>
              <span>{entry.message}</span>
            </div>
          ))}
          {logs?.length === 0 && <p>No logs recorded.</p>}
        </div>
      )}
    </article>
  );
}

export default App;
