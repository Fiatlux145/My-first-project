// Usage : node render.js <entrée.html> <sortie.pdf> [footer|nofooter]
const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const [input, output, mode] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + path.resolve(input), { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  const footer = mode === 'footer';
  await page.pdf({
    path: output,
    width: '148mm',
    height: '210mm',
    printBackground: true,
    preferCSSPageSize: true,
    displayHeaderFooter: footer,
    headerTemplate: '<span></span>',
    footerTemplate: footer
      ? '<div style="width:100%;text-align:center;font-family:Georgia,serif;font-size:8pt;color:#7a1218;">— <span class="pageNumber"></span> —</div>'
      : '<span></span>',
  });
  await browser.close();
})();
