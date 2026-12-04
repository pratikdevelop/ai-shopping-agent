import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

let apiBaseUrl = (process.env.AI_SHOPPING_API_URL || '').trim();

while (apiBaseUrl.endsWith('/')) {
  apiBaseUrl = apiBaseUrl.slice(0, -1);
}

if (process.env.VERCEL && !apiBaseUrl) {
  throw new Error(
    'Set AI_SHOPPING_API_URL in Vercel Project Settings > Environment Variables before deploying.'
  );
}

if (apiBaseUrl) {
  const parsedUrl = new URL(apiBaseUrl);

  if (!['https:', 'http:'].includes(parsedUrl.protocol)) {
    throw new Error('AI_SHOPPING_API_URL must use HTTP or HTTPS.');
  }

  if (parsedUrl.pathname !== '/' || parsedUrl.search || parsedUrl.hash) {
    throw new Error('AI_SHOPPING_API_URL must be the API origin only, without a path, query or hash.');
  }

  if (process.env.VERCEL && parsedUrl.protocol !== 'https:') {
    throw new Error('Vercel production builds require an HTTPS backend URL.');
  }
}

const outputPath = fileURLToPath(new URL('../public/runtime-config.js', import.meta.url));
const output = 'window.__APP_CONFIG__ = Object.freeze({ apiBaseUrl: ' +
  JSON.stringify(apiBaseUrl) +
  ' });\n';

writeFileSync(outputPath, output, 'utf8');
console.log('Generated API runtime configuration: ' + (apiBaseUrl || 'local same-origin proxy'));
