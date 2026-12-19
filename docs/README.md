# Deepdive docs (Starlight)

User docs for Deepdive for Jira and Confluence. Pages are Markdown in `src/content/docs/`; the sidebar order is in
`astro.config.mjs`.

```sh
npm install
npm run dev      # http://localhost:4321/docs/
npm run build    # writes ../website/docs (served at /docs); then deploy the website as usual
```

The built files are not kept in git. Links between pages are written with the `/docs/` prefix.
