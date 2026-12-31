// DESIGN PREVIEW: made-up agents, no helper needed (add ?off to the URL to see caffeinate off)
(function () {
  const acts = [
    ['RUN: pytest tests/api -x', 'EDIT billing_service.py', 'GREP def create_invoice', 'READ models.py', 'THINKING'],
    ['SUBAGENT: audit grants', 'RUN: npm run build', 'WRITE CampaignCard.tsx', 'READ schema.sql'],
    ['RUN: cargo test --workspace', 'EDIT parser.rs']];
  const many = +(location.search.match(/n=(\d+)/) || [0, 5])[1];
  const names = ['billing-api', 'web-app', 'ios-client', 'search', 'etl', 'auth', 'cms', 'pricing', 'notifier', 'sdk-python', 'sdk-js', 'reports', 'gateway', 'ml-rank', 'onboarding', 'admin', 'crawler', 'mailer', 'scheduler', 'analytics'];
  const t0 = Date.now(), cafOn = location.search.indexOf('off') < 0;
  const tick = () => {
    const s = Math.floor((Date.now() - t0) / 1000), k = Math.floor(s / 5);
    window.setStatus({ host: 'pixelbook', caffeinate: { on: cafOn, flags: '-i', since_secs: 8047 + s }, agents: [
      { pid: 1, kind: 'claude', project: 'mvp-backend', state: 'working', elapsed_secs: 5025 + s, action: acts[0][k % 5] },
      { pid: 2, kind: 'claude', project: 'frontend', state: 'working', elapsed_secs: 1380 + s, action: acts[1][k % 4] },
      { pid: 3, kind: 'codex', project: 'tokenizer', state: 'working', elapsed_secs: 412 + s, action: acts[2][k % 2] },
      { pid: 4, kind: 'claude', project: 'infra', state: 'waiting', elapsed_secs: 9300 + s, action: 'NEEDS YOU? RUN: terraform apply' },
      { pid: 5, kind: 'gemini', project: 'docs-site', state: 'idle', elapsed_secs: 15120 + s, action: 'DONE.' }].concat(
      Array.from({ length: Math.max(0, many - 5) }, (_, i) => ({ pid: 10 + i, kind: ['claude', 'claude', 'codex', 'claude', 'gemini'][i % 5], project: names[i % 20] + (i >= 20 ? '-2' : ''),
        state: i % 9 === 4 ? 'waiting' : i % 6 === 5 ? 'idle' : 'working', elapsed_secs: 300 + i * 431 + s, action: i % 9 === 4 ? 'NEEDS YOU? EDIT config.yml' : acts[i % 3][(k + i) % acts[i % 3].length] }))).slice(0, many) });
  };
  tick(); setInterval(tick, 1000);
})();
