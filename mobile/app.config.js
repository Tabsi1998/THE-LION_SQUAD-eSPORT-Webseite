// Die Einstellungen stehen in app.json; hier nur, was beim Bauen von außen kommt (#2647).
// GoogleService-Info.plist (Firebase für iOS) liegt wie google-services.json nie im Repo. EAS lädt nur Dateien hoch,
// die Git nicht ignoriert. In der Expo-Cloud steht sie deshalb als Datei-Variable GOOGLE_SERVICES_INFO_PLIST, deren
// Wert ein Pfad auf dem Build-Rechner ist. Ohne die Variable bleibt der Pfad aus app.json (lokale Datei).
module.exports = ({ config }) => {
  const plist = (process.env.GOOGLE_SERVICES_INFO_PLIST || "").trim();
  if (!plist) return config;
  return { ...config, ios: { ...config.ios, googleServicesFile: plist } };
};
