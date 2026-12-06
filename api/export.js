const { getVisits, setCors } = require('./_store');

module.exports = async (req, res) => {
  setCors(res);
  try {
    const visits = await getVisits(500);
    const headers = ['id', 'timestamp', 'ip', 'city', 'region', 'country', 'isp', 'deviceId', 'persistentId', 'os', 'browser', 'deviceType', 'screen', 'page', 'riskScore', 'riskLevel'];
    const rows = visits.map((v) => headers.map((h) => JSON.stringify(v[h] ?? '')).join(','));
    const csv = [headers.join(','), ...rows].join('\n');
    res.setHeader('Content-Type', 'text/csv; charset=utf-8');
    res.setHeader('Content-Disposition', 'attachment; filename="sentineltrace-visits.csv"');
    return res.status(200).send(csv);
  } catch (err) {
    return res.status(500).json({ error: err.message });
  }
};
