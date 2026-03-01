"use client";

import { useEffect, useState } from "react";
import { apiClient } from "@/lib/apiClient";

interface SystemStatus {
  qbo: {
    connected: boolean;
    realm_id: string | null;
  };
  sync: {
    last_run_at: string | null;
    last_status: string;
    last_invoices_count: number;
  };
  llm: {
    enabled: boolean;
    provider: string;
  };
}

interface StatusBarProps {
  onSyncClick: () => void;
  isSyncing: boolean;
}

export default function StatusBar({ onSyncClick, isSyncing }: StatusBarProps) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const fetchStatus = async () => {
    try {
      const response = await apiClient("/api/status");
      if (response.ok) {
        const data = await response.json();
        setStatus(data);
      }
    } catch (error) {
      console.error("Failed to fetch status:", error);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchStatus();
    // Refresh status every 30 seconds
    const interval = setInterval(fetchStatus, 30000);
    return () => clearInterval(interval);
  }, []);

  // Refetch after sync completes
  useEffect(() => {
    if (!isSyncing) {
      fetchStatus();
    }
  }, [isSyncing]);

  if (isLoading || !status) {
    return null;
  }

  const formatLastSync = (lastRunAt: string | null) => {
    if (!lastRunAt) return "Never";
    const date = new Date(lastRunAt);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);

    if (diffMins < 1) return "Just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    const diffHours = Math.floor(diffMins / 60);
    if (diffHours < 24) return `${diffHours}h ago`;
    return date.toLocaleDateString();
  };

  return (
    <div className="bg-gray-100 border-b border-gray-300 px-4 py-2 flex items-center justify-between text-xs">
      <div className="flex items-center gap-4">
        {/* QBO Status */}
        <div className="flex items-center gap-1.5">
          <span className="font-medium text-gray-700">QBO:</span>
          {status.qbo.connected ? (
            <span className="text-green-700 flex items-center gap-1">
              <span className="w-2 h-2 bg-green-500 rounded-full"></span>
              Connected
            </span>
          ) : (
            <span className="text-red-700 flex items-center gap-1">
              <span className="w-2 h-2 bg-red-500 rounded-full"></span>
              Disconnected
            </span>
          )}
        </div>

        {/* Last Sync */}
        <div className="flex items-center gap-1.5">
          <span className="font-medium text-gray-700">Last Sync:</span>
          <span className="text-gray-600">
            {formatLastSync(status.sync.last_run_at)}
            {status.sync.last_invoices_count > 0 && (
              <span className="ml-1">({status.sync.last_invoices_count} invoices)</span>
            )}
          </span>
        </div>

        {/* LLM Status */}
        {status.llm.enabled && (
          <div className="flex items-center gap-1.5">
            <span className="font-medium text-gray-700">LLM:</span>
            <span className="text-blue-700">{status.llm.provider}</span>
          </div>
        )}
      </div>

      {/* Sync Button */}
      <button
        onClick={onSyncClick}
        disabled={isSyncing || !status.qbo.connected}
        className="px-3 py-1 text-xs font-medium text-white bg-blue-600 rounded hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
        title={!status.qbo.connected ? "Connect to QBO first" : "Sync invoices from QuickBooks"}
      >
        {isSyncing ? "Syncing..." : "Sync Now"}
      </button>
    </div>
  );
}
