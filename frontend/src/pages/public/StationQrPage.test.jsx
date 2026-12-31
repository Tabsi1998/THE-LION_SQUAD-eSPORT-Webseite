import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import StationQrPage from "./StationQrPage";

// QR-Code zum Antreten (#1654): „Neuer Code“ macht den alten Aushang wertlos - nur nach Rückfrage.
const apiMock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_reason, fallback) => fallback }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <span data-testid="qr-value">{value}</span> }));

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/tournaments/fc-cup/leitung/station-qr/pc2"]}>
      <Routes><Route path="/tournaments/:slug/leitung/station-qr/:stationId" element={<StationQrPage />} /></Routes>
    </MemoryRouter>,
  );
}

const sheet = (code) => ({ enabled: true, station_id: "pc2", station_text: "PC 2", path: `/tournaments/fc-cup/antreten/pc2?code=${code}` });

test("„Neuer Code“ fragt nach und zeigt danach den neuen QR-Code", async () => {
  apiMock.get.mockResolvedValue({ data: sheet("alt") });
  apiMock.post.mockResolvedValue({ data: sheet("neu") });
  const confirm = vi.spyOn(window, "confirm");
  renderPage();
  expect(await screen.findByTestId("qr-value")).toHaveTextContent("code=alt");

  confirm.mockReturnValueOnce(false);
  fireEvent.click(screen.getByTestId("station-qr-renew"));
  expect(confirm).toHaveBeenCalledWith(expect.stringContaining("alte Aushang gilt dann nicht mehr"));
  expect(apiMock.post).not.toHaveBeenCalled();

  confirm.mockReturnValueOnce(true);
  fireEvent.click(screen.getByTestId("station-qr-renew"));
  await waitFor(() => expect(screen.getByTestId("qr-value")).toHaveTextContent("code=neu"));
  expect(apiMock.post).toHaveBeenCalledWith("/tournaments/fc-cup/live-queue/station-code/renew", { station_id: "pc2" });
});

test("ohne die Option gibt es weder Drucken noch einen neuen Code", async () => {
  apiMock.get.mockResolvedValue({ data: { ...sheet("alt"), enabled: false } });
  renderPage();
  expect(await screen.findByTestId("station-qr-off")).toBeInTheDocument();
  expect(screen.queryByTestId("station-qr-renew")).toBeNull();
  expect(screen.queryByTestId("station-qr-print")).toBeNull();
});
