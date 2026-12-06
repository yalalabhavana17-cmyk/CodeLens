import { useId, useState } from "react";
import { FileCodeIcon, UploadIcon } from "./Icons";

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function FileDropzone({
  file,
  onFileSelect,
  label = "Repository ZIP archive",
  hint = "Drag and drop a .zip repository here, or click to browse (max 10 MB).",
  compact = false,
}) {
  const inputId = useId();
  const [dragging, setDragging] = useState(false);

  function handleDrop(event) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer?.files?.[0] || null;
    if (dropped) {
      onFileSelect(dropped);
    }
  }

  return (
    <div className="dropzone-wrapper">
      {label && (
        <label className="field-label" htmlFor={inputId}>
          {label}
        </label>
      )}
      <div
        className={`dropzone ${dragging ? "dragging" : ""} ${
          compact ? "compact" : ""
        } ${file ? "has-file" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <input
          id={inputId}
          className="dropzone-input"
          type="file"
          accept=".zip,application/zip"
          onChange={(event) => {
            onFileSelect(event.target.files?.[0] || null);
          }}
        />
        <div className="dropzone-content">
          <span className="dropzone-icon">
            {file ? <FileCodeIcon size={18} /> : <UploadIcon size={18} />}
          </span>
          <div className="dropzone-text">
            {file ? (
              <>
                <strong>{file.name}</strong>
                <span>
                  {formatBytes(file.size)} · Click or drop to replace archive
                </span>
              </>
            ) : (
              <>
                <strong>Select Python repository (.zip)</strong>
                <span>{hint}</span>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
