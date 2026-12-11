import { describe, it, expect } from "vitest";
import { formatMultiple, formatNumber, formatPercent, formatUsdCompact } from "../utils/format";

describe("utils/format", () => {
  it("formatea múltiples, porcentajes y compactos USD en es-AR", () => {
    expect(formatMultiple(18.5, 1, false)).toBe("18.5x");
    expect(formatMultiple(-5, 1, true)).toBe("N/M");
    expect(formatPercent(12.34, 1, true)).toBe("+12.3%");
    expect(formatUsdCompact(2_500_000_000)).toBe("US$ 2.50 B");
    expect(formatNumber(1234.5, 1)).toBe("1.234,5");
  });
});
