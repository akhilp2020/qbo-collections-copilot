export type ArtifactType = "none" | "invoice" | "email" | "pdf";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
}

export interface InvoiceData {
  invoiceNumber: string;
  customerName: string;
  balance: number;
  dueDate: string;
  daysOverdue: number;
  priorityScore: number;
  whyBullets: string[];
}

export interface EmailData {
  subject: string;
  body: string;
  invoiceNumber?: string;
}

export interface PdfData {
  filename: string;
  invoiceNumber: string;
  url?: string;
}

export interface Artifact {
  type: ArtifactType;
  data?: InvoiceData | EmailData | PdfData;
}

export interface ChatState {
  messages: Message[];
  artifact: Artifact;
  lastSelectedInvoiceId: string | null;
}
