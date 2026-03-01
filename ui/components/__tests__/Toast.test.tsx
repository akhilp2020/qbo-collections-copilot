import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import Toast from "../Toast";

describe("Toast", () => {
  const mockOnClose = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("should render toast message", () => {
    render(<Toast message="Test message" type="success" onClose={mockOnClose} />);
    expect(screen.getByText("Test message")).toBeInTheDocument();
  });

  it("should apply success background color", () => {
    render(<Toast message="Success" type="success" onClose={mockOnClose} />);
    const toast = screen.getByText("Success").parentElement;
    expect(toast?.className).toContain("bg-green-500");
  });

  it("should apply error background color", () => {
    render(<Toast message="Error" type="error" onClose={mockOnClose} />);
    const toast = screen.getByText("Error").parentElement;
    expect(toast?.className).toContain("bg-red-500");
  });

  it("should apply info background color", () => {
    render(<Toast message="Info" type="info" onClose={mockOnClose} />);
    const toast = screen.getByText("Info").parentElement;
    expect(toast?.className).toContain("bg-blue-500");
  });

  it("should call onClose when close button is clicked", () => {
    render(<Toast message="Test" type="success" onClose={mockOnClose} />);
    const closeButton = screen.getByText("✕");
    fireEvent.click(closeButton);
    expect(mockOnClose).toHaveBeenCalledTimes(1);
  });

  it("should auto-close after default duration (3000ms)", () => {
    render(<Toast message="Test" type="success" onClose={mockOnClose} />);

    expect(mockOnClose).not.toHaveBeenCalled();

    vi.advanceTimersByTime(3000);

    expect(mockOnClose).toHaveBeenCalledTimes(1);
  });

  it("should auto-close after custom duration", () => {
    render(<Toast message="Test" type="success" onClose={mockOnClose} duration={5000} />);

    vi.advanceTimersByTime(3000);
    expect(mockOnClose).not.toHaveBeenCalled();

    vi.advanceTimersByTime(2000);
    expect(mockOnClose).toHaveBeenCalledTimes(1);
  });

  it("should clean up timer on unmount", () => {
    const { unmount } = render(<Toast message="Test" type="success" onClose={mockOnClose} />);

    unmount();
    vi.advanceTimersByTime(3000);

    // Should not be called because timer was cleaned up
    expect(mockOnClose).not.toHaveBeenCalled();
  });
});
