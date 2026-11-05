import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PaperTrading } from "../PaperTrading";
import { paperApi } from "@/lib/api";

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key, i18n: { language: "en" } }) }));
vi.mock("@/lib/api", () => ({ paperApi: { list: vi.fn(), create: vi.fn(), advance: vi.fn(), history: vi.fn(), brokerServices: vi.fn() } }));
const account = { id: "paper-1", label: "Example", market: "us", currency: "USD", start_on: "2026-10-20", last_date: null, revision: 7, account_state: { cash: 1000, positions: [] }, last_result: null } as const;

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(paperApi.list).mockResolvedValue([{ ...account }]);
  vi.mocked(paperApi.brokerServices).mockResolvedValue([]);
  vi.mocked(paperApi.history).mockResolvedValue([]);
});

test("sends the loaded revision and shows an in-band failure without claiming a saved ledger", async () => {
  vi.mocked(paperApi.advance).mockResolvedValue({ account: { ...account }, committed: false, result: { code: "PAPER_DATA_NOT_READY", message: "Await daily data" } });
  render(<PaperTrading />);
  await screen.findByRole("option", { name: "Example · USD" });
  fireEvent.change(screen.getByLabelText("paper.accounts"), { target: { value: "paper-1" } });
  fireEvent.change(await screen.findByLabelText("paper.date"), { target: { value: "2026-10-20" } });
  fireEvent.click(screen.getByRole("button", { name: "paper.advance" }));
  await waitFor(() => expect(paperApi.advance).toHaveBeenCalledWith("paper-1", { expected_revision: 7, to_date: "2026-10-20", orders: [] }));
  expect(await screen.findByRole("alert")).toHaveTextContent("PAPER_DATA_NOT_READY");
  expect(screen.getByRole("status")).toHaveTextContent("paper.notSaved");
  expect(screen.queryByText("paper.saved")).not.toBeInTheDocument();
});

test("preserves configurable initial ledger and next-session selection", async () => {
  vi.mocked(paperApi.create).mockResolvedValue({ ...account });
  render(<PaperTrading />);
  fireEvent.change(screen.getByLabelText("paper.label"), { target: { value: "My simulated account" } });
  fireEvent.change(screen.getByLabelText("paper.start"), { target: { value: "next_session" } });
  fireEvent.change(screen.getByLabelText(/paper.cash/), { target: { value: "2500" } });
  fireEvent.click(screen.getByRole("button", { name: "paper.addPosition" }));
  fireEvent.change(screen.getByLabelText("paper.symbol"), { target: { value: "AAPL.US" } });
  fireEvent.change(screen.getByLabelText("paper.quantity"), { target: { value: "5" } });
  fireEvent.change(screen.getByLabelText("paper.cost"), { target: { value: "100" } });
  fireEvent.click(screen.getByRole("button", { name: "paper.create" }));
  await waitFor(() => expect(paperApi.create).toHaveBeenCalledWith({ label: "My simulated account", market: "us", start: "next_session", account_state: { cash: 2500, positions: [{ symbol: "AAPL.US", qty: 5, avg_cost: 100 }] } }));
});

test("refreshes broker status without creating a model account or order", async () => {
  const service = { id: "longbridge-paper-10000", label: "Longbridge · QUAL / MTUM", alive: true,
    execution_enabled: true, broker_verified: true, phase: "WAIT_MONTH_END", capital_usd: "10000",
    checked_at_utc: "2026-11-05T15:00:00Z", strategy_orders: 0, strategy_fill_quantity: "0",
    first_execution_session: "2026-12-01", positions: {}, notification_accepted: true };
  vi.mocked(paperApi.brokerServices).mockResolvedValueOnce([service]).mockResolvedValue([{ ...service, alive: false, execution_enabled: false, phase: "STOPPED_OR_STALE" }]);
  render(<PaperTrading />);
  expect(await screen.findByText("10,000 USD")).toBeInTheDocument();
  expect(screen.getByText("Running")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Refresh service status" }));
  expect(await screen.findByText("Stopped or stale")).toBeInTheDocument();
  expect(screen.getByText("Paused")).toBeInTheDocument();
  expect(paperApi.create).not.toHaveBeenCalled();
  expect(paperApi.advance).not.toHaveBeenCalled();
});
