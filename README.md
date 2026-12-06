# SentinelTrace — Vercel Serverless Deployment

## 1. Deploy to Vercel (2 Minutes)
1. Extract this folder and push it to a GitHub repo (or run `npx vercel` inside the folder).
2. Vercel automatically detects `vercel.json`, `requirements.txt`, `api/index.py`, and `public/`.
3. Once deployed, open:
   - **Dashboard**: `https://your-app.vercel.app/`
   - **Device Probe URL (test on phones/other PCs)**: `https://your-app.vercel.app/track`

## 2. Optional: Persistent Storage Across Cold Starts (Recommended)
By default, this app uses `/tmp/sentinel_telemetry.db` so it works immediately with zero setup, though `/tmp` resets on serverless cold starts.
For permanent multi-device storage on Vercel:
1. In your Vercel project dashboard, go to **Storage → Create → Upstash Redis** (or Vercel KV) and connect it.
2. Vercel automatically injects `KV_REST_API_URL` and `KV_REST_API_TOKEN` (or `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN`).
3. Redeploy—`api/index.py` detects those env vars automatically and switches to persistent Redis storage!

## 3. Vercel Edge Geo-Location
On Vercel, `api/index.py` automatically reads `x-vercel-forwarded-for`, `x-vercel-ip-city`, `x-vercel-ip-country`, and coordinates from Vercel's Edge headers, plus ISP/ASN enrichment via `ipapi.co`.
