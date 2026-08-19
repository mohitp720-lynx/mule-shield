/** @type {import('next').NextConfig} */
const nextConfig = {
  // Allow images from the backend host
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "**",
      },
    ],
  },
  // Required for Netlify deployment
  output: "standalone",
};

export default nextConfig;
