import { z } from "zod";

export const TICKET_QUEUES = [
  "General L1",
  "Email & Collaboration",
  "VPN & Network",
  "Hardware & Requests",
  "Permissions & Access",
  "L2 Escalated",
] as const;

export const TICKET_TYPES = ["Incident", "Service Request"] as const;

export const ticketCreateSchema = z.object({
  title: z.string().trim().min(5, "Summary must be at least 5 characters.").max(200),
  description: z.string().trim().min(10, "Description must be at least 10 characters.").max(5000),
  category: z.string().trim().min(2).max(80),
  subcategory: z.string().trim().min(2).max(80).default("General"),
  ticket_type: z.enum(TICKET_TYPES).default("Incident"),
  queue_name: z.enum(TICKET_QUEUES).default("General L1"),
  impact: z.enum(["Low", "Medium", "High"]).default("Medium"),
  urgency: z.enum(["Low", "Medium", "High"]).default("Medium"),
  severity: z.enum(["Minor", "Moderate", "Major", "Critical"]).default("Moderate"),
});

export type TicketCreateInput = z.infer<typeof ticketCreateSchema>;

export const IMPACT_URGENCY_MATRIX: Record<string, Record<string, "Critical" | "High" | "Medium" | "Low">> = {
  High: { High: "Critical", Medium: "High", Low: "Medium" },
  Medium: { High: "High", Medium: "Medium", Low: "Low" },
  Low: { High: "Medium", Medium: "Low", Low: "Low" },
};

export function computeMatrixPriority(impact: string, urgency: string): string {
  return IMPACT_URGENCY_MATRIX[impact]?.[urgency] ?? "Medium";
}
