# Install ANNAPURNA

Open https://annpurna-rescue-anurag.onrender.com/ in a current browser. Select **Install app** in the signed-in sidebar, or **Install ANNAPURNA on your device** on the login screen.

- **iPhone / iPad:** Safari → Share → Add to Home Screen → Add. Enable Open as Web App if offered.
- **Android:** Chrome → the site's Install button when available, or browser menu → Add to Home screen / Install app.
- **Windows / Mac:** Chrome or Edge → address-bar installation icon or app installation menu. Supported Safari on Mac offers File → Add to Dock.

Installation adds an app icon and opens ANNAPURNA in its own window. Use the same account on different devices; each installation may need its own sign-in. No app-store purchase or new paid hosting resource is needed. Browser and OS versions determine the exact installation menus. An in-app browser may need to be replaced with Safari or Chrome.

## Connection and permissions

Operations require internet: food requests, allocation, delivery status, location sharing, QR verification and receipt confirmation. Offline startup shows reconnection help. No authenticated page, account information, GPS, API result, CSV or inspection photo is stored by the service worker. Mutations are never queued for later submission. Unsaved forms and chat transcripts may be lost when the app closes.

Camera and location require permission and browser support. QR fallback codes remain available when scanning is unsupported. Background or continuous GPS is not enabled. Free hosting may take time to wake after inactivity.

## Verification

58 backend tests and 27 JavaScript tests passed. Chrome browser checks: valid app manifest and icon metadata, installed service worker controlling the page, installation instructions, no horizontal overflow at 390/412/768/1440px, actual server-disconnection fallback and recovery. Native installation on physical iPhone/Android/Windows devices was not exercised in this environment.

The delivery assistant now explains pending organization verification in English, Hindi and Kannada. An administrator verifies a receiver under People; requests and deliveries remain subject to the normal checks.
