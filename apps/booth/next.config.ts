import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  experimental: { middlewareClientMaxBodySize: '20mb' },
};

export default nextConfig;