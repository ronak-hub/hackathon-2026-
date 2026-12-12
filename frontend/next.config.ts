import type { NextConfig } from "next";

const firebaseStatic = process.env.KIRANA_FIREBASE_STATIC === "1";

const nextConfig: NextConfig = {
  ...(firebaseStatic ? { env: { NEXT_PUBLIC_API_URL: "" } } : {}),
  output: firebaseStatic ? "export" : "standalone",
  cacheComponents: !firebaseStatic,
  partialPrefetching: !firebaseStatic,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
