import { useEffect, useState } from "react";
import type { PdfData } from "@/types";
import { getApiKey } from "@/lib/storage";

interface PdfPlaceholderProps {
  data: PdfData;
}

export default function PdfPlaceholder({ data }: PdfPlaceholderProps) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let revokedUrl: string | null = null;

    async function loadPdf() {
      if (!data.url) {
        setError("Missing PDF URL for this artifact.");
        setIsLoading(false);
        return;
      }

      setIsLoading(true);
      setError(null);

      try {
        const headers: Record<string, string> = {};
        const apiKey = getApiKey();
        if (apiKey) {
          headers["X-API-Key"] = apiKey;
        }

        const response = await fetch(data.url, { headers });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }

        const pdfBlob = await response.blob();
        const url = URL.createObjectURL(pdfBlob);
        revokedUrl = url;
        setBlobUrl(url);
      } catch (err) {
        const message = err instanceof Error ? err.message : "unknown error";
        setError(`Unable to load PDF (${message}).`);
      } finally {
        setIsLoading(false);
      }
    }

    loadPdf();

    return () => {
      if (revokedUrl) {
        URL.revokeObjectURL(revokedUrl);
      }
    };
  }, [data.url]);

  const handleOpenNewTab = () => {
    if (blobUrl) {
      window.open(blobUrl, "_blank", "noopener,noreferrer");
    }
  };

  const handleDownload = () => {
    if (!blobUrl) return;
    const anchor = document.createElement("a");
    anchor.href = blobUrl;
    anchor.download = data.filename || "invoice.pdf";
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  };

  return (
    <div className="max-w-2xl mx-auto">
      <div className="bg-white border border-gray-300 rounded-lg shadow-sm">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4 bg-gray-50">
          <h2 className="text-xl font-semibold text-gray-900">PDF Viewer</h2>
          <p className="text-xs text-gray-500 mt-1">Invoice {data.invoiceNumber}</p>
        </div>

        {/* PDF Content */}
        <div className="px-6 py-8">
          {isLoading && (
            <div className="border border-gray-300 rounded-lg p-12 text-center bg-gray-50">
              <p className="text-sm text-gray-600">Loading PDF...</p>
            </div>
          )}

          {!isLoading && error && (
            <div className="border border-red-200 rounded-lg p-6 text-center bg-red-50">
              <p className="text-sm font-medium text-red-700">PDF could not be rendered</p>
              <p className="mt-1 text-xs text-red-600">{error}</p>
            </div>
          )}

          {!isLoading && !error && blobUrl && (
            <div className="border border-gray-300 rounded-lg overflow-hidden bg-white">
              <iframe
                title={`Invoice PDF ${data.invoiceNumber}`}
                src={blobUrl}
                className="w-full h-[560px]"
              />
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="border-t border-gray-200 px-6 py-4 bg-gray-50 flex gap-3">
          <button
            onClick={handleOpenNewTab}
            disabled={!blobUrl}
            className="flex-1 px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors text-sm font-medium"
          >
            Open in new tab
          </button>
          <button
            onClick={handleDownload}
            disabled={!blobUrl}
            className="flex-1 px-4 py-2 bg-white border border-gray-300 text-gray-700 rounded-md hover:bg-gray-50 transition-colors text-sm font-medium"
          >
            Download
          </button>
        </div>
      </div>
    </div>
  );
}
