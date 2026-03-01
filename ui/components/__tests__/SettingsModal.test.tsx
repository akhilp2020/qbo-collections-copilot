import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import SettingsModal from "../SettingsModal";
import * as storage from "@/lib/storage";
import * as apiClient from "@/lib/apiClient";

// Mock the storage and apiClient modules
vi.mock("@/lib/storage");
vi.mock("@/lib/apiClient");

describe("SettingsModal", () => {
  const mockOnClose = vi.fn();

  const mockPlaybookData = {
    system_prompt: "Test system prompt",
    router_prompt: "Test router prompt",
    composer_prompt: "Test composer prompt with do not invent facts",
    tone_prefs_json: '{"friendly_max_days": 7}',
    updated_at: "2024-01-01T00:00:00Z",
  };

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();

    // Default mock implementations
    vi.mocked(storage.getApiKey).mockReturnValue(null);
    vi.mocked(storage.setApiKey).mockImplementation(() => {});
    vi.mocked(storage.clearApiKey).mockImplementation(() => {});
    vi.mocked(storage.getUseLlmPreference).mockReturnValue(true);
    vi.mocked(storage.setUseLlmPreference).mockImplementation(() => {});
    vi.mocked(apiClient.apiClient).mockResolvedValue({
      ok: true,
      json: async () => ({
        llm_enabled: true,
        openai_model: "fake-model",
        allow_ui_toggle: true,
      }),
    } as Response);
  });

  describe("Rendering", () => {
    it("should not render when isOpen is false", () => {
      render(<SettingsModal isOpen={false} onClose={mockOnClose} />);
      expect(screen.queryByText("Settings")).not.toBeInTheDocument();
    });

    it("should render when isOpen is true", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);
      expect(screen.getByText("Settings")).toBeInTheDocument();
    });

    it("should render both tabs", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);
      expect(screen.getByText("Connection & Security")).toBeInTheDocument();
      expect(screen.getByText("Copilot Instructions")).toBeInTheDocument();
    });

    it("should render Connection tab content by default", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);
      expect(screen.getByText("API Key")).toBeInTheDocument();
      expect(screen.getByPlaceholderText("Enter API key...")).toBeInTheDocument();
    });

    it("should call onClose when close button is clicked", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);
      const closeButton = screen.getByText("×");
      fireEvent.click(closeButton);
      expect(mockOnClose).toHaveBeenCalledTimes(1);
    });
  });

  describe("Connection & Security Tab", () => {
    it("should show 'Enter API key' message when no API key is configured", () => {
      vi.mocked(storage.getApiKey).mockReturnValue(null);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);
      expect(screen.getByText(/Enter your API key to access protected backend endpoints/)).toBeInTheDocument();
    });

    it("should show 'API key is configured' message when API key exists", () => {
      vi.mocked(storage.getApiKey).mockReturnValue("test-key");

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);
      expect(screen.getByText("✓ API key is configured")).toBeInTheDocument();
    });

    it("should toggle API key visibility", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const input = screen.getByPlaceholderText("Enter API key...") as HTMLInputElement;
      expect(input.type).toBe("password");

      const showButton = screen.getByText("Show");
      fireEvent.click(showButton);
      expect(input.type).toBe("text");

      const hideButton = screen.getByText("Hide");
      fireEvent.click(hideButton);
      expect(input.type).toBe("password");
    });

    it("should save API key to localStorage", () => {
      const mockSetApiKey = vi.fn();
      vi.mocked(storage.setApiKey).mockImplementation(mockSetApiKey);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const input = screen.getByPlaceholderText("Enter API key...");
      const saveButton = screen.getByText("Save");

      fireEvent.change(input, { target: { value: "my-secret-key" } });
      fireEvent.click(saveButton);

      expect(mockSetApiKey).toHaveBeenCalledWith("my-secret-key");
    });

    it("should clear API key from localStorage", () => {
      const mockClearApiKey = vi.fn();
      vi.mocked(storage.getApiKey).mockReturnValue("test-key");
      vi.mocked(storage.clearApiKey).mockImplementation(mockClearApiKey);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const clearButton = screen.getByText("Clear");
      fireEvent.click(clearButton);

      expect(mockClearApiKey).toHaveBeenCalledTimes(1);
    });

    it("should disable save button when input is empty", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const saveButton = screen.getByText("Save") as HTMLButtonElement;
      expect(saveButton.disabled).toBe(true);
    });

    it("should enable save button when input has value", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const input = screen.getByPlaceholderText("Enter API key...");
      fireEvent.change(input, { target: { value: "my-key" } });

      const saveButton = screen.getByText("Save") as HTMLButtonElement;
      expect(saveButton.disabled).toBe(false);
    });

    it("should persist use_llm toggle preference", async () => {
      const mockSetUseLlmPreference = vi.fn();
      vi.mocked(storage.setUseLlmPreference).mockImplementation(mockSetUseLlmPreference);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      await waitFor(() => {
        expect(screen.getByText(/LLM available:/)).toBeInTheDocument();
      });

      const toggle = screen.getByLabelText("Use LLM (when available)") as HTMLInputElement;
      expect(toggle.checked).toBe(true);
      fireEvent.click(toggle);
      expect(toggle.checked).toBe(false);

      fireEvent.click(screen.getByText("Save Mode"));
      expect(mockSetUseLlmPreference).toHaveBeenCalledWith(false);
    });

    it("should disable use_llm toggle when llm is unavailable", async () => {
      vi.mocked(apiClient.apiClient).mockResolvedValue({
        ok: true,
        json: async () => ({
          llm_enabled: false,
          openai_model: null,
          allow_ui_toggle: true,
        }),
      } as Response);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      await waitFor(() => {
        expect(screen.getByTestId("llm-availability-value")).toHaveTextContent("No");
      });
      const toggle = screen.getByLabelText("Use LLM (when available)") as HTMLInputElement;
      expect(toggle.disabled).toBe(true);
      expect(
        screen.getByText("LLM not available (server not configured). Falling back to deterministic.")
      ).toBeInTheDocument();
    });

    it("should enable use_llm toggle when llm is available", async () => {
      vi.mocked(apiClient.apiClient).mockResolvedValue({
        ok: true,
        json: async () => ({
          llm_enabled: true,
          openai_model: "gpt-test",
          allow_ui_toggle: true,
        }),
      } as Response);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      await waitFor(() => {
        expect(screen.getByTestId("llm-availability-value")).toHaveTextContent("Yes");
      });

      const toggle = screen.getByLabelText("Use LLM (when available)") as HTMLInputElement;
      expect(toggle.disabled).toBe(false);
    });
  });

  describe("Copilot Instructions Tab", () => {
    beforeEach(() => {
      vi.mocked(apiClient.getPlaybook).mockResolvedValue(mockPlaybookData);
    });

    it("should load playbook when switching to Instructions tab", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(apiClient.getPlaybook).toHaveBeenCalledTimes(1);
      });
    });

    it("should display playbook fields after loading", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
        expect(screen.getByDisplayValue("Test router prompt")).toBeInTheDocument();
        expect(screen.getByDisplayValue(/Test composer prompt/)).toBeInTheDocument();
        expect(screen.getByDisplayValue('{"friendly_max_days": 7}')).toBeInTheDocument();
      });
    });

    it("should show skeleton loader while loading playbook", async () => {
      vi.mocked(apiClient.getPlaybook).mockImplementation(
        () => new Promise((resolve) => setTimeout(() => resolve(mockPlaybookData), 100))
      );

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      // Should show loading skeleton
      await waitFor(() => {
        const skeletons = document.querySelectorAll(".animate-pulse");
        expect(skeletons.length).toBeGreaterThan(0);
      });
    });

    it("should allow editing playbook fields", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const systemPromptInput = screen.getByDisplayValue("Test system prompt") as HTMLTextAreaElement;
      fireEvent.change(systemPromptInput, { target: { value: "Updated system prompt" } });

      expect(systemPromptInput.value).toBe("Updated system prompt");
    });

    it("should display character count for prompts", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        // "Test system prompt" has 18 characters
        const characterCounts = screen.queryAllByText(/\d+ \/ 10,000 characters/);
        expect(characterCounts.length).toBeGreaterThan(0);
      });
    });

    it("should show warning when grounding language is missing", async () => {
      const playbookWithoutGrounding = {
        ...mockPlaybookData,
        composer_prompt: "Test prompt without grounding keywords",
      };
      vi.mocked(apiClient.getPlaybook).mockResolvedValue(playbookWithoutGrounding);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByText(/Grounding Warning/)).toBeInTheDocument();
        expect(screen.getByText(/may be missing grounding language/)).toBeInTheDocument();
      });
    });

    it("should not show grounding warning when grounding language is present", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.queryByText(/Grounding Warning/)).not.toBeInTheDocument();
      });
    });

    it("should validate JSON in tone_prefs field", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue('{"friendly_max_days": 7}')).toBeInTheDocument();
      });

      const tonePrefsInput = screen.getByDisplayValue('{"friendly_max_days": 7}');
      fireEvent.change(tonePrefsInput, { target: { value: "invalid json" } });

      await waitFor(() => {
        expect(screen.getByText("Invalid JSON format")).toBeInTheDocument();
      });
    });

    it("should disable save button when JSON is invalid", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue('{"friendly_max_days": 7}')).toBeInTheDocument();
      });

      const tonePrefsInput = screen.getByDisplayValue('{"friendly_max_days": 7}');
      fireEvent.change(tonePrefsInput, { target: { value: "invalid json" } });

      await waitFor(() => {
        const saveButton = screen.getByText("Save Changes") as HTMLButtonElement;
        expect(saveButton.disabled).toBe(true);
      });
    });

    it("should save playbook changes", async () => {
      const mockUpdatePlaybook = vi.fn().mockResolvedValue({
        ...mockPlaybookData,
        system_prompt: "Updated system prompt",
      });
      vi.mocked(apiClient.updatePlaybook).mockImplementation(mockUpdatePlaybook);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const systemPromptInput = screen.getByDisplayValue("Test system prompt");
      fireEvent.change(systemPromptInput, { target: { value: "Updated system prompt" } });

      const saveButton = screen.getByText("Save Changes");
      fireEvent.click(saveButton);

      await waitFor(() => {
        expect(mockUpdatePlaybook).toHaveBeenCalledWith({
          system_prompt: "Updated system prompt",
          router_prompt: "Test router prompt",
          composer_prompt: "Test composer prompt with do not invent facts",
          tone_prefs_json: '{"friendly_max_days": 7}',
        });
      });
    });

    it("should show toast on successful save", async () => {
      vi.mocked(apiClient.updatePlaybook).mockResolvedValue(mockPlaybookData);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const saveButton = screen.getByText("Save Changes");
      fireEvent.click(saveButton);

      await waitFor(() => {
        expect(screen.getByText("Playbook saved successfully")).toBeInTheDocument();
      });
    });

    it("should show toast on save error", async () => {
      vi.mocked(apiClient.updatePlaybook).mockRejectedValue(new Error("Network error"));

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const saveButton = screen.getByText("Save Changes");
      fireEvent.click(saveButton);

      await waitFor(() => {
        expect(screen.getByText("Network error")).toBeInTheDocument();
      });
    });

    it("should reset playbook to defaults with confirmation", async () => {
      const mockResetPlaybook = vi.fn().mockResolvedValue({
        system_prompt: "Default system prompt",
        router_prompt: "Default router prompt",
        composer_prompt: "Default composer prompt",
        tone_prefs_json: null,
        updated_at: "2024-01-02T00:00:00Z",
      });
      vi.mocked(apiClient.resetPlaybook).mockImplementation(mockResetPlaybook);

      // Mock window.confirm
      const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const resetButton = screen.getByText("Reset to Defaults");
      fireEvent.click(resetButton);

      expect(confirmSpy).toHaveBeenCalledWith("Reset all instructions to defaults? This cannot be undone.");

      await waitFor(() => {
        expect(mockResetPlaybook).toHaveBeenCalledTimes(1);
        expect(screen.getByDisplayValue("Default system prompt")).toBeInTheDocument();
      });

      confirmSpy.mockRestore();
    });

    it("should not reset playbook if user cancels confirmation", async () => {
      const mockResetPlaybook = vi.fn();
      vi.mocked(apiClient.resetPlaybook).mockImplementation(mockResetPlaybook);

      // Mock window.confirm to return false
      const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const resetButton = screen.getByText("Reset to Defaults");
      fireEvent.click(resetButton);

      expect(mockResetPlaybook).not.toHaveBeenCalled();

      confirmSpy.mockRestore();
    });

    it("should show last updated timestamp", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByText(/Last updated:/)).toBeInTheDocument();
      });
    });

    it("should display loading state on save", async () => {
      vi.mocked(apiClient.updatePlaybook).mockImplementation(
        () => new Promise((resolve) => setTimeout(() => resolve(mockPlaybookData), 100))
      );

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const saveButton = screen.getByText("Save Changes");
      fireEvent.click(saveButton);

      await waitFor(() => {
        expect(screen.getByText("Saving...")).toBeInTheDocument();
      });
    });

    it("should display loading state on reset", async () => {
      vi.mocked(apiClient.resetPlaybook).mockImplementation(
        () => new Promise((resolve) => setTimeout(() => resolve(mockPlaybookData), 100))
      );

      const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);

      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByDisplayValue("Test system prompt")).toBeInTheDocument();
      });

      const resetButton = screen.getByText("Reset to Defaults");
      fireEvent.click(resetButton);

      await waitFor(() => {
        expect(screen.getByText("Resetting...")).toBeInTheDocument();
      });

      confirmSpy.mockRestore();
    });
  });

  describe("Tab Navigation", () => {
    it("should switch between tabs", async () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      // Should start on Connection tab
      expect(screen.getByText("API Key")).toBeInTheDocument();

      // Switch to Instructions tab
      const instructionsTab = screen.getByText("Copilot Instructions");
      fireEvent.click(instructionsTab);

      await waitFor(() => {
        expect(screen.getByText(/Important/)).toBeInTheDocument();
      });

      // Switch back to Connection tab
      const connectionTab = screen.getByText("Connection & Security");
      fireEvent.click(connectionTab);

      expect(screen.getByText("API Key")).toBeInTheDocument();
    });

    it("should apply active styles to current tab", () => {
      render(<SettingsModal isOpen={true} onClose={mockOnClose} />);

      const connectionTab = screen.getByText("Connection & Security");
      const instructionsTab = screen.getByText("Copilot Instructions");

      // Connection tab should be active by default
      expect(connectionTab.className).toContain("border-blue-600");
      expect(instructionsTab.className).toContain("border-transparent");

      // Switch to Instructions tab
      fireEvent.click(instructionsTab);

      expect(instructionsTab.className).toContain("border-blue-600");
      expect(connectionTab.className).toContain("border-transparent");
    });
  });
});
