"use client";

import { useState, useEffect } from "react";
import { getApiKey, setApiKey, clearApiKey } from "@/lib/chatApi";

interface ApiKeyModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function ApiKeyModal({ isOpen, onClose }: ApiKeyModalProps) {
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [hasApiKey, setHasApiKey] = useState(false);

  useEffect(() => {
    const currentKey = getApiKey();
    setHasApiKey(!!currentKey);
    if (currentKey) {
      setApiKeyInput(""); // Don't show the actual key
    }
  }, [isOpen]);

  const handleSave = () => {
    if (apiKeyInput.trim()) {
      setApiKey(apiKeyInput.trim());
      setHasApiKey(true);
      setApiKeyInput("");
      onClose();
    }
  };

  const handleClear = () => {
    clearApiKey();
    setHasApiKey(false);
    setApiKeyInput("");
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl p-6 w-full max-w-md">
        <h2 className="text-xl font-semibold text-gray-800 mb-4">API Key Settings</h2>

        <div className="mb-4">
          <p className="text-sm text-gray-600 mb-2">
            {hasApiKey
              ? "API key is configured. Enter a new key to update."
              : "Enter your API key to access the backend. This is stored locally in your browser."}
          </p>

          {hasApiKey && (
            <div className="mb-3 p-2 bg-green-50 border border-green-200 rounded text-sm text-green-700">
              ✓ API key is configured
            </div>
          )}

          <label htmlFor="apiKey" className="block text-sm font-medium text-gray-700 mb-1">
            API Key
          </label>
          <input
            type="password"
            id="apiKey"
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            placeholder={hasApiKey ? "Enter new API key..." : "Enter API key..."}
            className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm"
          />
        </div>

        <div className="flex justify-between gap-2">
          <div>
            {hasApiKey && (
              <button
                onClick={handleClear}
                className="px-4 py-2 text-sm font-medium text-red-600 hover:text-red-700 border border-red-300 rounded-md hover:bg-red-50 transition-colors"
              >
                Clear Key
              </button>
            )}
          </div>

          <div className="flex gap-2">
            <button
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-md hover:bg-gray-200 transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={!apiKeyInput.trim()}
              className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
            >
              Save
            </button>
          </div>
        </div>

        <div className="mt-4 p-3 bg-gray-50 border border-gray-200 rounded text-xs text-gray-600">
          <p className="font-medium mb-1">Note:</p>
          <ul className="list-disc list-inside space-y-1">
            <li>Leave blank if API_KEY is not configured in the backend (.env)</li>
            <li>API key is stored only in your browser (localStorage)</li>
            <li>Never share your API key with others</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
