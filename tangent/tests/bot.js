window.__BOTMODE = window.__BOTMODE || 'center';
window.__BOT = function (dt) {
  var T = window.__T;
  if (!T) return;
  var S = T.S, P = T.P;
  if (S.mode !== 'play' || P.state !== 'orbit' || !P.pl || S.lockT > 0) return;
  var p = P.pl, tgt = null, i;
  for (i = 0; i < S.planets.length; i++) {
    var q = S.planets[i];
    if (q.id === S.curId + 1 && !q.dying) { tgt = q; break; }
  }
  if (!tgt) return;
  var R = P.rad, v = T.vLaunch(), w = T.vOrbit() / Math.max(R, 8);
  var tx = tgt.x, ty = tgt.y, th = 0, lam = 0;
  var side = S.curId % 2 ? 1 : -1;
  for (var it = 0; it < 4; it++) {
    var ax = tx, ay = ty;
    if (window.__BOTMODE === 'graze') {
      var dx0 = tx - p.x, dy0 = ty - p.y, L0 = Math.hypot(dx0, dy0);
      ax = tx + (-dy0 / L0) * (tgt.or + 8) * side;
      ay = ty + (dx0 / L0) * (tgt.or + 8) * side;
    }
    var rx = ax - p.x, ry = ay - p.y, D = Math.hypot(rx, ry);
    if (D <= R + 1) return;
    th = Math.atan2(ry, rx) - P.dir * Math.acos(R / D);
    lam = Math.sqrt(D * D - R * R);
    var dA = ((th - P.ang) * P.dir) % (2 * Math.PI);
    if (dA < 0) dA += 2 * Math.PI;
    var tArr = dA / w + Math.max(0, lam - tgt.cr * 0.7) / v;
    tx = tgt.amp ? tgt.bx + tgt.amp * Math.sin(tgt.ph + (S.t + tArr) * tgt.freq) : tgt.x;
  }
  var d = ((th - P.ang) * P.dir) % (2 * Math.PI);
  if (d < 0) d += 2 * Math.PI;
  var stepA = w * dt;
  if (!(d <= stepA * 1.2 || d >= 2 * Math.PI - stepA * 0.5)) return;
  if (tgt.flare) {
    var ux = -Math.sin(P.ang) * P.dir, uy = Math.cos(P.ang) * P.dir;
    var ox = P.x - tx, oy = P.y - ty;
    var b = ox * ux + oy * uy, c = ox * ox + oy * oy - tgt.cr * tgt.cr, disc = b * b - c;
    if (disc > 0) {
      var s = -b - Math.sqrt(disc);
      var land = Math.atan2(P.y + uy * s - ty, P.x + ux * s - tx);
      var fa = tgt.flare.a + tgt.flare.v * (s / v);
      var rel = (land - fa) % (2 * Math.PI);
      if (rel < 0) rel += 2 * Math.PI;
      if (rel < tgt.flare.len + 0.25 || rel > 2 * Math.PI - 0.25) return;
    }
  }
  var r = T.canvas.getBoundingClientRect();
  T.canvas.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true, pointerType: 'touch', isPrimary: true, button: 0, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 }));
};
