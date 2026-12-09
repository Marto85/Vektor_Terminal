import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom";
import apiClient from "../api/client";
import GurusTab from "../components/GurusTab";

vi.mock("../api/client", () => ({
  default: {
    get: vi.fn(),
  },
}));

describe("GurusTab & GuruDetailView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renderiza las 4 categorías y filtra por nombre de referente (Ackman)", async () => {
    apiClient.get.mockResolvedValueOnce({
      data: {
        categories: [
          {
            id: "garp",
            title: "GARP",
            subtitle: "Long-term compounders",
            total: 2,
            items: [
              { cik: "0001067983", fund_name: "Berkshire Hathaway Inc.", manager_name: "Warren Buffett", category: "garp" },
              { cik: "0001336528", fund_name: "Pershing Square Capital Management, L.P.", manager_name: "Bill Ackman", category: "garp" },
            ],
          },
          { id: "value", title: "Valor", subtitle: "Deep value", total: 0, items: [] },
          { id: "aggressive_growth", title: "Crecimiento agresivo", subtitle: "High-conviction", total: 0, items: [] },
          { id: "other", title: "Otro", subtitle: "Activist & macro", total: 0, items: [] },
        ],
      },
    });

    const onSelectGuru = vi.fn();
    render(<GurusTab onSelectGuru={onSelectGuru} onSelectTicker={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText("Pershing Square Capital Management, L.P.")).toBeInTheDocument();
      expect(screen.getByText("Bill Ackman")).toBeInTheDocument();
    });

    const input = screen.getByPlaceholderText(/Buscar por fondo o referente/i);
    fireEvent.change(input, { target: { value: "Ackman" } });

    expect(screen.getByText("Pershing Square Capital Management, L.P.")).toBeInTheDocument();
    expect(screen.queryByText("Berkshire Hathaway Inc.")).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Pershing Square Capital Management, L.P."));
    expect(onSelectGuru).toHaveBeenCalledWith("0001336528");
  });

  it("renderiza cartera 13F de detalle con filtros QoQ y salidas totales", async () => {
    apiClient.get.mockResolvedValueOnce({
      data: {
        cik: "0001336528",
        fund_name: "Pershing Square Capital Management, L.P.",
        manager_name: "Bill Ackman",
        latest_filing: { report_date: "2026-03-31", filing_date: "2026-05-15" },
        previous_filing: { report_date: "2025-12-31" },
        total_value_usd: 13_714_000_000,
        prev_total_value_usd: 12_900_000_000,
        holdings_count: 1,
        top10_concentration_pct: 100,
        activity_counts: { new: 1, add: 0, trim: 0, hold: 0, exit: 1 },
        holdings: [
          {
            cusip: "594918104",
            ticker: "MSFT",
            issuer_name: "MICROSOFT CORP",
            title_of_class: "COM",
            put_call: "",
            shares: 5_654_078,
            prev_shares: 0,
            shares_delta: 5_654_078,
            shares_delta_pct: null,
            value_usd: 2_090_000_000,
            weight_pct: 15.26,
            action: "new",
          },
        ],
        exits: [
          {
            cusip: "43300A203",
            ticker: "HLT",
            issuer_name: "HILTON WORLDWIDE",
            title_of_class: "COM",
            put_call: "",
            shares: 0,
            prev_shares: 3_000_000,
            shares_delta: -3_000_000,
            shares_delta_pct: -100,
            value_usd: 0,
            value_delta_usd: -800_000_000,
            prev_weight_pct: 6.2,
            action: "exit",
          },
        ],
      },
    });

    const onSelectTicker = vi.fn();
    render(<GurusTab selectedCik="0001336528" onSelectGuru={vi.fn()} onSelectTicker={onSelectTicker} />);

    await waitFor(() => {
      expect(screen.getByText("MSFT")).toBeInTheDocument();
      expect(screen.getByText("Nueva compra")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("MSFT"));
    expect(onSelectTicker).toHaveBeenCalledWith("MSFT");

    fireEvent.click(screen.getByRole("button", { name: /Salidas totales/i }));
    expect(screen.getByText("HILTON WORLDWIDE")).toBeInTheDocument();
    expect(screen.getByText("Vendió todo")).toBeInTheDocument();
  });
});
