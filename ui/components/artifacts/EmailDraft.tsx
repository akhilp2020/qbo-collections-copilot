"use client";

import { useState } from "react";
import type { EmailData } from "@/types";

interface EmailDraftProps {
  data: EmailData;
}

export default function EmailDraft({ data }: EmailDraftProps) {
  const [copiedSubject, setCopiedSubject] = useState(false);
  const [copiedBody, setCopiedBody] = useState(false);

  const copyToClipboard = async (text: string, type: "subject" | "body") => {
    try {
      await navigator.clipboard.writeText(text);
      if (type === "subject") {
        setCopiedSubject(true);
        setTimeout(() => setCopiedSubject(false), 2000);
      } else {
        setCopiedBody(true);
        setTimeout(() => setCopiedBody(false), 2000);
      }
    } catch (err) {
      console.error("Failed to copy:", err);
    }
  };

  return (
    <div className="max-w-2xl mx-auto">
      <div className="bg-white border border-gray-300 rounded-lg shadow-sm">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4 bg-gray-50">
          <h2 className="text-xl font-semibold text-gray-900">Email Draft</h2>
          {data.invoiceNumber && (
            <p className="text-xs text-gray-500 mt-1">
              For invoice {data.invoiceNumber}
            </p>
          )}
        </div>

        {/* Subject */}
        <div className="px-6 py-4 border-b border-gray-200">
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1">
              <p className="text-xs font-medium text-gray-500 uppercase mb-2">Subject</p>
              <p className="text-sm font-medium text-gray-900">{data.subject}</p>
            </div>
            <button
              onClick={() => copyToClipboard(data.subject, "subject")}
              className="px-3 py-1.5 bg-blue-600 text-white text-xs rounded-md hover:bg-blue-700 transition-colors whitespace-nowrap"
            >
              {copiedSubject ? "Copied!" : "Copy subject"}
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="px-6 py-4">
          <div className="flex items-start justify-between gap-4 mb-3">
            <p className="text-xs font-medium text-gray-500 uppercase">Body</p>
            <button
              onClick={() => copyToClipboard(data.body, "body")}
              className="px-3 py-1.5 bg-blue-600 text-white text-xs rounded-md hover:bg-blue-700 transition-colors whitespace-nowrap"
            >
              {copiedBody ? "Copied!" : "Copy body"}
            </button>
          </div>
          <div className="bg-gray-50 border border-gray-200 rounded-md p-4">
            <pre className="text-sm text-gray-800 whitespace-pre-wrap font-sans">
              {data.body}
            </pre>
          </div>
        </div>

        {/* Footer */}
        <div className="border-t border-gray-200 px-6 py-3 bg-gray-50">
          <p className="text-xs text-gray-500">
            Review and customize before sending to your customer
          </p>
        </div>
      </div>
    </div>
  );
}
