# THE LION SQUAD Mobile

Native mobile app built with Expo / React Native. The web app stays unchanged; this app talks to the same backend API through mobile bearer-token auth.

## Development

```powershell
cd C:\Privat\Programmierung\bracket-system\mobile
npm install
npm run android
```

In development, the default API target is `http://10.0.2.2:8001`, the Android emulator alias for the host machine. For a custom backend:

```powershell
$env:EXPO_PUBLIC_API_BASE_URL="http://10.0.2.2:8001"
npm run android
```

Links to pages of the website (privacy policy, terms) use `EXPO_PUBLIC_WEBSITE_BASE_URL`; in development it defaults to `http://10.0.2.2:3000` (the Vite dev server), not the backend.

Release builds default to `https://lionsquad.at` for both. The login uses the deployed mobile bearer-token endpoints under `/api/auth/mobile/*`; public areas can also be opened without login through the live data mode.

## Checks

```powershell
npm run typecheck
npx expo install --check
npx expo export --platform android
npm run audit:ci
```

## Native modules (Android)

`modules/` holds the app's own Expo modules written in Kotlin. `expo prebuild` links them automatically during a release build, so the generated `mobile/android/` folder is not committed – but each module's own `modules/<name>/android/` source is (`.gitignore` only ignores `/android/` and `/ios/` at the app root, #1013). `npm run release:preflight` fails if a class named in `expo-module.config.json` or the module's `build.gradle` is missing.

- `keyboard-image-input`: stickers and GIFs from the phone keyboard (Samsung Keyboard, Gboard) arrive as chat attachments (#239). The module gives the chat's text field an `OnReceiveContentListener`, copies the image into the app cache and reports it to JS as an `onKeyboardImage` event; `ChatThreadView` turns it into an upload like a picked photo. The chat attaches the module once its text field is mounted (after loading). Images (`content://` with an image type) are copied off the UI thread; GIF, PNG, JPEG or WebP up to 25 MB become an `onKeyboardImage` event, anything else an `onKeyboardImageRejected` event that the chat shows as an error in the attachment row above the text field. Copies older than a day are removed on start. Without the native module (Expo Go, iOS, tests) nothing happens and the keyboard keeps its normal behaviour.

## Push Notifications

Remote push notifications are delivered by the OS through Expo Push. The app does not need to keep a polling process running in the background for normal "app closed from recents" cases.

The in-app popup is already implemented in `src/notifications/NotificationContext.tsx`. Real phone push on Android additionally needs Firebase/FCM in the native APK. If the app logs `Default FirebaseApp is not initialized`, the installed APK was built without `google-services.json`.

Exact Android setup:

1. Open Firebase Console and create/select the LionsAPP project.
2. Add an Android app with package name `at.lionsquad.app`.
3. Download the generated `google-services.json`.
4. For local builds, place it at `mobile/google-services.json` before running `npm run android` or `npx expo prebuild --platform android --clean`.
5. For GitHub APK releases, base64-encode that file and save it as a repository secret named `GOOGLE_SERVICES_JSON_BASE64`.
6. Rebuild and reinstall the APK. Old APKs cannot gain Firebase/FCM by changing the server only.

PowerShell helper for the GitHub secret value:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\Pfad\zu\google-services.json"))
```

Operational requirements:

- Build/install a native Android or iOS build after `app.json` changes.
- Android 13+ must grant notification permission.
- Android release builds need a valid Firebase `google-services.json` for package `at.lionsquad.app`.
- The backend must be running the push sender code and able to reach `https://exp.host/--/api/v2/push/send`.
- A user must have logged in once on the device so the Expo push token is registered under `/api/mobile/push-token`.
- Notifications are not reliable after an explicit OS-level force stop or when the user/vendor blocks notifications or background activity for the app.

Current backend push sources include direct messages, mentions in team/tournament chat, team invites, tournament/match reminders and other entries created through `create_user_notification`.

## Implemented Foundation

- Native Expo app shell
- Website-aligned THE LION SQUAD colors and brand assets
- Secure mobile token storage with `expo-secure-store`
- Mobile login/register/refresh/logout API flow
- Authenticated API client with bearer token refresh
- Bottom tabs: Dashboard, Turniere, Teams, Profil, Mehr
- API-backed user areas: dashboard summary, tournaments, teams, profile, info center, events, sponsors, public profiles

## Next User Modules

- Match-Hub: report result, disputes, schedule proposals, chat
- Tournament detail: registration, check-in, bracket, standings
- Team detail: chat, invites, squads, member actions
- Events: event registration and participant state
- Fastlap: challenge detail, tracks, leaderboard, own times
- Member area: benefits, documents, member news, membership status
- Social: public profiles, friends, direct messages
- Media/content: news, gallery, servers
