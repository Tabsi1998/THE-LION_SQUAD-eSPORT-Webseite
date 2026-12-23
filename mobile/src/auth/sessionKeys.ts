/** Wo die gemerkte Sitzung im sicheren Speicher liegt - geteilt von der Anmeldung und dem Check-in im Hintergrund (#1165). */
export const ACCESS_KEY = "tls.mobile.accessToken";
export const REFRESH_KEY = "tls.mobile.refreshToken";
export const REMEMBER_KEY = "tls.mobile.rememberSession";
// Das Konto der Sitzung (#942): damit die App offline mit der gemerkten Sitzung startet statt sich abzumelden.
export const USER_KEY = "tls.mobile.user";
// Wann das Zugangs-Token ankam (Geräteuhr, #1519): seine Laufzeit zählt ab hier, nicht gegen die Uhr des Geräts.
export const RECEIVED_KEY = "tls.mobile.accessReceivedAt";
