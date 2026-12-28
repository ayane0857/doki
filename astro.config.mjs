// @ts-check
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

import tailwindcss from '@tailwindcss/vite';

import icon from 'astro-icon';

// https://astro.build/config
export default defineConfig({
  vite: {
    plugins: [tailwindcss()]
  },
  site: 'https://doki.ayane0857.net/',
  redirects: {
    '/Document/mnt_user-data_outputs_doki_src_pages_Document_index': '/Document/'
  },
  devToolbar: { enabled: false },
  integrations: [icon({ include: { mdi: ['github'] } }), sitemap()]
});
