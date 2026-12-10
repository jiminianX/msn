# msn frontend

React + Vite frontend for the Pro Sports Venue Directory API. It currently
fetches `GET /venues` and lists each venue.

## Run it

1. Start the API from the repo root: `./local.sh` (serves on port 8000).
2. In another terminal:

   ```sh
   cd frontend
   npm install
   npm run dev
   ```

3. Open the URL Vite prints (usually http://localhost:5173).

To use a different API server (e.g. PythonAnywhere), copy `.env.example`
to `.env.local` and set `VITE_API_URL`.

## Scripts

- `npm test`: run the Vitest suite
- `npm run lint`: run oxlint
- `npm run build`: production build into `dist/`
