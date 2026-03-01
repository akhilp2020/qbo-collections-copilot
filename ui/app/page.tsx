"use client";

import { useEffect, useState } from "react";
import ChatPanel from "@/components/ChatPanel";
import ArtifactPanel from "@/components/ArtifactPanel";
import SettingsModal from "@/components/SettingsModal";
import StatusBar from "@/components/StatusBar";
import { sendChatMessage, convertArtifact, formatChatItems } from "@/lib/chatApi";
import { apiClient } from "@/lib/apiClient";
import { getUseLlmPreference } from "@/lib/storage";
import type { ChatState, Message } from "@/types";

export default function Home() {
  const [state, setState] = useState<ChatState>({
    messages: [],
    artifact: { type: "none" },
    lastSelectedInvoiceId: null,
  });

  const [isLoading, setIsLoading] = useState(false);
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [modeLabel, setModeLabel] = useState("Deterministic");

  useEffect(() => {
    setModeLabel(getUseLlmPreference() ? "LLM" : "Deterministic");
  }, []);

  const handleSendMessage = async (userMessage: string) => {
    // Add user message to chat immediately
    const userMsg: Message = {
      id: Date.now().toString(),
      role: "user",
      content: userMessage,
    };

    setState((prev) => ({
      ...prev,
      messages: [...prev.messages, userMsg],
    }));

    setIsLoading(true);

    try {
      // Call backend API
      const response = await sendChatMessage(userMessage);

      // Format chat items into message text if present
      let assistantMessageContent = response.assistant_message;
      if (response.chat_items.length > 0) {
        const itemsList = formatChatItems(response.chat_items);
        assistantMessageContent += "\n\n" + itemsList;
      }

      // Create assistant message
      const assistantMsg: Message = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: assistantMessageContent,
      };

      // Convert artifact
      const artifact = convertArtifact(response.artifact);
      const pipeline = response.meta?.pipeline;
      if (pipeline === "llm") {
        setModeLabel("LLM");
      } else if (pipeline === "deterministic") {
        setModeLabel("Deterministic");
      }

      // Update state with response
      setState((prev) => ({
        messages: [...prev.messages, assistantMsg],
        artifact: artifact,
        lastSelectedInvoiceId: response.context.selected_invoice_id,
      }));
    } catch (error) {
      // Show error in chat
      const errorMsg: Message = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: `Error: ${error instanceof Error ? error.message : "Unknown error"}. ${
          error instanceof Error && error.message.includes("API key")
            ? "Please check your API key in settings."
            : ""
        }`,
      };

      setState((prev) => ({
        ...prev,
        messages: [...prev.messages, errorMsg],
      }));
    } finally {
      setIsLoading(false);
    }
  };

  const handleSync = async () => {
    setIsSyncing(true);
    try {
      const response = await apiClient("/api/qbo/sync", { method: "POST" });

      if (response.ok) {
        const result = await response.json();
        // Show success message in chat
        const successMsg: Message = {
          id: Date.now().toString(),
          role: "assistant",
          content: `Sync complete! Synced ${result.invoices_upserted} invoices and ${result.customers_upserted} customers.`,
        };
        setState((prev) => ({
          ...prev,
          messages: [...prev.messages, successMsg],
        }));
      } else {
        const error = await response.json().catch(() => ({ detail: "Sync failed" }));
        // Show error message in chat
        const errorMsg: Message = {
          id: Date.now().toString(),
          role: "assistant",
          content: `Sync failed: ${error.detail || "Unknown error"}`,
        };
        setState((prev) => ({
          ...prev,
          messages: [...prev.messages, errorMsg],
        }));
      }
    } catch (error) {
      const errorMsg: Message = {
        id: Date.now().toString(),
        role: "assistant",
        content: `Sync error: ${error instanceof Error ? error.message : "Unknown error"}`,
      };
      setState((prev) => ({
        ...prev,
        messages: [...prev.messages, errorMsg],
      }));
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="h-screen flex flex-col bg-gray-50">
      {/* Settings Modal */}
      <SettingsModal isOpen={showSettingsModal} onClose={() => setShowSettingsModal(false)} />

      {/* Status Bar */}
      <StatusBar onSyncClick={handleSync} isSyncing={isSyncing} />

      {/* Main Content */}
      <div className="flex-1 flex flex-col md:flex-row overflow-hidden">

      {/* Left Panel: Latest Output (Artifact) */}
      <div className="w-full md:w-[55%] border-r border-gray-300 bg-white flex flex-col">
        <div className="border-b border-gray-300 px-6 py-4 bg-gray-100 flex justify-between items-center">
          <h1 className="text-lg font-semibold text-gray-800">Latest Output</h1>
        </div>
        <ArtifactPanel
          artifact={state.artifact}
          onDraftEmail={() => handleSendMessage("draft reminder email")}
          onShowPdf={() => handleSendMessage("show pdf")}
        />
      </div>

      {/* Right Panel: Chat */}
      <div className="w-full md:w-[45%] flex flex-col bg-white">
        <div className="border-b border-gray-300 px-6 py-4 bg-gray-100 flex justify-between items-center">
          <div className="flex flex-col">
            <h1 className="text-lg font-semibold text-gray-800">Chat</h1>
            <p className="text-xs text-gray-500">Mode: {modeLabel}</p>
          </div>
          <button
            onClick={() => setShowSettingsModal(true)}
            className="px-3 py-1.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
            title="Settings"
          >
            ⚙️ Settings
          </button>
        </div>
        <ChatPanel
          messages={state.messages}
          onSendMessage={handleSendMessage}
          isLoading={isLoading}
        />
      </div>
      </div>
    </div>
  );
}
