// Regenerate the web app's TypeScript types from the API's OpenAPI schema.
import { execSync } from 'node:child_process';

execSync('uv run --directory ../api python -m parley.export_openapi ../web/openapi.json', {
  stdio: 'inherit',
});
execSync('npx openapi-typescript openapi.json -o src/lib/api-types.ts', { stdio: 'inherit' });
