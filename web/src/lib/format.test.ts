import { czk, date, pct, reason, signed } from "./format";
import { ticks } from "../components/Charts";

describe("format", () => {
  it("groups crowns and rounds", () => {
    expect(czk(53336)).toBe("53,336 CZK");
    expect(czk(null)).toBe("–");
  });
  it("tidies the monitoring rule's raw figures", () => {
    expect(reason("credit of 67833.00 CZK, 80349.00 CZK out within 3 days")).toBe(
      "Credit of 67,833 CZK, 80,349 CZK out within 3 days",
    );
  });
  it("signs with a true minus", () => {
    expect(signed(-901.2)).toBe("−901.20");
    expect(signed(26.7)).toBe("+26.70");
  });
  it("reads ISO dates as calendar dates, not instants", () => {
    expect(date("1998-12-01")).toBe("1 Dec 1998");
  });
  it("shows shares as percentages", () => {
    expect(pct(0.351)).toBe("35.1%");
  });
});

describe("ticks", () => {
  it("lands on round numbers inside the range", () => {
    expect(ticks(0, 100000)).toEqual([0, 25000, 50000, 75000, 100000]);
    const t = ticks(-2.8, 2.8, 4);
    expect(t.every((v) => v >= -2.8 && v <= 2.8)).toBe(true);
  });
});
