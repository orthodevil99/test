# SentinelTrace — Vercel Ready (Node.js Serverless + Upstash Redis)

## Why Your Previous Deploy Showed 0 Visits
1. **Serverless `/tmp` isn't shared across devices**: On Vercel, your phone and PC often hit different serverless instances, so `/tmp` SQLite resets or doesn't sync between devices.
2. **Python runtime routing**: Switching to zero-dependency Node.js Serverless Functions (`api/*.js`) deploys in ~10 seconds with zero Python build issues.

## Deploy & Connect Multi-Device Storage (2 Minutes)
1. Upload/push the contents of `sentineltrace-vercel/` to GitHub and deploy on Vercel.
2. **Enable Multi-Device Sync (Free)**:
   - Open your project in the **Vercel Dashboard** → **Storage** tab → **Create Database** → choose **Upstash Redis** (Free tier) and connect it to your project.
   - Click **Redeploy** so the `KV_REST_API_URL` / `UPSTASH_REDIS_REST_URL` env vars take effect.
3. Open `https://your-app.vercel.app/` on your PC (it auto-records your PC on load and shows a green **Upstash Redis Connected** badge).
4. Open `https://your-app.vercel.app/track` on your phone or second device — it will appear on your PC dashboard within 5 seconds!
