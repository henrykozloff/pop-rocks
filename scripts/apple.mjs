// Settings for signing the Mac app with an Apple Developer ID and having Apple notarize it.
// The release workflow fills these in from the repo's secrets (see "Signed releases" in the README).
// Leave them all unset to build an unsigned app, which is fine for trying it on your own Mac.
const names = ["APPLE_ID", "APPLE_APP_PASSWORD", "APPLE_TEAM_ID"];
const missing = names.filter((name) => !process.env[name]);

if (missing.length > 0 && missing.length < names.length) {
  throw new Error(`To sign the Mac app, also set ${missing.join(" and ")}. To build it unsigned, unset ${names.join(", ")}.`);
}
if (missing.length === 0 && process.platform !== "darwin") {
  throw new Error("Signing and notarizing the Mac app needs macOS");
}

export const apple =
  missing.length === 0
    ? {
        // The Developer ID Application certificate and its private key must already be in the keychain.
        identity: "Developer ID Application",
        notarize: {
          appleId: process.env.APPLE_ID,
          appleIdPassword: process.env.APPLE_APP_PASSWORD,
          teamId: process.env.APPLE_TEAM_ID,
        },
      }
    : null;
