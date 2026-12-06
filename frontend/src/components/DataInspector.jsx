function formatLabel(key) {
  return String(key)
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function DataValue({ value }) {
  if (value === null || value === undefined) {
    return <span className="data-empty">—</span>;
  }

  if (typeof value === "boolean") {
    return (
      <span className={`data-badge ${value ? "yes" : "no"}`}>
        {value ? "Yes" : "No"}
      </span>
    );
  }

  if (typeof value !== "object") {
    return <span className="data-value">{String(value)}</span>;
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="data-empty">None</span>;
    }

    return (
      <div className="data-list">
        {value.map((item, index) => (
          <div className="data-list-item" key={index}>
            {typeof item === "object" && item !== null ? (
              <DataObject data={item} />
            ) : (
              <DataValue value={item} />
            )}
          </div>
        ))}
      </div>
    );
  }

  return <DataObject data={value} />;
}

export function DataObject({ data }) {
  if (data === null || typeof data !== "object") {
    return <DataValue value={data} />;
  }

  return (
    <div className="data-object">
      {Object.entries(data).map(([key, value]) => (
        <div className="data-row" key={key}>
          <span className="data-label">{formatLabel(key)}</span>
          <div className="data-content">
            <DataValue value={value} />
          </div>
        </div>
      ))}
    </div>
  );
}
