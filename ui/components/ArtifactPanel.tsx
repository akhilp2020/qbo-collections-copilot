import type { Artifact } from "@/types";
import InvoiceCard from "@/components/artifacts/InvoiceCard";
import EmailDraft from "@/components/artifacts/EmailDraft";
import PdfPlaceholder from "@/components/artifacts/PdfPlaceholder";

interface ArtifactPanelProps {
  artifact: Artifact;
  onDraftEmail: () => void;
  onShowPdf: () => void;
}

export default function ArtifactPanel({
  artifact,
  onDraftEmail,
  onShowPdf,
}: ArtifactPanelProps) {
  return (
    <div className="flex-1 overflow-y-auto p-6">
      {artifact.type === "none" && (
        <div className="flex items-center justify-center h-full text-center text-gray-500">
          <div className="max-w-md">
            <p className="text-lg font-medium text-gray-700 mb-2">No output yet</p>
            <p className="text-sm text-gray-600 mb-4">
              Ask a question to generate artifacts like invoice details, PDFs, or email drafts.
            </p>
            <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-left">
              <p className="text-xs font-medium text-blue-900 mb-2">Try asking:</p>
              <ul className="space-y-1 text-xs text-blue-800">
                <li>• &quot;What AR should I chase today?&quot;</li>
                <li>• &quot;Show invoices overdue more than 10 days&quot;</li>
                <li>• &quot;Open invoice 1032&quot;</li>
                <li>• &quot;Draft reminder email&quot;</li>
              </ul>
            </div>
          </div>
        </div>
      )}

      {artifact.type === "invoice" && artifact.data && (
        <InvoiceCard
          data={artifact.data as any}
          onDraftEmail={onDraftEmail}
          onShowPdf={onShowPdf}
        />
      )}

      {artifact.type === "email" && artifact.data && (
        <EmailDraft data={artifact.data as any} />
      )}

      {artifact.type === "pdf" && artifact.data && (
        <PdfPlaceholder data={artifact.data as any} />
      )}
    </div>
  );
}
