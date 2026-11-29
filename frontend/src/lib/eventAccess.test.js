import { forgetAccess, forgetAllAccess, hideAccessFromAddress, storedAccess } from "./eventAccess";

// Begleit-Link (#2615, Review 9): das Token verlässt die Adresszeile, bleibt aber für diesen Tab da. Erfundene Werte.

afterEach(() => {
  window.sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

test("nimmt das Token aus der Adresse und merkt es für diesen Tab", () => {
  window.history.replaceState(null, "", "/events/silvesterparty?access=nur-ein-beispiel&tab=infos#abstimmen");
  expect(hideAccessFromAddress("silvesterparty", "nur-ein-beispiel")).toBe(true);
  expect(window.location.pathname + window.location.search + window.location.hash).toBe("/events/silvesterparty?tab=infos#abstimmen");
  expect(storedAccess("silvesterparty")).toBe("nur-ein-beispiel");
  expect(storedAccess("anderes-event")).toBe("");
});

test("ohne Token oder Slug bleibt alles, wie es ist", () => {
  window.history.replaceState(null, "", "/events/silvesterparty?access=x");
  expect(hideAccessFromAddress("silvesterparty", "")).toBe(false);
  expect(hideAccessFromAddress("", "x")).toBe(false);
  expect(window.location.search).toBe("?access=x");
  expect(storedAccess("")).toBe("");
});

// Nachprüfung N2: ohne Begleit-Zugang und beim Abmelden geht das gemerkte Token - sonst verdeckt es den Zugang über das Konto,
// und die nächste Person im Tab sähe die Sicht der Begleitung.
test("vergisst das Token eines Events und beim Abmelden alle Begleit-Links des Tabs", () => {
  window.sessionStorage.setItem("tls_event_access:silvesterparty", "a");
  window.sessionStorage.setItem("tls_event_access:herbst-lan", "b");
  window.sessionStorage.setItem("anderes", "bleibt");
  forgetAccess("silvesterparty");
  expect(storedAccess("silvesterparty")).toBe("");
  expect(storedAccess("herbst-lan")).toBe("b");
  forgetAllAccess();
  expect(storedAccess("herbst-lan")).toBe("");
  expect(window.sessionStorage.getItem("anderes")).toBe("bleibt");
});
