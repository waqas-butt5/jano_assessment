import { loadConfig } from '@/server/config';
import { dispatch } from '@/server/http';

export const runtime = 'nodejs';

export function GET(request: Request) {
  return dispatch(request, { config: loadConfig(process.cwd()) });
}
