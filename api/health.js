const { USE_KV, setCors } = require('./_store');

module.exports = (req, res) => {
  setCors(res);
  res.status(200).json({
    status: 'ok',
    runtime: 'nodejs',
    storage: USE_KV ? 'upstash-redis' : 'ephemeral-tmp',
    persistent: USE_KV,
  });
};
