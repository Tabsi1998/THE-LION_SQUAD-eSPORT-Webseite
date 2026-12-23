import { registerRootComponent } from 'expo';

import App from './App';
import { defineCheckinTask } from './src/notifications/checkinTask';

// „Jetzt einchecken“ aus der Benachrichtigung (#1165): die Aufgabe muss vor der App feststehen, sonst wirkt der Knopf
// bei geschlossener App nicht.
defineCheckinTask();

// registerRootComponent calls AppRegistry.registerComponent('main', () => App);
// It also ensures that whether you load the app in Expo Go or in a native build,
// the environment is set up appropriately
registerRootComponent(App);
