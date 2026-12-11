import React from "react";

const STATUS_MAP = {
  Open: "badge-open",
  Assigned: "badge-assigned",
  "In Progress": "badge-progress",
  "Waiting for user": "badge-medium",
  Resolved: "badge-resolved",
  Closed: "badge-closed",
  Critical: "badge-critical",
  High: "badge-high",
  Medium: "badge-medium",
  Low: "badge-low",
};

export default function StatusBadge({ value }) {
  const cls = STATUS_MAP[value] || "badge-low";
  return <span className={`badge ${cls}`}>{value}</span>;
}
