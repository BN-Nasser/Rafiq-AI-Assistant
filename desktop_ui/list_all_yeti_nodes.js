import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function readGLB(filePath) {
  const buffer = fs.readFileSync(filePath);
  const magic = buffer.readUInt32LE(0);
  if (magic !== 0x46546C67) {
    console.error('Not a valid GLTF/GLB file:', filePath);
    return;
  }
  const jsonLength = buffer.readUInt32LE(12);
  const jsonBuffer = buffer.subarray(20, 20 + jsonLength);
  const gltf = JSON.parse(jsonBuffer.toString('utf-8'));
  return gltf;
}

const yeti = readGLB(path.join(__dirname, 'renderer', 'models', 'yeti.glb'));

console.log('=== ALL YETI NODES ===');
yeti.nodes.forEach((node, i) => {
  console.log(`Node ${i}: "${node.name}" (mesh = ${node.mesh !== undefined ? node.mesh : 'none'}, children = ${node.children ? node.children.join(',') : 'none'})`);
});
