import type { InvoiceData } from "@/types";

interface InvoiceCardProps {
  data: InvoiceData;
  onDraftEmail: () => void;
  onShowPdf: () => void;
}

export default function InvoiceCard({ data, onDraftEmail, onShowPdf }: InvoiceCardProps) {

  return (
    <div className="max-w-2xl mx-auto">
      <div className="bg-white border border-gray-300 rounded-lg shadow-sm">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4 bg-gray-50">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-semibold text-gray-900">
              Invoice {data.invoiceNumber}
            </h2>
            <span
              className={`px-3 py-1 text-xs font-medium rounded-full ${
                data.priorityScore >= 80
                  ? "bg-red-100 text-red-800"
                  : data.priorityScore >= 60
                  ? "bg-orange-100 text-orange-800"
                  : "bg-yellow-100 text-yellow-800"
              }`}
            >
              Priority: {data.priorityScore}
            </span>
          </div>
        </div>

        {/* Body */}
        <div className="px-6 py-5 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <p className="text-xs font-medium text-gray-500 uppercase">Customer</p>
              <p className="mt-1 text-sm font-medium text-gray-900">{data.customerName}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-gray-500 uppercase">Balance</p>
              <p className="mt-1 text-sm font-semibold text-gray-900">
                ${data.balance.toLocaleString()}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium text-gray-500 uppercase">Due Date</p>
              <p className="mt-1 text-sm text-gray-900">{data.dueDate}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-gray-500 uppercase">Days Overdue</p>
              <p className="mt-1 text-sm font-semibold text-red-600">
                {data.daysOverdue} days
              </p>
            </div>
          </div>

          {/* Why section */}
          <div className="pt-4 border-t border-gray-200">
            <p className="text-xs font-medium text-gray-500 uppercase mb-2">
              Why chase this invoice?
            </p>
            <ul className="space-y-2">
              {data.whyBullets.map((bullet, idx) => (
                <li key={idx} className="flex items-start text-sm text-gray-700">
                  <span className="mr-2 text-blue-600">•</span>
                  <span>{bullet}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="border-t border-gray-200 px-6 py-4 bg-gray-50 flex gap-3">
          <button
            onClick={onShowPdf}
            className="flex-1 px-4 py-2 bg-white border border-gray-300 text-gray-700 rounded-md hover:bg-gray-50 transition-colors text-sm font-medium"
          >
            Show PDF
          </button>
          <button
            onClick={onDraftEmail}
            className="flex-1 px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors text-sm font-medium"
          >
            Draft Email
          </button>
        </div>
      </div>
    </div>
  );
}
