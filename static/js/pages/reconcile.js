async function 刷新报告() {
  const rows = await 租约台.getJSON('/api/互证');
  const tb = document.getElementById('报告表');
  tb.innerHTML = '';
  for (const r of rows) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(r.报告号) + '</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本(r.结论) + '</td>' +
      '<td>' + (r.是否对齐 ? '对齐' : (r.轨 === '异常' ? '异常' : '有差异')) +
        ' · ' + 租约台.安全文本(r.轨 || '—') + '</td>' +
      '<td>' + 租约台.安全文本(r.差异摘要) + '</td>';
    tb.appendChild(tr);
  }
}

async function 刷新留痕() {
  const rows = await 租约台.getJSON('/api/留痕');
  const tb = document.getElementById('留痕表');
  tb.innerHTML = '';
  for (const r of rows.slice(0, 30)) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本(r.操作) + '</td>' +
      '<td>' + 租约台.安全文本(r.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(r.详情) + '</td>';
    tb.appendChild(tr);
  }
}

async function 刷新读口() {
  const 口 = await 租约台.getJSON('/api/台账/齐套读口');
  const box = document.getElementById('读口摘要');
  if (box) {
    box.innerHTML = '';
    for (const [名, 值] of Object.entries({
      齐套: 口.齐套 === true ? '是' : '否',
      假齐套: 口.假齐套 === true ? '是' : '否',
      最近轨: 口.最近轨,
      异常轨: (口.异常轨 || []).length,
      差异轨: (口.差异轨 || []).length,
      跳过轨: (口.跳过轨 || []).length,
    })) {
      const d = document.createElement('div');
      d.className = '卡';
      d.innerHTML = '<small>' + 租约台.安全文本(名) + '</small><b>' +
        租约台.安全文本(值) + '</b>';
      box.appendChild(d);
    }
  }
  const tb = document.getElementById('读口表');
  if (!tb) return;
  tb.innerHTML = '';
  const 行 = [];
  for (const r of 口.异常轨 || []) 行.push(['异常轨', 1, r.指纹, r.差异摘要]);
  for (const r of 口.差异轨 || []) 行.push(['差异轨', 1, r.指纹, r.差异摘要]);
  for (const s of 口.跳过轨 || []) 行.push(['跳过轨', 1, s.指纹 || '—', (s.键 || '') + ' ' + (s.原因 || '')]);
  if (!行.length) {
    const r = 口.联查轨 && 口.联查轨.最近;
    行.push(['联查轨', 口.联查轨 ? 口.联查轨.条数 : 0, (r && r.指纹) || '—', (r && r.差异摘要) || '无异常']);
  }
  for (const [轨, 数, 指纹, 摘] of 行) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(轨) + '</td>' +
      '<td>' + 租约台.安全文本(数) + '</td>' +
      '<td>' + 租约台.安全文本(指纹) + '</td>' +
      '<td>' + 租约台.安全文本(摘) + '</td>';
    tb.appendChild(tr);
  }
}

document.getElementById('跑互证').onclick = async () => {
  const rep = await 租约台.postJSON('/api/互证/跑', {});
  // 不得在前端洗白：异常/差异照实显示，齐套灯只认真实结论。
  document.getElementById('互证详情').textContent = JSON.stringify(rep, null, 2);
  await 刷新报告();
  await 刷新留痕();
  await 刷新读口();
  await 租约台.刷新互证灯();
};

刷新报告();
刷新留痕();
刷新读口();