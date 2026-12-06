const { getBlocklist, saveBlocklist, setCors } = require('./_store');

module.exports = async (req, res) => {
  setCors(res);
  if (req.method === 'OPTIONS') return res.status(204).end();
  try {
    if (req.method === 'GET') {
      return res.status(200).json(await getBlocklist());
    }
    if (req.method === 'POST') {
      const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
      if (!['ip', 'device'].includes(body.type) || !body.value) {
        return res.status(400).json({ error: 'Invalid rule' });
      }
      const rules = await getBlocklist();
      const val = String(body.value).trim();
      if (rules.some((r) => r.type === body.type && r.value === val)) {
        return res.status(409).json({ error: 'Rule already exists' });
      }
      const newRule = { id: `blk_${Date.now()}`, type: body.type, value: val, addedAt: new Date().toISOString() };
      rules.unshift(newRule);
      await saveBlocklist(rules);
      return res.status(200).json(newRule);
    }
    if (req.method === 'DELETE') {
      const id = req.query && req.query.id;
      const rules = (await getBlocklist()).filter((r) => r.id !== id);
      await saveBlocklist(rules);
      return res.status(200).json({ status: 'deleted' });
    }
    return res.status(405).json({ error: 'Method not allowed' });
  } catch (err) {
    return res.status(500).json({ error: err.message || 'Server error' });
  }
};
