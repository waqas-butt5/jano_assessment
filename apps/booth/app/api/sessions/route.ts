import { loadConfig } from '@/server/config';
import { dispatch } from '@/server/http';

export const runtime = 'nodejs';

export function POST(request: Request) {
  return dispatch(request, { config: loadConfig(process.cwd()) });
}
