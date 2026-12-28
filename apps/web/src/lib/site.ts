/** Where the site lives: links also work under a sub-path, and a public build never guesses a server. */
export const withBase = (path: string, base: string = import.meta.env.BASE_URL) =>
  base.replace(/\/$/, '') + path;

export const apiUrl = (configured: string | undefined, dev: boolean) =>
  configured ?? (dev ? 'http://127.0.0.1:8000' : '');
