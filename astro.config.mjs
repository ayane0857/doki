// @ts-check
import { createWriteStream } from 'node:fs';
import { pipeline } from 'node:stream/promises';
import { defineConfig } from 'astro/config';
import tailwindcss from '@tailwindcss/vite';
import icon from 'astro-icon';
import { SitemapStream } from 'sitemap';
import { sitemapPath } from './src/site.ts';

const site = 'https://doki.ayane0857.net/';

// https://astro.build/config
export default defineConfig({
  vite: {
    plugins: [tailwindcss()]
  },
  site,
  experimental: { redirectPage: true },
  redirects: {
    '/Document': '/document/',
    '/Document/install': '/document/install/',
    '/Document/quickstart': '/document/quickstart/',
    '/Document/manual-adjust': '/document/manual-adjust/',
    '/Document/contour-adjustment': '/document/contour-adjustment/',
    '/Document/output': '/document/output/',
    '/Document/cli': '/document/cli/',
    '/Document/mnt_user-data_outputs_doki_src_pages_Document_index': '/document/'
  },
  devToolbar: { enabled: false },
  integrations: [
    icon({ include: { mdi: ['github'] } }),
    {
      name: 'sitemap',
      hooks: {
        'astro:build:done': async ({ dir, pages }) => {
          const urls = pages
            .filter(({ pathname }) => !/^(3xx|404|500)\/?$/.test(pathname))
            .map(({ pathname }) => new URL(pathname, site).href)
            .sort();
          const file = new URL(`.${sitemapPath}`, dir);
          await pipeline(urls, new SitemapStream(), createWriteStream(file));
        }
      }
    }
  ]
});
