// Print a string as a QR code in the terminal: node qr.js '<text>'
const qrcode = require('./vendor/qrcode-generator-1.4.4.js');
const qr = qrcode(0, 'M'); qr.addData(process.argv[2]); qr.make();
const n = qr.getModuleCount(), m = 2, dark = (r, c) => r >= 0 && c >= 0 && r < n && c < n && qr.isDark(r, c);
for (let r = -m; r < n + m; r += 2) {
  let line = '';
  for (let c = -m; c < n + m; c++) {
    const top = dark(r, c), bottom = dark(r + 1, c);
    line += top && bottom ? ' ' : top ? '▄' : bottom ? '▀' : '█';
  }
  console.log(line);
}
