import fs from 'fs';

function readGLB(filePath) {
  const buffer = fs.readFileSync(filePath);
  const jsonLength = buffer.readUInt32LE(12);
  const jsonBuffer = buffer.subarray(20, 20 + jsonLength);
  const gltf = JSON.parse(jsonBuffer.toString('utf-8'));
  return gltf;
}

const gltf = readGLB('/home/mo/rafiq/desktop_ui/renderer/models/knight.glb');
gltf.nodes.forEach((n, idx) => {
  if (n.name.includes('handslot') || n.name.includes('Weapon') || n.name.includes('Shield') || n.name.includes('Sword')) {
    console.log(`Node ${idx}: "${n.name}"`);
    if (n.children) console.log(`  Children:`, n.children.map(c => gltf.nodes[c].name));
  }
});
