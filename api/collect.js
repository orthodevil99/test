const { USE_KV, addVisit, getBlocklist, getClientIp, setCors } = require('./_store');

module.exports = async (req, res) => {
  setCors(res);
  if (req.method === 'OPTIONS') return res.status(204).end();
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });

  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
    const ip = getClientIp(req);
    const ua = req.headers['user-agent'] || 'Unknown';

    const vCity = req.headers['x-vercel-ip-city'];
    const vCountry = req.headers['x-vercel-ip-country'];
    const vRegion = req.headers['x-vercel-ip-country-region'];
    const vLat = req.headers['x-vercel-ip-latitude'];
    const vLon = req.headers['x-vercel-ip-longitude'];

    let geo = {
      city: vCity ? decodeURIComponent(vCity) : 'Unknown',
      region: vRegion ? decodeURIComponent(vRegion) : '',
      country: vCountry || 'Unknown',
      countryCode: vCountry || 'XX',
      isp: 'Vercel Edge Network',
      lat: vLat ? parseFloat(vLat) : null,
      lon: vLon ? parseFloat(vLon) : null,
    };

    if (ip && ip !== '127.0.0.1' && ip !== '::1' && !ip.startsWith('10.') && !ip.startsWith('192.168.')) {
      try {
        const controller = new AbortController();
        const t = setTimeout(() => controller.abort(), 2500);
        const r = await fetch(`https://ipapi.co/${encodeURIComponent(ip)}/json/`, { signal: controller.signal });
        clearTimeout(t);
        if (r.ok) {
          const d = await r.json();
          if (d && !d.error) {
            geo.isp = d.org || geo.isp;
            geo.country = d.country_name || geo.country;
            if (geo.city === 'Unknown' && d.city) geo.city = d.city;
            if (!geo.region && d.region) geo.region = d.region;
            if (geo.countryCode === 'XX' && d.country_code) geo.countryCode = d.country_code;
            if (geo.lat == null && d.latitude) geo.lat = d.latitude;
            if (geo.lon == null && d.longitude) geo.lon = d.longitude;
          }
        }
      } catch (e) {}
    }

    const flags = ['Vercel Edge'];
    let riskScore = 10;
    if (/headless/i.test(body.webglRenderer || '') || /bot|crawler|spider/i.test(ua)) {
      flags.push('Automated / Headless');
      riskScore += 55;
    }
    if (/vpn|tor|hosting|datacenter|m247|digitalocean|aws/i.test(geo.isp || '')) {
      flags.push('VPN / Datacenter ASN');
      riskScore += 40;
    }

    const rules = await getBlocklist();
    if (rules.some((r) => (r.type === 'ip' && r.value === ip) || (r.type === 'device' && r.value === body.deviceId))) {
      flags.push('Blocklist Match');
      riskScore = 98;
    }

    const riskLevel = riskScore >= 70 ? 'high' : riskScore >= 40 ? 'medium' : 'low';
    const record = {
      id: `vis_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      timestamp: new Date().toISOString(),
      ip,
      ...geo,
      deviceId: body.deviceId || 'fp_unknown',
      persistentId: body.persistentId || null,
      os: body.os || 'Unknown',
      browser: body.browser || 'Unknown',
      deviceType: body.deviceType || 'Desktop',
      screen: body.screen || 'N/A',
      cores: body.cores || 'N/A',
      memory: body.memory || 'N/A',
      timezone: body.timezone || 'UTC',
      language: body.language || 'en',
      network: body.network || 'Standard',
      webglRenderer: body.webglRenderer || 'Unknown',
      canvasHash: body.canvasHash || '',
      page: body.page || '/',
      referrer: body.referrer || 'Direct',
      userAgent: ua,
      riskScore,
      riskLevel,
      flags,
    };

    await addVisit(record);
    return res.status(200).json({
      status: 'recorded',
      storage: USE_KV ? 'upstash-redis' : 'ephemeral-tmp',
      ...record,
    });
  } catch (err) {
    return res.status(500).json({ error: err.message || 'Server error' });
  }
};
