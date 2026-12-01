const fs = require("node:fs");
const path = require("node:path");

module.exports = ({ config }) => {
  const file = process.env.PIXEL_GOOGLE_SERVICES_JSON || "./google-services.json";
  const filePath = path.resolve(__dirname, file);
  const configured = fs.existsSync(filePath);
  if (configured) {
    const firebase = JSON.parse(fs.readFileSync(filePath, "utf8"));
    if (!firebase.client?.some((client) =>
      client.client_info?.android_client_info?.package_name === config.android.package
    )) {
      throw new Error("Firebase Android app must match " + config.android.package);
    }
  }

  if (process.env.EAS_BUILD_PLATFORM === "android" && process.env.PIXEL_REQUIRE_ANDROID_PUSH === "1") {
    if (!configured) throw new Error("Set the EAS file variable PIXEL_GOOGLE_SERVICES_JSON before building PIXEL.");
    const api = process.env.EXPO_PUBLIC_API_URL || "";
    const origin = URL.canParse(api) ? new URL(api) : null;
    if (origin?.protocol !== "https:" || origin.username || origin.password || origin.pathname !== "/" || origin.search || origin.hash) {
      throw new Error("Set EXPO_PUBLIC_API_URL to the PIXEL API's HTTPS origin before building.");
    }
  }

  return {
    ...config,
    plugins: [
      ...(config.plugins || []),
      ["expo-build-properties", {
        android: {
          enableMinifyInReleaseBuilds: true,
          enableShrinkResourcesInReleaseBuilds: true,
          ...(process.env.PIXEL_ANDROID_ARM64_ONLY === "1"
            ? { buildArchs: ["arm64-v8a"] }
            : {}),
        },
      }],
    ],
    android: {
      ...config.android,
      ...(configured ? { googleServicesFile: file } : {}),
    },
    extra: { ...config.extra, androidPushConfigured: configured },
  };
};
