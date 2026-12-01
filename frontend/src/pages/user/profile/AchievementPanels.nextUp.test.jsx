import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { NextUpPanel } from "./AchievementPanels";

// „Als Nächstes“: Hilft Zählen allein nicht mehr (App-Nutzer III mit 30 Tagen, aber ohne Push), steht der Hinweis vom
// Server statt „29/30“ und „Noch 1“.

const APP_USER_3 = {
  code: "app_user_3", name: "App-Nutzer III", group_name: "App-Nutzer", how_to: "Für die dritte Stufe in der App Push einschalten.",
  material: "diamond", rank: 7, points: 40, percent: 97, current: 29, target: 30, missing: 1, link: "/achievements",
};

test("ohne Push: „Push einschalten“ statt „29/30“ und „Noch 1“", () => {
  render(<MemoryRouter><NextUpPanel items={[{ ...APP_USER_3, hint: "Push einschalten" }]} /></MemoryRouter>);
  const card = screen.getByTestId("next-achievement-app_user_3");
  expect(screen.getByTestId("next-achievement-progress-app_user_3")).toHaveTextContent("Push einschalten");
  expect(card).not.toHaveTextContent("29/30");
  expect(card).not.toHaveTextContent("Noch 1");
});

test("ohne Hinweis bleibt es bei Zahl und „Noch n“", () => {
  render(<MemoryRouter><NextUpPanel items={[{ ...APP_USER_3, current: 20, missing: 10 }]} /></MemoryRouter>);
  expect(screen.getByTestId("next-achievement-progress-app_user_3")).toHaveTextContent("20/30");
  expect(screen.getByTestId("next-achievement-app_user_3")).toHaveTextContent("Noch 10.");
});
