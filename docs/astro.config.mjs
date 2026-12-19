// User docs for Deepdive for Jira and Confluence (the Forge app on the codegeist branch).
// `npm run build` writes plain static files into ../website/docs, served at /docs with the rest of the site.
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

export default defineConfig({
  base: '/docs',
  outDir: '../website/docs',
  integrations: [
    starlight({
      title: 'Deepdive for Jira and Confluence',
      description:
        'Screen-grounded bug reports, how-to walkthroughs replayed on your own screen, a Rovo agent and MCP tools.',
      favicon: '/favicon.png',
      logo: { src: './src/assets/icon.png', alt: 'Deepdive' },
      customCss: ['./src/styles/custom.css'],
      head: [
        { tag: 'link', attrs: { rel: 'preconnect', href: 'https://fonts.googleapis.com' } },
        { tag: 'link', attrs: { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: '' } },
        {
          tag: 'link',
          attrs: {
            rel: 'stylesheet',
            href: 'https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400..700&display=swap',
          },
        },
      ],
      sidebar: [
        {
          label: 'Start here',
          items: ['overview', 'install', 'connect-deepdive'],
        },
        {
          label: 'Use it',
          items: ['screen-reports', 'walkthroughs', 'show-me', 'rovo-agent', 'mcp-tools'],
        },
        {
          label: 'Trust',
          items: ['privacy', 'permissions'],
        },
        {
          label: 'The desktop app',
          items: ['desktop/modes', 'desktop/safety'],
        },
        {
          label: 'Reference',
          items: ['reference/protocol', 'reference/troubleshooting'],
        },
      ],
    }),
  ],
});
