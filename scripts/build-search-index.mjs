import fs from 'node:fs/promises';
import path from 'node:path';

const ROOT_DIR = process.cwd();
const OUTPUT_FILE = path.join(ROOT_DIR, 'search-index.json');
const EXCLUDE_DIRS = new Set(['.git', '.github', 'node_modules', 'scripts']);

async function walkHtmlFiles(dir) {
  const entries = await fs.readdir(dir, { withFileTypes: true });
  const files = [];

  for (const entry of entries) {
    if (EXCLUDE_DIRS.has(entry.name)) continue;
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...await walkHtmlFiles(fullPath));
    } else if (entry.isFile() && entry.name.toLowerCase().endsWith('.html')) {
      if (entry.name.toLowerCase() === 'index.html' && dir === ROOT_DIR) continue;
      files.push(fullPath);
    }
  }
  return files;
}

function extractTitle(html, fallbackName) {
  const match = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  if (match && match[1].trim()) {
    return match[1].replace(/\s+/g, ' ').trim();
  }
  return fallbackName.replace(/[-_]/g, ' ');
}

function extractText(html) {
  return html
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<noscript[\s\S]*?<\/noscript>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/\s+/g, ' ')
    .trim();
}

async function run() {
  const htmlFiles = await walkHtmlFiles(ROOT_DIR);
  const index = [];

  for (const fullPath of htmlFiles) {
    const relPath = path.relative(ROOT_DIR, fullPath).split(path.sep).join('/');
    const rawHtml = await fs.readFile(fullPath, 'utf8');
    const baseName = path.basename(relPath, '.html');
    const dirName = path.dirname(relPath);

    index.push({
      title: extractTitle(rawHtml, baseName),
      location: dirName === '.' ? 'Main Directory' : dirName.replace(/[-_]/g, ' '),
      url: relPath,
      content: extractText(rawHtml).slice(0, 4000)
    });
  }

  index.sort((a, b) => a.title.localeCompare(b.title));
  await fs.writeFile(OUTPUT_FILE, JSON.stringify(index, null, 2), 'utf8');
  console.log(`Generated ${OUTPUT_FILE} with ${index.length} pages.`);
}

run();
