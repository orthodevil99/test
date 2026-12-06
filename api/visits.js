const { USE_KV, getVisits, clearVisits, setCors } = require('./_store');

module.exports = async (req, res) => {
  setCors(res);
  if (req.method === 'OPTIONS') return res.status(204).end();
  try {
    if (req.method === 'GET') {
      const visits = await getVisits(250);
      return res.status(200).json({ storage: USE_KV ? 'upstash-redis' : 'ephemeral-tmp', visits });
    }
    if (req.method === 'DELETE') {
      await clearVisits();
      return res.status(200).json({ status: 'cleared' });
    }
    return res.status(405).json({ error: 'Method not allowed' });
  } catch (err) {
    return res.status(500).json({ error: err.message || 'Server error' });
  }
};
