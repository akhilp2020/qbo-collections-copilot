"use client";

import { useEffect, useState } from "react";
import {
  getApiKey,
  setApiKey as saveApiKey,
  clearApiKey,
  getUseLlmPreference,
  setUseLlmPreference,
} from "@/lib/storage";
import { getPlaybook, updatePlaybook, resetPlaybook, PlaybookData } from "@/lib/apiClient";
import Toast, { ToastType } from "./Toast";

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

type TabType = "connection" | "instructions";

interface StatusResponse {
  llm_enabled?: boolean;
  llm_provider?: string;
  openai_model?: string | null;
  allow_ui_toggle?: boolean;
}

export default function SettingsModal({ isOpen, onClose }: SettingsModalProps) {
  const [activeTab, setActiveTab] = useState<TabType>("connection");

  // API Key state
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [showApiKey, setShowApiKey] = useState(false);
  const [hasApiKey, setHasApiKey] = useState(false);
  const [isTestingConnection, setIsTestingConnection] = useState(false);
  const [useLlmPreference, setUseLlmPreferenceState] = useState(true);
  const [llmStatus, setLlmStatus] = useState<StatusResponse | null>(null);
  const [isLoadingLlmStatus, setIsLoadingLlmStatus] = useState(false);

  // Playbook state
  const [playbook, setPlaybook] = useState<PlaybookData | null>(null);
  const [isLoadingPlaybook, setIsLoadingPlaybook] = useState(false);
  const [isSavingPlaybook, setIsSavingPlaybook] = useState(false);
  const [isResetting, setIsResetting] = useState(false);

  // Toast state
  const [toast, setToast] = useState<{
    message: string;
    type: ToastType;
  } | null>(null);

  // Form validation
  const [tonePrefsError, setTonePrefsError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      // Check if API key exists
      const currentKey = getApiKey();
      setHasApiKey(!!currentKey);
      setApiKeyInput("");
      setUseLlmPreferenceState(getUseLlmPreference());
      loadStatus();

      // Load playbook when modal opens
      if (activeTab === "instructions") {
        loadPlaybook();
      }
    }
  }, [isOpen, activeTab]);

  const loadStatus = async () => {
    setIsLoadingLlmStatus(true);
    try {
      const { apiClient } = await import("@/lib/apiClient");
      const response = await apiClient("/api/status");
      if (response.ok) {
        const data = await response.json();
        setLlmStatus(data);
      } else {
        setLlmStatus(null);
      }
    } catch {
      setLlmStatus(null);
    } finally {
      setIsLoadingLlmStatus(false);
    }
  };

  const loadPlaybook = async () => {
    setIsLoadingPlaybook(true);
    try {
      const data = await getPlaybook();
      setPlaybook(data);
      setTonePrefsError(null);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to load playbook";
      setToast({ message, type: "error" });
    } finally {
      setIsLoadingPlaybook(false);
    }
  };

  const handleSaveApiKey = () => {
    if (apiKeyInput.trim()) {
      saveApiKey(apiKeyInput.trim());
      setHasApiKey(true);
      setApiKeyInput("");
      setToast({ message: "API key saved successfully", type: "success" });
    }
  };

  const handleClearApiKey = () => {
    clearApiKey();
    setHasApiKey(false);
    setApiKeyInput("");
    setToast({ message: "API key cleared", type: "info" });
  };

  const handleSaveCopilotMode = () => {
    setUseLlmPreference(useLlmPreference);
    setToast({ message: "Copilot mode preference saved", type: "success" });
  };

  const handleTestConnection = async () => {
    setIsTestingConnection(true);
    try {
      // Import apiClient dynamically to avoid circular deps
      const { apiClient } = await import("@/lib/apiClient");
      const response = await apiClient("/api/status");

      if (response.ok) {
        setToast({ message: "Connection successful! API key is valid.", type: "success" });
      } else if (response.status === 401) {
        setToast({ message: "Connection failed: Invalid or missing API key", type: "error" });
      } else {
        setToast({ message: `Connection failed: HTTP ${response.status}`, type: "error" });
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Connection failed";
      setToast({ message: `Connection test failed: ${message}`, type: "error" });
    } finally {
      setIsTestingConnection(false);
    }
  };

  const validateTonePrefs = (value: string | null): boolean => {
    if (!value) return true;

    try {
      JSON.parse(value);
      setTonePrefsError(null);
      return true;
    } catch {
      setTonePrefsError("Invalid JSON format");
      return false;
    }
  };

  const handleSavePlaybook = async () => {
    if (!playbook) return;

    // Validate tone prefs
    if (!validateTonePrefs(playbook.tone_prefs_json)) {
      return;
    }

    setIsSavingPlaybook(true);
    try {
      const updated = await updatePlaybook({
        system_prompt: playbook.system_prompt,
        router_prompt: playbook.router_prompt,
        composer_prompt: playbook.composer_prompt,
        tone_prefs_json: playbook.tone_prefs_json,
      });
      setPlaybook(updated);
      setToast({ message: "Playbook saved successfully", type: "success" });
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to save playbook";
      setToast({ message, type: "error" });
    } finally {
      setIsSavingPlaybook(false);
    }
  };

  const handleResetPlaybook = async () => {
    if (!confirm("Reset all instructions to defaults? This cannot be undone.")) {
      return;
    }

    setIsResetting(true);
    try {
      const defaults = await resetPlaybook();
      setPlaybook(defaults);
      setToast({ message: "Playbook reset to defaults", type: "success" });
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to reset playbook";
      setToast({ message, type: "error" });
    } finally {
      setIsResetting(false);
    }
  };

  const handlePlaybookChange = (field: keyof PlaybookData, value: string) => {
    if (!playbook) return;
    setPlaybook({ ...playbook, [field]: value });

    // Validate tone prefs on change
    if (field === "tone_prefs_json") {
      validateTonePrefs(value);
    }
  };

  if (!isOpen) return null;

  const hasGroundingLanguage =
    playbook?.composer_prompt?.toLowerCase().includes("do not invent") ||
    playbook?.composer_prompt?.toLowerCase().includes("use only facts") ||
    playbook?.composer_prompt?.toLowerCase().includes("factpack");

  return (
    <>
      <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
        <div className="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] flex flex-col">
          {/* Header */}
          <div className="border-b border-gray-300 px-6 py-4 flex justify-between items-center">
            <h2 className="text-xl font-semibold text-gray-800">Settings</h2>
            <button
              onClick={onClose}
              className="text-gray-500 hover:text-gray-700 text-2xl leading-none"
            >
              ×
            </button>
          </div>

          {/* Tabs */}
          <div className="border-b border-gray-200 px-6">
            <div className="flex gap-4">
              <button
                onClick={() => setActiveTab("connection")}
                className={`py-3 px-4 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === "connection"
                    ? "border-blue-600 text-blue-600"
                    : "border-transparent text-gray-600 hover:text-gray-800"
                }`}
              >
                Connection & Security
              </button>
              <button
                onClick={() => setActiveTab("instructions")}
                className={`py-3 px-4 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === "instructions"
                    ? "border-blue-600 text-blue-600"
                    : "border-transparent text-gray-600 hover:text-gray-800"
                }`}
              >
                Copilot Instructions
              </button>
            </div>
          </div>

          {/* Content */}
          <div className="flex-1 overflow-y-auto p-6">
            {activeTab === "connection" && (
              <div className="space-y-6">
                <div>
                  <h3 className="text-lg font-medium text-gray-800 mb-4">API Key</h3>
                  <p className="text-sm text-gray-600 mb-3">
                    {hasApiKey
                      ? "API key is configured. Enter a new key to update."
                      : "Enter your API key to access protected backend endpoints."}
                  </p>

                  {hasApiKey && (
                    <div className="mb-3 p-2 bg-green-50 border border-green-200 rounded text-sm text-green-700">
                      ✓ API key is configured
                    </div>
                  )}

                  <div className="flex gap-2">
                    <div className="flex-1 relative">
                      <input
                        type={showApiKey ? "text" : "password"}
                        value={apiKeyInput}
                        onChange={(e) => setApiKeyInput(e.target.value)}
                        placeholder={hasApiKey ? "Enter new API key..." : "Enter API key..."}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm"
                      />
                      <button
                        onClick={() => setShowApiKey(!showApiKey)}
                        className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-700 text-xs"
                      >
                        {showApiKey ? "Hide" : "Show"}
                      </button>
                    </div>
                    <button
                      onClick={handleSaveApiKey}
                      disabled={!apiKeyInput.trim()}
                      className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
                    >
                      Save
                    </button>
                    {hasApiKey && (
                      <button
                        onClick={handleClearApiKey}
                        className="px-4 py-2 text-sm font-medium text-red-600 hover:text-red-700 border border-red-300 rounded-md hover:bg-red-50 transition-colors"
                      >
                        Clear
                      </button>
                    )}
                  </div>

                  <div className="mt-4 p-3 bg-gray-50 border border-gray-200 rounded text-xs text-gray-600">
                    <p className="font-medium mb-1">Note:</p>
                    <ul className="list-disc list-inside space-y-1">
                      <li>Leave blank if API_KEY is not configured in the backend</li>
                      <li>API key is stored only in your browser (localStorage)</li>
                      <li>Never share your API key with others</li>
                    </ul>
                  </div>
                </div>

                <div>
                  <h3 className="text-lg font-medium text-gray-800 mb-4">Connection Test</h3>
                  <p className="text-sm text-gray-600 mb-3">
                    Test if your API key is valid and the backend is reachable.
                  </p>
                  <button
                    onClick={handleTestConnection}
                    disabled={isTestingConnection}
                    className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
                  >
                    {isTestingConnection ? "Testing..." : "Test Connection"}
                  </button>
                </div>

                <div>
                  <h3 className="text-lg font-medium text-gray-800 mb-4">Copilot Mode</h3>
                  <p className="text-sm text-gray-600 mb-3">
                    Choose whether chat requests should ask the backend to use LLM when available.
                  </p>

                  <div className="p-3 border border-gray-200 rounded-md bg-gray-50 mb-3 text-sm">
                    {isLoadingLlmStatus ? (
                      <p className="text-gray-600">Checking LLM availability...</p>
                    ) : (
                      <>
                        <p className="text-gray-700">
                          <span className="font-medium">LLM available:</span>{" "}
                          <span data-testid="llm-availability-value">
                            {llmStatus?.llm_enabled ? "Yes" : "No"}
                          </span>
                        </p>
                        <p className="text-gray-700">
                          <span className="font-medium">Model:</span>{" "}
                          {llmStatus?.openai_model || "N/A"}
                        </p>
                      </>
                    )}
                  </div>

                  <label className="flex items-center gap-3 mb-2">
                    <input
                      type="checkbox"
                      checked={useLlmPreference}
                      onChange={(e) => setUseLlmPreferenceState(e.target.checked)}
                      disabled={!llmStatus?.llm_enabled}
                      className="h-4 w-4 text-blue-600 border-gray-300 rounded disabled:opacity-50"
                    />
                    <span className="text-sm font-medium text-gray-800">Use LLM (when available)</span>
                  </label>

                  {!llmStatus?.llm_enabled && (
                    <p className="text-xs text-amber-700 mb-3">
                      LLM not available (server not configured). Falling back to deterministic.
                    </p>
                  )}

                  <button
                    onClick={handleSaveCopilotMode}
                    className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 transition-colors"
                  >
                    Save Mode
                  </button>
                </div>
              </div>
            )}

            {activeTab === "instructions" && (
              <div className="space-y-6">
                <div className="bg-blue-50 border border-blue-200 rounded p-4 text-sm text-blue-800">
                  <p className="font-medium mb-1">⚠️ Important</p>
                  <p>
                    These instructions affect how the copilot responds. Changes take effect
                    immediately. Use &quot;Reset to Defaults&quot; if something breaks.
                  </p>
                </div>

                {!hasGroundingLanguage && playbook && (
                  <div className="bg-yellow-50 border border-yellow-200 rounded p-4 text-sm text-yellow-800">
                    <p className="font-medium mb-1">⚠️ Grounding Warning</p>
                    <p>
                      Your composer prompt may be missing grounding language (e.g., &quot;do not invent&quot;,
                      &quot;use only facts&quot;). This could lead to hallucinations.
                    </p>
                  </div>
                )}

                {isLoadingPlaybook ? (
                  <div className="space-y-4">
                    <div className="h-20 bg-gray-200 rounded animate-pulse" />
                    <div className="h-32 bg-gray-200 rounded animate-pulse" />
                    <div className="h-32 bg-gray-200 rounded animate-pulse" />
                  </div>
                ) : playbook ? (
                  <>
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">
                        System Prompt
                      </label>
                      <textarea
                        value={playbook.system_prompt}
                        onChange={(e) => handlePlaybookChange("system_prompt", e.target.value)}
                        rows={3}
                        maxLength={10000}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm font-mono"
                      />
                      <p className="text-xs text-gray-500 mt-1">
                        {playbook.system_prompt.length} / 10,000 characters
                      </p>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">
                        Router Prompt
                      </label>
                      <textarea
                        value={playbook.router_prompt}
                        onChange={(e) => handlePlaybookChange("router_prompt", e.target.value)}
                        rows={8}
                        maxLength={10000}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm font-mono"
                      />
                      <p className="text-xs text-gray-500 mt-1">
                        {playbook.router_prompt.length} / 10,000 characters
                      </p>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">
                        Composer Prompt
                      </label>
                      <textarea
                        value={playbook.composer_prompt}
                        onChange={(e) => handlePlaybookChange("composer_prompt", e.target.value)}
                        rows={8}
                        maxLength={10000}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm font-mono"
                      />
                      <p className="text-xs text-gray-500 mt-1">
                        {playbook.composer_prompt.length} / 10,000 characters
                      </p>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">
                        Tone Preferences (JSON)
                      </label>
                      <textarea
                        value={playbook.tone_prefs_json || ""}
                        onChange={(e) => handlePlaybookChange("tone_prefs_json", e.target.value)}
                        rows={4}
                        maxLength={5000}
                        className={`w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 text-sm font-mono ${
                          tonePrefsError
                            ? "border-red-500 focus:ring-red-500"
                            : "border-gray-300 focus:ring-blue-500"
                        }`}
                      />
                      {tonePrefsError && (
                        <p className="text-xs text-red-500 mt-1">{tonePrefsError}</p>
                      )}
                      <p className="text-xs text-gray-500 mt-1">
                        Optional JSON object with tone preferences
                      </p>
                    </div>

                    <div className="text-xs text-gray-500">
                      <strong>Last updated:</strong>{" "}
                      {new Date(playbook.updated_at).toLocaleString()}
                    </div>
                  </>
                ) : (
                  <div className="text-center py-8 text-gray-500">
                    <p>Click &quot;Load&quot; to fetch playbook</p>
                    <button
                      onClick={loadPlaybook}
                      className="mt-4 px-4 py-2 text-sm font-medium text-blue-600 border border-blue-300 rounded-md hover:bg-blue-50 transition-colors"
                    >
                      Load Playbook
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Footer */}
          {activeTab === "instructions" && playbook && (
            <div className="border-t border-gray-300 px-6 py-4 flex justify-between">
              <button
                onClick={handleResetPlaybook}
                disabled={isResetting}
                className="px-4 py-2 text-sm font-medium text-red-600 hover:text-red-700 border border-red-300 rounded-md hover:bg-red-50 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {isResetting ? "Resetting..." : "Reset to Defaults"}
              </button>
              <div className="flex gap-2">
                <button
                  onClick={onClose}
                  className="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-md hover:bg-gray-200 transition-colors"
                >
                  Close
                </button>
                <button
                  onClick={handleSavePlaybook}
                  disabled={isSavingPlaybook || !!tonePrefsError}
                  className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
                >
                  {isSavingPlaybook ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {toast && (
        <Toast
          message={toast.message}
          type={toast.type}
          onClose={() => setToast(null)}
        />
      )}
    </>
  );
}
