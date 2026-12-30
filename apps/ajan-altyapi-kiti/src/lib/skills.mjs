import fsp from 'node:fs/promises';
import path from 'node:path';

function frontmatterValue(block, key) {
  const m = block.match(new RegExp('^' + key + ':\\s*(.+)$', 'm'));
  return m ? m[1].trim().replace(/^["']|["']$/g, '') : '';
}

// OpenCode skill klasorunu (SKILL.md frontmatter) okuyup liste doner.
export async function listSkills(dir) {
  const out = [];
  let entries = [];
  try {
    entries = await fsp.readdir(dir, { withFileTypes: true });
  } catch (err) {
    if (err.code === 'ENOENT') return out;
    throw err;
  }
  for (const e of entries) {
    if (!e.isDirectory()) continue;
    const file = path.join(dir, e.name, 'SKILL.md');
    try {
      const text = await fsp.readFile(file, 'utf8');
      const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
      const block = m ? m[1] : '';
      out.push({
        id: e.name,
        name: frontmatterValue(block, 'name') || e.name,
        description: frontmatterValue(block, 'description'),
        file
      });
    } catch {
      // eksik SKILL.md varsa atla
    }
  }
  return out.sort((a, b) => a.id.localeCompare(b.id));
}
