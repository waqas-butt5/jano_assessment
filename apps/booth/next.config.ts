import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  experimental: { middlewareClientMaxBodySize: '20mb' },
  webpack(config) {
    config.resolve.extensionAlias = {
      ...(config.resolve.extensionAlias as Record<string, string[]> | undefined),
      '.js': ['.ts', '.tsx', '.js'],
    };
    return config;
  },
};

export default nextConfig;