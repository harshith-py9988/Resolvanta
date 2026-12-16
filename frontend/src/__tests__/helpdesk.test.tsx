import React from "react";
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { computeMatrixPriority, ticketCreateSchema } from "../lib/schemas";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";

describe("Resolvanta v1.0.0 Help Desk Schemas & UI", () => {
  it("computes ITIL Impact x Urgency priority matrix accurately", () => {
    expect(computeMatrixPriority("High", "High")).toBe("Critical");
    expect(computeMatrixPriority("High", "Medium")).toBe("High");
    expect(computeMatrixPriority("Medium", "Medium")).toBe("Medium");
    expect(computeMatrixPriority("Low", "Low")).toBe("Low");
  });

  it("validates ticket creation schema for Incidents and Service Requests", () => {
    const valid = ticketCreateSchema.safeParse({
      title: "Outlook desktop not syncing emails",
      description: "Desktop Outlook has been stuck on Trying to connect for 2 hours.",
      category: "Email & Collaboration",
      subcategory: "Outlook Sync",
      ticket_type: "Service Request",
      queue_name: "Email & Collaboration",
      impact: "Medium",
      urgency: "High",
      severity: "Moderate",
    });
    expect(valid.success).toBe(true);

    const invalid = ticketCreateSchema.safeParse({
      title: "Hi",
      description: "Short",
      category: "A",
    });
    expect(invalid.success).toBe(false);
  });

  it("renders accessible shadcn/Radix-compatible Button and Badge primitives", () => {
    render(
      <div>
        <Button type="button">Create Ticket</Button>
        <Badge tone="accent">L1 Queue</Badge>
      </div>
    );
    expect(screen.getByRole("button", { name: "Create Ticket" })).toBeTruthy();
    expect(screen.getByText("L1 Queue")).toBeTruthy();
  });
});
